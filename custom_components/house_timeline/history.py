"""Przeszłość: odczyt recordera i składanie łańcuchów przyczyna → skutek.

Jedyny moduł, który sięga do tabel recordera, i wyłącznie do odczytu.
"""

import json
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import (
    EventData,
    Events,
    EventTypes,
    States,
    StatesMeta,
)
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, split_entity_id
from homeassistant.helpers.recorder import session_scope
from homeassistant.util import dt as dt_util
from homeassistant.util.collection import chunked_or_all
from homeassistant.util.ulid import bytes_to_ulid
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from .const import EVENT_SKIPPED, SKIP_POLL
from .forecast import Target
from .model import Cause, Effect, TimelineEvent

RUN_EVENTS = ("automation_triggered", "script_started")
NO_STATE = (STATE_UNAVAILABLE, STATE_UNKNOWN)
# Serię uruchomień bez skutków zwijamy dopiero od tej długości.
MIN_REPEAT = 3
# Zmianę bez zapisanej przyczyny przypisujemy automatyzacji, jeśli nastąpiła
# najwyżej tyle po akcji, która miała ją wywołać.
PROBABLE_WINDOW = timedelta(seconds=60)

_OLD_STATE = aliased(States)


@dataclass(frozen=True, slots=True)
class Row:
    """Wpis recordera: zmiana stanu albo zdarzenie.

    "run" to uruchomienie automatyzacji lub skryptu, "other" to zdarzenie,
    z którego bierzemy tylko informację, czy stoi za nim użytkownik.
    """

    at: float
    context_id: bytes
    parent_id: bytes | None
    by_user: bool
    kind: Literal["state", "run", "other"]
    entity_id: str | None = None
    state: str | None = None
    name: str | None = None
    trigger: str | None = None


def _state_rows(session: Session, *where: Any, changes_only: bool) -> list[Row]:
    stmt = (
        select(
            States.last_updated_ts,
            States.context_id_bin,
            States.context_parent_id_bin,
            States.context_user_id_bin,
            StatesMeta.entity_id,
            States.state,
        )
        .join(StatesMeta, States.metadata_id == StatesMeta.metadata_id)
        .where(*where)
    )
    if changes_only:
        # Jak w logbooku: bez zmian samych atrybutów, bez pierwszego stanu po
        # starcie HA, a do tego bez znikania i powrotów urządzenia.
        stmt = stmt.join(_OLD_STATE, States.old_state_id == _OLD_STATE.state_id).where(
            States.last_changed_ts.is_(None)
            | (States.last_changed_ts == States.last_updated_ts),
            States.state != _OLD_STATE.state,
            States.state.not_in(NO_STATE),
            _OLD_STATE.state.not_in(NO_STATE),
        )
    return [
        Row(at, context, parent, user is not None, "state", entity_id, state)
        for at, context, parent, user, entity_id, state in session.execute(stmt)
    ]


def _event_rows(session: Session, types: Collection[str], *where: Any) -> list[Row]:
    stmt = (
        select(
            Events.time_fired_ts,
            Events.context_id_bin,
            Events.context_parent_id_bin,
            Events.context_user_id_bin,
            EventTypes.event_type,
            EventData.shared_data,
        )
        .join(EventTypes, Events.event_type_id == EventTypes.event_type_id)
        .outerjoin(EventData, Events.data_id == EventData.data_id)
        .where(EventTypes.event_type.in_(types), *where)
    )
    rows = []
    for at, context, parent, user, event_type, shared_data in session.execute(stmt):
        if event_type not in RUN_EVENTS:
            rows.append(Row(at, context, parent, user is not None, "other"))
            continue
        data = json.loads(shared_data)
        rows.append(
            Row(
                at,
                context,
                parent,
                user is not None,
                "run",
                data.get("entity_id"),
                name=data.get("name"),
                trigger=data.get("source"),
            )
        )
    return rows


def _lookup(
    session: Session, in_events: set[bytes], in_states: set[bytes], limit: int
) -> dict[bytes, Row]:
    """Znajdź wpisy spoza okna po context_id; uruchomienie wygrywa z resztą."""
    found: dict[bytes, Row] = {}
    for chunk in chunked_or_all(list(in_events), limit):
        for row in _event_rows(
            session, (*RUN_EVENTS, "call_service"), Events.context_id_bin.in_(chunk)
        ):
            known = found.get(row.context_id)
            if known is None or (row.kind == "run", -row.at) > (
                known.kind == "run",
                -known.at,
            ):
                found[row.context_id] = row
    for chunk in chunked_or_all(list(in_states - found.keys()), limit):
        for row in _state_rows(
            session, States.context_id_bin.in_(chunk), changes_only=False
        ):
            found.setdefault(row.context_id, row)
    return found


def _skipped(session: Session, since: float, until: float) -> list[TimelineEvent]:
    """Zwróć pominięte uruchomienia zgłoszone przez integrację."""
    stmt = (
        select(Events.context_id_bin, EventData.shared_data)
        .join(EventTypes, Events.event_type_id == EventTypes.event_type_id)
        .join(EventData, Events.data_id == EventData.data_id)
        .where(
            EventTypes.event_type == EVENT_SKIPPED,
            Events.time_fired_ts >= since,
            # Zdarzenie powstaje przy najbliższym odczycie traces, więc po fakcie.
            Events.time_fired_ts < until + SKIP_POLL.total_seconds(),
        )
    )
    events: list[TimelineEvent] = []
    for context, shared_data in session.execute(stmt):
        try:
            event = _skip_event(bytes_to_ulid(context), json.loads(shared_data))
        except (KeyError, TypeError, ValueError):
            # Zdarzenie o tej nazwie może wysłać każdy, np. z Narzędzi deweloperskich.
            continue
        if since <= event["start"].timestamp() < until:
            events.append(event)
    return events


def _skip_event(event_id: str, data: dict[str, Any]) -> TimelineEvent:
    """Zbuduj zdarzenie osi z danych house_timeline_skipped."""
    first = datetime.fromisoformat(data["first"])
    last = datetime.fromisoformat(data["last"])
    count = int(data["count"])
    at_least = bool(data.get("at_least"))
    if (reason := data["reason"]) not in ("conditions", "running"):
        raise ValueError(reason)
    trigger = data.get("trigger")
    entity_id = data.get("trigger_entity_id")
    return {
        "id": event_id,
        "start": first,
        "end": last if last > first else None,
        "source": str(data["entity_id"]),
        "name": data.get("name"),
        "status": "skipped",
        "cause": {
            "kind": _clock(trigger) or ("state" if entity_id else "unknown"),
            "entity_id": entity_id,
            "event_id": None,
            "description": trigger,
        },
        "effects": [],
        "repeat": {"count": count, "every_s": None, "at_least": at_least}
        if count > 1 or at_least
        else None,
        "reason": {
            "skip": reason,
            "conditions": [
                {"kind": str(item["kind"]), "entities": [*map(str, item["entities"])]}
                for item in data.get("conditions", [])
            ],
        },
    }


def _clock(trigger: str | None) -> Literal["time", "sun"] | None:
    """Rozpoznaj wyzwalacz zegara lub słońca po opisie, który nadaje mu HA."""
    if trigger and trigger.startswith("time"):
        return "time"
    if trigger and trigger.startswith("sun"):
        return "sun"
    return None


def read_day(
    hass: HomeAssistant,
    start: datetime,
    end: datetime,
    domains: Collection[str],
    targets: Mapping[str, Sequence[Target]],
) -> list[TimelineEvent]:
    """Zwróć zdarzenia z przedziału [start, end).

    `targets` to cele akcji automatyzacji, po jej entity_id.
    Blokuje na bazie danych: wywoływać w wątku recordera.
    """
    since, until = start.timestamp(), end.timestamp()
    limit = get_instance(hass).max_bind_vars // 2
    with session_scope(hass=hass, read_only=True) as session:
        tracked = [
            metadata_id
            for metadata_id, entity_id in session.execute(
                select(StatesMeta.metadata_id, StatesMeta.entity_id)
            )
            if split_entity_id(entity_id)[0] in domains
        ]
        skipped = _skipped(session, since, until)
        rows = _event_rows(
            session,
            RUN_EVENTS,
            Events.time_fired_ts >= since,
            Events.time_fired_ts < until,
        )
        for chunk in chunked_or_all(tracked, limit):
            rows += _state_rows(
                session,
                States.metadata_id.in_(chunk),
                States.last_updated_ts >= since,
                States.last_updated_ts < until,
                changes_only=True,
            )

        # Początek przebiegu (np. przed delay) i jego przyczyna mogą leżeć przed
        # oknem. Drugi obrót znajduje przyczynę takiego wcześniejszego początku.
        contexts = {row.context_id for row in rows}
        headless = contexts - {row.context_id for row in rows if row.kind == "run"}
        parents = {row.parent_id for row in rows if row.parent_id} - contexts
        earlier: dict[bytes, Row] = {}
        for _ in range(2):
            found = _lookup(session, headless | parents, parents, limit)
            earlier |= found
            headless = set()
            parents = (
                {row.parent_id for row in found.values() if row.parent_id}
                - contexts
                - earlier.keys()
            )
    return build_events(rows, earlier, targets, skipped)


def build_events(
    rows: list[Row],
    earlier: dict[bytes, Row],
    targets: Mapping[str, Sequence[Target]],
    skipped: Sequence[TimelineEvent] = (),
) -> list[TimelineEvent]:
    """Złóż wpisy w zdarzenia osi i dołącz pominięte uruchomienia.

    `earlier` to wpisy spoza okna, po context_id. Funkcja czysta.
    """
    groups: dict[bytes, list[Row]] = defaultdict(list)
    for row in sorted(rows, key=lambda row: row.at):
        groups[row.context_id].append(row)

    heads: dict[bytes, Row] = {}
    for context, group in groups.items():
        head = next((row for row in group if row.kind == "run"), earlier.get(context))
        if head is not None and head.kind == "run":
            heads[context] = head

    def owner(context: bytes) -> bytes:
        # Zmiana bez własnego uruchomienia należy do zdarzenia, które ją wywołało
        # (np. termostat przełączający grzałkę w imieniu automatyzacji).
        while (
            context not in heads and (parent := groups[context][0].parent_id) in groups
        ):
            context = parent
        return context

    merged: dict[bytes, list[Row]] = defaultdict(list)
    for context, group in groups.items():
        merged[owner(context)].extend(group)

    def cause_of(first: Row, group: list[Row]) -> Cause:
        cause: Cause = {
            "kind": "unknown",
            "entity_id": None,
            "event_id": None,
            "description": first.trigger,
        }
        parent = first.parent_id
        before = earlier.get(parent) if parent else None
        if first.by_user or any(row.by_user for row in group):
            cause["kind"] = "user"
        elif parent in groups:
            event = owner(parent)
            cause["event_id"] = bytes_to_ulid(event)
            if event in heads:
                cause["kind"] = "automation"
                cause["entity_id"] = heads[event].entity_id
            elif any(row.by_user for row in merged[event]):
                cause["kind"] = "user"
            else:
                cause["kind"] = "state"
                cause["entity_id"] = groups[parent][0].entity_id
        elif before is not None and before.kind == "run":
            cause["kind"] = "automation"
            cause["entity_id"] = before.entity_id
        elif before is not None and before.by_user:
            cause["kind"] = "user"
        elif before is not None and before.kind == "state":
            cause["kind"] = "state"
            cause["entity_id"] = before.entity_id
        elif kind := _clock(first.trigger):
            cause["kind"] = kind
        return cause

    utc = dt_util.utc_from_timestamp
    events: list[TimelineEvent] = []
    for context, group in merged.items():
        group.sort(key=lambda row: row.at)
        head = heads.get(context)
        first = head or group[0]
        last = group[-1].at
        events.append(
            {
                "id": bytes_to_ulid(context),
                "start": utc(first.at),
                "end": utc(last) if last > first.at else None,
                "source": head.entity_id if head else None,
                "name": head.name if head else None,
                "status": "executed",
                "cause": cause_of(first, group),
                "effects": [
                    {
                        "entity_id": row.entity_id,
                        "state": row.state,
                        "at": utc(row.at),
                        "link": "certain",
                    }
                    for row in group
                    if row.kind == "state"
                ],
                "repeat": None,
                "reason": None,
            }
        )
    events.sort(key=lambda event: event["start"])
    events = [*_link_probable(events, targets), *skipped]
    events.sort(key=lambda event: event["start"])
    return _collapse(events)


def read_states(
    hass: HomeAssistant, start: datetime, end: datetime, entity_ids: Collection[str]
) -> dict[str, list[tuple[datetime, str]]]:
    """Zwróć stany encji w [start, end) jako pary (od kiedy, stan).

    Pierwsza para to stan z chwili `start`. To ta sama funkcja recordera,
    z której korzysta natywna historia HA, więc wynik jest z nią zgodny.
    Blokuje na bazie danych: wywoływać w wątku recordera.
    """
    found = get_significant_states(
        hass, start, end, list(entity_ids), no_attributes=True
    )
    return {
        entity_id: [(state.last_changed, state.state) for state in states]
        for entity_id, states in found.items()
    }


def _link_probable(
    events: list[TimelineEvent], targets: Mapping[str, Sequence[Target]]
) -> list[TimelineEvent]:
    """Przypisz zmiany bez znanej przyczyny uruchomieniom, które w nie celowały.

    Urządzenie, które odpowiada po ponad 5 s albo przez inny system, zapisuje
    zmianę bez związku z automatyzacją. Łączymy je po celu i czasie akcji.
    """

    def owner(effect: Effect) -> TimelineEvent | None:
        best: tuple[datetime, TimelineEvent] | None = None
        for event in events:
            for target in targets.get(event["source"] or "", ()):
                if (
                    target.entity_id != effect["entity_id"]
                    or target.delay is None
                    or target.state not in (None, effect["state"])
                ):
                    continue
                expected = event["start"] + target.delay
                late = effect["at"] - expected
                if timedelta(0) <= late <= PROBABLE_WINDOW and (
                    best is None or expected > best[0]
                ):
                    best = (expected, event)
        return best[1] if best else None

    kept: list[TimelineEvent] = []
    for event in events:
        if event["source"] is not None or event["cause"]["kind"] != "unknown":
            kept.append(event)
            continue
        left = []
        for effect in event["effects"]:
            if (run := owner(effect)) is None:
                left.append(effect)
                continue
            run["effects"].append({**effect, "link": "probable"})
            run["effects"].sort(key=lambda effect: effect["at"])
            if effect["at"] > (run["end"] or run["start"]):
                run["end"] = effect["at"]
        if left:
            kept.append({**event, "effects": left})
    return kept


def _collapse(events: list[TimelineEvent]) -> list[TimelineEvent]:
    """Zwiń serie jednego źródła, które niczego nie zmieniły.

    Seria to kolejne uruchomienia z tej samej przyczyny albo kolejne pominięcia
    z tego samego powodu. Migający czujnik daje wtedy jeden wpis, a nie setki.
    """
    result: list[TimelineEvent] = []
    replaced: dict[str, str] = {}
    series: dict[str, list[TimelineEvent]] = {}

    def kind(event: TimelineEvent) -> tuple[Any, ...]:
        cause = event["cause"]
        return event["status"], cause["kind"], cause["entity_id"], event["reason"]

    def close(source: str) -> None:
        run = series.pop(source, [])
        if len(run) < MIN_REPEAT:
            result.extend(run)
            return
        # Wpis pominięcia sam bywa serią z jednego odczytu traces.
        counts = [event["repeat"] or {"count": 1} for event in run]
        result.append(
            {
                **run[0],
                "end": run[-1]["end"] or run[-1]["start"],
                "repeat": {
                    "count": sum(item["count"] or 1 for item in counts),
                    "every_s": None,
                    **(
                        {"at_least": True}
                        if any(item.get("at_least") for item in counts)
                        else {}
                    ),
                },
            }
        )
        replaced.update({event["id"]: run[0]["id"] for event in run[1:]})

    for event in events:
        source = event["source"]
        if source is None or event["effects"]:
            if source is not None:
                close(source)
            result.append(event)
            continue
        run = series.get(source)
        if run and kind(run[0]) != kind(event):
            close(source)
        series.setdefault(source, []).append(event)
    for source in list(series):
        close(source)

    for event in result:
        cause = event["cause"]
        if cause["event_id"] in replaced:
            cause["event_id"] = replaced[cause["event_id"]]
    result.sort(key=lambda event: event["start"])
    return result
