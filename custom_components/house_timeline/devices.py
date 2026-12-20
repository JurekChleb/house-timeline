"""Widok per urządzenie: kiedy encja jest i będzie włączona, oraz konflikty.

Czyste funkcje. Fakty przychodzą z history.py, plan z forecast.py.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Literal

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import split_entity_id

from .model import Interval, TimelineEvent

# Domeny, w których „włączone” ma sens, i ich stany spoczynku. Dla pozostałych
# (np. input_number, scene) stan jest wartością, a nie włączeniem.
_IDLE: dict[str, frozenset[str]] = {
    "alarm_control_panel": frozenset({"disarmed"}),
    "binary_sensor": frozenset({"off"}),
    "climate": frozenset({"off"}),
    "cover": frozenset({"closed"}),
    "device_tracker": frozenset({"not_home"}),
    "fan": frozenset({"off"}),
    "humidifier": frozenset({"off"}),
    "input_boolean": frozenset({"off"}),
    "light": frozenset({"off"}),
    "lock": frozenset({"locked"}),
    "media_player": frozenset({"off", "standby"}),
    "person": frozenset({"not_home"}),
    "remote": frozenset({"off"}),
    "siren": frozenset({"off"}),
    "switch": frozenset({"off"}),
    "timer": frozenset({"idle", "paused"}),
    "vacuum": frozenset({"idle", "docked", "paused"}),
    "valve": frozenset({"closed"}),
    "water_heater": frozenset({"off"}),
}
_NO_STATE = (STATE_UNAVAILABLE, STATE_UNKNOWN)

# Stan encji w prognozie: "maybe" znaczy, że nie da się go ustalić.
type Level = Literal["on", "off", "maybe"]


def switchable(entity_id: str) -> bool:
    """Czy dla tej encji „włączone” ma sens."""
    return split_entity_id(entity_id)[0] in _IDLE


def active(entity_id: str, state: str) -> bool | None:
    """Czy encja w tym stanie jest włączona; None, gdy pytanie nie ma sensu."""
    idle = _IDLE.get(split_entity_id(entity_id)[0])
    if idle is None:
        return None
    return state not in idle and state not in _NO_STATE


def fact_intervals(
    changes: Sequence[tuple[datetime, str]],
    entity_id: str,
    start: datetime,
    end: datetime,
) -> list[Interval]:
    """Zwróć przedziały włączenia w [start, end) z historii stanów.

    `changes` to pary (od kiedy, stan) rosnąco; pierwsza może być sprzed okna.
    """
    found: list[Interval] = []
    for index, (at, state) in enumerate(changes):
        until = changes[index + 1][0] if index + 1 < len(changes) else end
        begin, until = max(at, start), min(until, end)
        if not active(entity_id, state) or begin >= until:
            continue
        if found and found[-1]["end"] == begin:
            # Zmiana między dwoma stanami włączenia, np. grzanie → chłodzenie.
            found[-1]["end"] = until
            continue
        found.append(
            {
                "start": begin,
                "end": until,
                "status": "executed",
                "start_event": None,
                "end_event": None,
            }
        )
    return found


def link_facts(
    intervals: dict[str, list[Interval]], events: Iterable[TimelineEvent]
) -> None:
    """Dopisz przedziałom zdarzenia, które je zaczęły i zakończyły."""
    causes = {
        (effect["entity_id"], effect["at"]): event["id"]
        for event in events
        if event["status"] == "executed"
        for effect in event["effects"]
    }
    for entity_id, found in intervals.items():
        for interval in found:
            if interval["status"] == "executed":
                interval["start_event"] = causes.get((entity_id, interval["start"]))
                interval["end_event"] = causes.get((entity_id, interval["end"]))


def plan_intervals(
    levels: dict[str, Level],
    events: Iterable[TimelineEvent],
    start: datetime,
    end: datetime,
) -> dict[str, list[Interval]]:
    """Zwróć planowane przedziały włączenia w [start, end).

    `levels` to stan encji w chwili `start`; po powrocie w chwili `end`, więc
    kolejny dzień zaczyna tam, gdzie skończył się poprzedni. Przedział, który
    w tym dniu się nie kończy, ma `end` puste: końca nie zgadujemy.
    Pewne włączenie daje status `planned`, niepewny stan `conditional`.
    """
    changes: dict[str, list[_Change]] = defaultdict(list)
    for event in events:
        if event["status"] not in ("planned", "conditional"):
            continue
        for effect in event["effects"]:
            entity_id = effect["entity_id"]
            at = effect["at"] or event["start"]
            if entity_id not in levels or not start <= at < end:
                continue
            target = (
                None if effect["state"] is None else active(entity_id, effect["state"])
            )
            # Seria powtarza całą akcję, więc stan w jej trakcie jest nieznany,
            # tak samo jak stan po akcji o nieznanym czasie.
            sure = (
                event["status"] == "planned"
                and effect["link"] == "certain"
                and effect["at"] is not None
            )
            changes[entity_id].append((at, target, sure, event["id"]))

    found: dict[str, list[Interval]] = {}
    for entity_id, level in levels.items():
        intervals, levels[entity_id] = _follow(
            level, sorted(changes.get(entity_id, ()), key=lambda item: item[0]), start
        )
        if intervals:
            found[entity_id] = intervals
    return found


# Chwila, cel akcji (włączyć, wyłączyć, nieznany), czy akcja jest pewna, zdarzenie.
type _Change = tuple[datetime, bool | None, bool, str]


def _follow(
    level: Level, changes: Sequence[_Change], start: datetime
) -> tuple[list[Interval], Level]:
    """Przejdź po zmianach jednej encji; zwróć jej przedziały i stan końcowy."""
    intervals: list[Interval] = []

    def begin(at: datetime, event_id: str | None) -> None:
        if level != "off":
            intervals.append(
                {
                    "start": at,
                    "end": None,
                    "status": "planned" if level == "on" else "conditional",
                    "start_event": event_id,
                    "end_event": None,
                }
            )

    begin(start, None)
    for at, target, sure, event_id in changes:
        if target is None:
            after: Level = "maybe"
        elif sure:
            after = "on" if target else "off"
        else:
            # Akcja, która może się nie wykonać: pewne jest tylko to, że nie
            # zmieni stanu, który już zgadza się z jej celem.
            after = level if level == ("on" if target else "off") else "maybe"
        if after == level:
            continue
        if level != "off":
            if intervals[-1]["start"] == at:
                intervals.pop()
            else:
                intervals[-1]["end"] = at
                intervals[-1]["end_event"] = event_id
        level = after
        begin(at, event_id)
    return intervals, level


def mark_conflicts(events: Iterable[TimelineEvent], window: timedelta) -> None:
    """Oznacz zdarzenia prognozy, które kłócą się o tę samą encję.

    Konflikt: dwa różne źródła nadają encji przeciwny stan w odstępie
    najwyżej `window`. Każde zdarzenie dostaje pole `conflict`, puste = brak.
    """
    changes: dict[str, list[tuple[datetime, bool, TimelineEvent]]] = defaultdict(list)
    for event in events:
        event["conflict"] = []
        if event["status"] not in ("planned", "conditional"):
            continue
        for effect in event["effects"]:
            if effect["at"] is None or effect["state"] is None:
                continue
            target = active(effect["entity_id"], effect["state"])
            if target is not None:
                changes[effect["entity_id"]].append((effect["at"], target, event))
    for entity_id, items in changes.items():
        items.sort(key=lambda item: item[0])
        for index, (at, target, event) in enumerate(items):
            for later, other_target, other in items[index + 1 :]:
                if later - at > window:
                    break
                if other_target == target or other["source"] == event["source"]:
                    continue
                for one, two in ((event, other), (other, event)):
                    entry = {"id": two["id"], "entity_id": entity_id}
                    if entry not in one["conflict"]:
                        one["conflict"].append(entry)
