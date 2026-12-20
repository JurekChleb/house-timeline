"""Silnik prognozy: czyste funkcje, bez dostępu do Home Assistanta.

Wejściem jest opis automatyzacji zbudowany w sources.py. Wystąpienia liczą te
same funkcje, których używa HA: find_next_time_expression_time i helpers.sun.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from itertools import groupby, islice, pairwise
from typing import Literal

import astral
import astral.sun
from homeassistant.const import WEEKDAYS
from homeassistant.helpers.sun import get_observer_astral_event_next
from homeassistant.util import dt as dt_util

from .const import HORIZON_DAYS
from .model import Effect, Reason, Repeat, TimelineEvent

# Tyle uruchomień ma wzorzec co minutę w 25-godzinnym dniu zmiany czasu.
# Gęstszych serii nie rozwijamy na pojedyncze uruchomienia.
MAX_RUNS = 1500
# Seria z krótszym odstępem trafia na oś jako jeden wpis.
DENSE = timedelta(hours=1)
# HA uruchamia akcję ułamek sekundy po czasie wyzwalacza, więc warunek
# "przed zachodem" przy wyzwalaczu "o zachodzie" jest już niespełniony.
_LATE = timedelta(milliseconds=1)
_NIGHT = -astral.Depression.ASTRONOMICAL.value


@dataclass(frozen=True, slots=True)
class Clock:
    """Wzorzec czasu lokalnego; `weekdays` to skróty dni jak w HA."""

    seconds: tuple[int, ...]
    minutes: tuple[int, ...]
    hours: tuple[int, ...]
    description: str
    weekdays: frozenset[str] | None = None
    entity_id: str | None = None


@dataclass(frozen=True, slots=True)
class Once:
    """Jedna chwila, np. data z input_datetime albo czujnik czasu."""

    at: datetime
    description: str
    weekdays: frozenset[str] | None = None
    entity_id: str | None = None


@dataclass(frozen=True, slots=True)
class Sun:
    """Zdarzenia słoneczne; wyzwalacz odpala się przy najbliższym z nich.

    Para to nazwa funkcji z astral.sun i kąt poniżej horyzontu (lub brak).
    """

    crossings: tuple[tuple[str, float | None], ...]
    offset: timedelta
    description: str
    weekdays: None = None
    entity_id: None = None


type Trigger = Clock | Once | Sun


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """Warunek czasu; okno może przechodzić przez północ."""

    after: time | None
    before: time | None
    weekdays: frozenset[str] | None = None


@dataclass(frozen=True, slots=True)
class SunWindow:
    """Warunek względem wschodu i zachodu słońca."""

    before: str | None
    after: str | None
    before_offset: timedelta = timedelta(0)
    after_offset: timedelta = timedelta(0)


@dataclass(frozen=True, slots=True)
class SunState:
    """Słońce nad horyzontem, pod horyzontem albo noc astronomiczna."""

    state: Literal["up", "set", "night"]


@dataclass(frozen=True, slots=True)
class Unknown:
    """Warunek, którego wyniku nie da się przewidzieć."""

    kind: str
    entities: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Group:
    """Jak w HA: `not` znaczy "żaden z warunków nie jest spełniony"."""

    op: Literal["and", "or", "not"]
    items: tuple[Condition, ...]


type Condition = TimeWindow | SunWindow | SunState | Unknown | Group


@dataclass(frozen=True, slots=True)
class Target:
    """Encja, na którą działa akcja.

    `delay` to czas od wyzwalacza; brak znaczy, że nie da się go ustalić.
    `certain` jest fałszywe, gdy akcja zależy od przebiegu (if, choose, warunek).
    """

    entity_id: str
    state: str | None
    delay: timedelta | None
    certain: bool


@dataclass(frozen=True, slots=True)
class Plan:
    """Automatyzacja gotowa do prognozy."""

    entity_id: str
    name: str
    enabled: bool
    triggers: tuple[Trigger, ...]
    condition: Condition
    targets: tuple[Target, ...]
    # Ma wyzwalacz, którego nie da się przewidzieć: może zadziałać w każdej chwili.
    anytime: bool = False


def horizon(now: datetime) -> datetime:
    """Zwróć koniec ostatniego dnia, dla którego pokazujemy prognozę."""
    last = dt_util.as_local(now).date() + timedelta(days=HORIZON_DAYS)
    return dt_util.start_of_local_day(last + timedelta(days=1))


def forecast_day(
    plans: Iterable[Plan], start: datetime, end: datetime, observer: astral.Observer
) -> list[TimelineEvent]:
    """Zwróć prognozę dla przedziału [start, end), najwyżej jednej doby.

    Automatyzacja bez warunków ma `condition` równe Group("and", ()).
    """
    events: list[TimelineEvent] = []
    for plan in plans:
        if not plan.enabled:
            continue
        reason: Reason = {
            "conditions": [
                {"kind": item.kind, "entities": list(item.entities)}
                for item in _unknowns(plan.condition)
            ]
        }
        # Zbyt gęstej serii nie oceniamy uruchomienie po uruchomieniu, więc każdy
        # warunek czyni ją warunkową.
        checked = plan.condition != Group("and", ())
        for index, trigger in enumerate(plan.triggers):
            times = list(
                islice(_occurrences(trigger, start, end, observer), MAX_RUNS + 1)
            )
            gaps = [later - earlier for earlier, later in pairwise(times)]
            if len(times) > MAX_RUNS:
                event = _event(
                    plan, index, trigger, times[0], None, reason if checked else None
                )
                event["end"] = dt_util.as_utc(end)
                event["repeat"] = _repeat(None, gaps)
                events.append(event)
                continue
            verdicts = [
                (at, check(plan.condition, at + _LATE, observer)) for at in times
            ]
            if not gaps or min(gaps) >= DENSE:
                events += [
                    _event(plan, index, trigger, at, at, None if verdict else reason)
                    for at, verdict in verdicts
                    if verdict is not False
                ]
                continue
            for verdict, group in groupby(verdicts, key=lambda pair: pair[1]):
                if verdict is False:
                    continue
                run = [at for at, _ in group]
                event = _event(
                    plan, index, trigger, run[0], None, None if verdict else reason
                )
                event["end"] = run[-1]
                event["repeat"] = _repeat(len(run), gaps)
                events.append(event)
    events.sort(key=lambda event: event["start"])
    return events


def _repeat(count: int | None, gaps: list[timedelta]) -> Repeat:
    even = len(set(gaps)) == 1
    return {"count": count, "every_s": int(gaps[0].total_seconds()) if even else None}


def _event(
    plan: Plan,
    index: int,
    trigger: Trigger,
    start: datetime,
    run: datetime | None,
    reason: Reason | None,
) -> TimelineEvent:
    """Zbuduj zdarzenie; `run` to chwila uruchomienia, brak dla całej serii."""
    effects: list[Effect] = [
        {
            "entity_id": target.entity_id,
            "state": target.state,
            "at": None if run is None or target.delay is None else run + target.delay,
            "link": "certain" if target.certain else "probable",
        }
        for target in plan.targets
    ]
    last = max((effect["at"] for effect in effects if effect["at"]), default=start)
    return {
        "id": f"{plan.entity_id}#{index}@{start.isoformat()}",
        "start": start,
        "end": last if last > start else None,
        "source": plan.entity_id,
        "name": plan.name,
        "status": "conditional" if reason else "planned",
        "cause": {
            "kind": "sun" if isinstance(trigger, Sun) else "time",
            "entity_id": trigger.entity_id,
            "event_id": None,
            "description": trigger.description,
        },
        "effects": effects,
        "repeat": None,
        "reason": reason,
    }


def _occurrences(
    trigger: Trigger, start: datetime, end: datetime, observer: astral.Observer
) -> Iterator[datetime]:
    """Podaj chwile odpalenia wyzwalacza w [start, end), w UTC."""
    start, end = dt_util.as_utc(start), dt_util.as_utc(end)

    def allowed(at: datetime) -> bool:
        day = WEEKDAYS[dt_util.as_local(at).weekday()]
        return trigger.weekdays is None or day in trigger.weekdays

    if isinstance(trigger, Once):
        at = dt_util.as_utc(trigger.at)
        if start <= at < end and allowed(at):
            yield at
        return
    # Krok zawsze w UTC: w czasie lokalnym powtórzona godzina jesiennej zmiany
    # czasu zapętliłaby szukanie.
    # Funkcja HA dla słońca szuka ściśle po podanej chwili, a przedział zawiera
    # swój początek.
    moment = start if isinstance(trigger, Clock) else start - timedelta(microseconds=1)
    while True:
        if isinstance(trigger, Clock):
            found = dt_util.as_utc(
                dt_util.find_next_time_expression_time(
                    dt_util.as_local(moment),
                    list(trigger.seconds),
                    list(trigger.minutes),
                    list(trigger.hours),
                )
            )
            moment = found + timedelta(seconds=1)
        else:
            nearest = _next_sun(trigger, moment, observer)
            if nearest is None:
                return
            found = moment = nearest
        if found >= end:
            return
        if allowed(found):
            yield found


def _next_sun(
    trigger: Sun, after: datetime, observer: astral.Observer
) -> datetime | None:
    found = []
    for event, depression in trigger.crossings:
        try:
            found.append(
                get_observer_astral_event_next(
                    observer, event, after, trigger.offset, depression
                )
            )
        except ValueError:
            # Słońce nie osiąga tej wysokości przez cały rok (okolice biegunów).
            continue
    return min(found, default=None)


def check(
    condition: Condition, at: datetime, observer: astral.Observer
) -> bool | None:
    """Oceń warunek dla chwili `at`: prawda, fałsz albo nie wiadomo (None)."""
    match condition:
        case Group(op, items):
            results = [check(item, at, observer) for item in items]
            if op == "and":
                return False if False in results else None if None in results else True
            some = True if True in results else None if None in results else False
            return some if op == "or" or some is None else not some
        case TimeWindow(after, before, weekdays):
            local = dt_util.as_local(at)
            clock = local.time()
            after = after or time(0)
            before = before or time(23, 59, 59, 999999)
            inside = (
                after <= clock < before
                if after < before
                else not before <= clock < after
            )
            day = WEEKDAYS[local.weekday()]
            return inside and (weekdays is None or day in weekdays)
        case SunWindow():
            return _in_sun_window(condition, at, observer)
        case SunState("night"):
            return astral.sun.elevation(observer, at) <= _NIGHT
        case SunState(state):
            try:
                sunrise = get_observer_astral_event_next(observer, "sunrise", at)
                sunset = get_observer_astral_event_next(observer, "sunset", at)
            except ValueError:
                return None
            return (sunrise > sunset) == (state == "up")
        case _:
            return None


def _in_sun_window(
    window: SunWindow, at: datetime, observer: astral.Observer
) -> bool:
    """Odtwórz warunek `sun` z HA dla chwili `at`."""
    today = dt_util.as_local(at).date()

    def event(name: str | None) -> datetime | None:
        if name is None:
            return None
        found = _sun_on(observer, name, today)
        # Daleko od UTC zdarzenie liczone dla dziś wypada wczoraj; HA bierze
        # wtedy jutrzejsze.
        if found is not None and today > dt_util.as_local(found).date():
            found = _sun_on(observer, name, today + timedelta(days=1))
        return found

    before, after = event(window.before), event(window.after)
    if (window.before and before is None) or (window.after and after is None):
        return False
    if before is not None:
        before += window.before_offset
    if after is not None:
        after += window.after_offset
    if window.before == "sunrise" and window.after == "sunset":
        # Ciemna część doby wokół północy: przed wschodem albo po zachodzie.
        return at < before or at > after
    return (before is None or at <= before) and (after is None or at >= after)


def _sun_on(observer: astral.Observer, name: str, day: date) -> datetime | None:
    try:
        return getattr(astral.sun, name)(observer, day)
    except ValueError:
        return None


def _unknowns(condition: Condition) -> list[Unknown]:
    if isinstance(condition, Unknown):
        return [condition]
    if isinstance(condition, Group):
        return [found for item in condition.items for found in _unknowns(item)]
    return []
