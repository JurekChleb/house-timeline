"""Migawka prognozy dnia i porównanie planu z wykonaniem.

Plan liczony z bieżącej konfiguracji dawałby fałszywe wyniki po każdej edycji
automatyzacji, dlatego prognozę dnia zapisujemy, zanim dzień się wydarzy.
"""

from collections import defaultdict
from collections.abc import Collection
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SNAPSHOT_DAYS
from .forecast import forecast_day
from .model import PlanSummary, TimelineEvent
from .sources import async_read

KEY = f"{DOMAIN}.snapshots"
# Uruchomienie najwyżej tyle od zaplanowanej chwili uznajemy za wykonanie planu.
MATCH = timedelta(seconds=60)

type Snapshots = Store[dict[str, Any]]


def async_store(hass: HomeAssistant) -> Snapshots:
    """Zwróć magazyn migawek: dzień → `{from, events}`."""
    return Store(hass, 1, KEY)


async def async_save(
    hass: HomeAssistant, store: Snapshots, domains: Collection[str], start: datetime
) -> None:
    """Zapisz prognozę dnia od `start`, jeśli dzień jeszcze jej nie ma."""
    today = dt_util.as_local(start).date()
    saved = await store.async_load() or {}
    if today.isoformat() in saved:
        return
    events = forecast_day(
        await async_read(hass, domains),
        start,
        dt_util.start_of_local_day(today + timedelta(days=1)),
        get_astral_observer(hass),
    )
    oldest = (today - timedelta(days=SNAPSHOT_DAYS)).isoformat()
    saved = {day: plan for day, plan in saved.items() if day >= oldest}
    saved[today.isoformat()] = {"from": start, "events": events}
    await store.async_save(saved)


async def async_load(
    store: Snapshots, day: date
) -> tuple[datetime, list[TimelineEvent]] | None:
    """Zwróć początek migawki dnia i jej zdarzenia."""
    saved = (await store.async_load() or {}).get(day.isoformat())
    if saved is None:
        return None
    events: list[TimelineEvent] = [
        {**event, "start": _time(event["start"]), "end": _time(event["end"])}
        for event in saved["events"]
    ]
    return _time(saved["from"]), events


def _time(value: Any) -> Any:
    # Store oddaje czas tekstem po odczycie z dysku, a obiektem, dopóki zapis trwa.
    return dt_util.parse_datetime(value) if isinstance(value, str) else value


def compare(
    since: datetime,
    planned: list[TimelineEvent],
    events: list[TimelineEvent],
    now: datetime,
) -> tuple[list[TimelineEvent], PlanSummary]:
    """Dopasuj plan dnia do faktów.

    Zwraca zaplanowane uruchomienia, po których nie ma śladu (`missed`),
    i podsumowanie. Liczy tylko to, co miało się wydarzyć do `now`. Funkcja czysta.
    """
    # Źródło → [od, do, ile uruchomień zostało do dopasowania, status].
    facts: dict[str, list[list[Any]]] = defaultdict(list)
    for event in events:
        if event["source"] is None or event["status"] not in ("executed", "skipped"):
            continue
        repeat = event["repeat"]
        runs: float = 1
        if repeat:
            # Licznik będący dolnym ograniczeniem tłumaczy dowolnie wiele wystąpień.
            runs = float("inf") if repeat.get("at_least") else repeat["count"] or 1
        # Koniec pojedynczego uruchomienia to ostatni skutek, a nie uruchomienie.
        last = event["end"] if repeat and event["end"] else event["start"]
        facts[event["source"]].append(
            [event["start"] - MATCH, last + MATCH, runs, event["status"]]
        )

    summary: PlanSummary = {
        "since": since,
        "planned": 0,
        "executed": 0,
        "skipped": 0,
        "missed": 0,
    }
    missed: list[TimelineEvent] = []
    for plan in planned:
        if plan["start"] > now:
            continue
        repeat = plan["repeat"]
        last = plan["start"]
        due = 1
        if repeat and plan["end"]:
            last = min(plan["end"], now)
            if repeat["count"] is None:
                # Serii gęstszej niż co minutę nie liczymy: wystarczy jeden ślad.
                pass
            elif repeat["every_s"]:
                due = int((last - plan["start"]).total_seconds()) // repeat["every_s"]
                due += 1
            elif plan["end"] <= now:
                due = repeat["count"]
        left = due
        for fact in facts.get(plan["source"] or "", ()):
            if left and fact[2] and fact[0] <= last and plan["start"] <= fact[1]:
                used = min(left, fact[2])
                fact[2] -= used
                left -= used
                summary[fact[3]] += used
        summary["planned"] += due
        summary["missed"] += left
        if left:
            missed.append(
                {
                    **plan,
                    "id": f"missed:{plan['id']}",
                    "end": last if repeat else None,
                    "status": "missed",
                    "effects": [],
                    "repeat": {**repeat, "count": repeat["count"] and left}
                    if repeat
                    else None,
                }
            )
    return missed, summary
