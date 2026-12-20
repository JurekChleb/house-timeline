"""Silnik prognozy: czyste funkcje, strefa Europe/Warsaw, stałe współrzędne."""

from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import astral
import astral.sun
import pytest
from homeassistant.util import dt as dt_util

from custom_components.house_timeline.forecast import (
    Clock,
    Condition,
    Group,
    Once,
    Plan,
    Sun,
    SunState,
    SunWindow,
    Target,
    TimeWindow,
    Trigger,
    Unknown,
    check,
    forecast_day,
)
from custom_components.house_timeline.model import TimelineEvent

WARSAW = ZoneInfo("Europe/Warsaw")
OBSERVER = astral.Observer(52.2297, 21.0122, 110)
ALWAYS = Group("and", ())
YES = TimeWindow(None, None)
NO = TimeWindow(time(0), time(0, 0, 1), frozenset())
MAYBE = Unknown("state", ("light.a",))
SUNSET = Sun((("sunset", None),), timedelta(0), "sun event sunset")


@pytest.fixture(autouse=True)
def warsaw() -> Iterator[None]:
    before = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(WARSAW)
    yield
    dt_util.set_default_time_zone(before)


def at(hour: int, minute: int = 0, second: int = 0, **extra: object) -> Clock:
    return Clock((second,), (minute,), (hour,), "time", **extra)


def every(minutes: int) -> Clock:
    return Clock((0,), tuple(range(0, 60, minutes)), tuple(range(24)), "time pattern")


def plan(
    *triggers: Trigger,
    condition: Condition = ALWAYS,
    targets: tuple[Target, ...] = (),
    enabled: bool = True,
) -> Plan:
    return Plan("automation.x", "X", enabled, triggers, condition, targets)


def days(plan_: Plan, first: date, count: int = 1) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []
    for offset in range(count):
        day = first + timedelta(days=offset)
        events += forecast_day(
            [plan_],
            dt_util.start_of_local_day(day),
            dt_util.start_of_local_day(day + timedelta(days=1)),
            OBSERVER,
        )
    return events


def starts(events: list[TimelineEvent]) -> list[str]:
    return [dt_util.as_local(event["start"]).isoformat() for event in events]


def moment(day: str, clock: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=WARSAW)


def test_spring_clock_change_skips_the_missing_hour() -> None:
    assert starts(days(plan(at(2, 30)), date(2027, 3, 27), 3)) == [
        "2027-03-27T02:30:00+01:00",
        "2027-03-29T02:30:00+02:00",
    ]


def test_autumn_clock_change_repeats_the_hour() -> None:
    assert starts(days(plan(at(2, 30)), date(2027, 10, 30), 3)) == [
        "2027-10-30T02:30:00+02:00",
        "2027-10-31T02:30:00+02:00",
        "2027-10-31T02:30:00+01:00",
        "2027-11-01T02:30:00+01:00",
    ]


def test_midnight_belongs_to_the_day_it_starts() -> None:
    assert starts(days(plan(at(0)), date(2026, 12, 31), 2)) == [
        "2026-12-31T00:00:00+01:00",
        "2027-01-01T00:00:00+01:00",
    ]


def test_weekdays_and_leap_day() -> None:
    tuesdays = plan(at(7, weekdays=frozenset({"tue"})))
    assert starts(days(tuesdays, date(2028, 2, 27), 4)) == ["2028-02-29T07:00:00+01:00"]


def test_sun_trigger_once_a_day_with_offset() -> None:
    early = Sun((("sunset", None),), timedelta(minutes=-30), "sun event sunset")
    events = days(plan(early), date(2027, 6, 18), 7)
    assert [event["start"] for event in events] == [
        astral.sun.sunset(OBSERVER, date(2027, 6, 18) + timedelta(days=offset))
        - timedelta(minutes=30)
        for offset in range(7)
    ]
    assert events[0]["cause"]["kind"] == "sun"


def test_sun_offset_can_move_the_event_to_the_next_day() -> None:
    late = Sun((("sunset", None),), timedelta(hours=6), "sun event sunset")
    [event] = days(plan(late), date(2027, 6, 22))
    assert event["start"] == astral.sun.sunset(OBSERVER, date(2027, 6, 21)) + timedelta(
        hours=6
    )


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (Group("and", ()), True),
        (Group("or", ()), False),
        (Group("and", (YES, MAYBE)), None),
        (Group("and", (NO, MAYBE)), False),
        (Group("or", (YES, MAYBE)), True),
        (Group("or", (NO, MAYBE)), None),
        (Group("not", (MAYBE,)), None),
        (Group("not", (NO,)), True),
        (Group("not", (NO, YES)), False),
        (Group("not", (Group("and", (NO, MAYBE)),)), True),
    ],
)
def test_three_valued_logic(condition: Condition, expected: bool | None) -> None:
    assert check(condition, moment("2027-05-05", "12:00"), OBSERVER) is expected


def test_time_window_over_midnight() -> None:
    night = TimeWindow(time(22), time(6), frozenset({"fri"}))
    # 2027-05-07 to piątek. Dzień tygodnia liczy się w chwili sprawdzenia.
    assert check(night, moment("2027-05-07", "23:00"), OBSERVER) is True
    assert check(night, moment("2027-05-07", "05:00"), OBSERVER) is True
    assert check(night, moment("2027-05-08", "05:00"), OBSERVER) is False
    assert check(night, moment("2027-05-07", "12:00"), OBSERVER) is False
    assert check(night, moment("2027-05-07", "06:00"), OBSERVER) is False


def test_sun_conditions() -> None:
    def holds(condition: Condition, day: str, clock: str) -> bool | None:
        return check(condition, moment(day, clock), OBSERVER)

    dark = SunWindow("sunrise", "sunset")
    assert holds(dark, "2027-05-05", "23:00") is True
    assert holds(dark, "2027-05-05", "03:00") is True
    assert holds(dark, "2027-05-05", "12:00") is False
    evening = SunWindow(None, "sunset", after_offset=timedelta(hours=-1))
    assert holds(evening, "2027-05-05", "19:30") is True  # zachód ok. 20:08
    assert holds(evening, "2027-05-05", "18:30") is False
    assert holds(SunState("up"), "2027-05-05", "12:00") is True
    assert holds(SunState("set"), "2027-05-05", "12:00") is False
    assert holds(SunState("set"), "2027-05-05", "23:00") is True
    assert holds(SunState("night"), "2027-12-21", "01:00") is True
    # W czerwcu w Warszawie nie ma nocy astronomicznej.
    assert holds(SunState("night"), "2027-06-21", "01:00") is False


def test_unknown_condition_is_never_planned() -> None:
    uncertain = plan(at(7), condition=Group("and", (YES, MAYBE)))
    [event] = days(uncertain, date(2027, 5, 5))
    assert event["status"] == "conditional"
    assert event["reason"] == {
        "conditions": [{"kind": "state", "entities": ["light.a"]}]
    }

    [sure] = days(plan(at(7), condition=Group("and", (YES,))), date(2027, 5, 5))
    assert (sure["status"], sure["reason"]) == ("planned", None)

    # Znany fałsz wygrywa z niewiadomą: wystąpienia nie ma wcale.
    never = plan(at(7), condition=Group("and", (NO, MAYBE)))
    assert days(never, date(2027, 5, 5)) == []


def test_action_starts_a_moment_after_the_trigger() -> None:
    before = Group("and", (SunWindow("sunset", None),))
    after = Group("and", (SunWindow(None, "sunset"),))
    assert days(plan(SUNSET, condition=before), date(2027, 5, 5)) == []
    assert len(days(plan(SUNSET, condition=after), date(2027, 5, 5))) == 1


def test_dense_series_is_one_entry_per_window() -> None:
    mornings = Group("and", (TimeWindow(time(8), time(10)),))
    [series] = days(plan(every(15), condition=mornings), date(2027, 5, 5))
    assert starts([series]) == ["2027-05-05T08:00:00+02:00"]
    assert series["end"] == moment("2027-05-05", "09:45")
    assert series["repeat"] == {"count": 8, "every_s": 900}
    assert series["status"] == "planned"

    split = Group("or", (TimeWindow(None, time(1)), TimeWindow(time(23), None)))
    counts = [
        event["repeat"]["count"]
        for event in days(plan(every(15), condition=split), date(2027, 5, 5))
    ]
    assert counts == [4, 4]


@pytest.mark.parametrize(
    ("day", "count"),
    [(date(2027, 5, 5), 96), (date(2027, 3, 28), 92), (date(2027, 10, 31), 100)],
)
def test_dense_series_follows_the_length_of_the_day(day: date, count: int) -> None:
    [series] = days(plan(every(15)), day)
    assert series["repeat"]["count"] == count


def test_hourly_runs_stay_separate() -> None:
    hourly = Clock((0,), (0,), tuple(range(24)), "time pattern")
    events = days(plan(hourly), date(2027, 5, 5))
    assert len(events) == 24
    assert {event["repeat"] for event in events} == {None}


def test_series_denser_than_a_minute_is_not_expanded() -> None:
    whole = tuple(range(60))
    seconds = Clock(whole, whole, tuple(range(24)), "time pattern")
    [series] = days(plan(seconds), date(2027, 5, 5))
    assert series["repeat"] == {"count": None, "every_s": 1}
    assert series["end"] == moment("2027-05-06", "00:00")
    assert series["status"] == "planned"

    [limited] = days(plan(seconds, condition=Group("and", (YES,))), date(2027, 5, 5))
    assert limited["status"] == "conditional"


def test_single_moment() -> None:
    once = Once(
        moment("2027-05-05", "17:30"),
        "time set in input_datetime.party",
        entity_id="input_datetime.party",
    )
    [event] = days(plan(once), date(2027, 5, 5))
    assert event["cause"] == {
        "kind": "time",
        "entity_id": "input_datetime.party",
        "event_id": None,
        "description": "time set in input_datetime.party",
    }
    assert days(plan(once), date(2027, 5, 6)) == []


def test_effects_carry_delay_and_certainty() -> None:
    targets = (
        Target("light.a", "on", timedelta(0), True),
        Target("light.a", "off", timedelta(minutes=5), True),
        Target("switch.b", None, None, False),
    )
    [event] = days(plan(at(7), targets=targets), date(2027, 5, 5))
    start = moment("2027-05-05", "07:00")
    assert event["effects"] == [
        {"entity_id": "light.a", "state": "on", "at": start, "link": "certain"},
        {
            "entity_id": "light.a",
            "state": "off",
            "at": start + timedelta(minutes=5),
            "link": "certain",
        },
        {"entity_id": "switch.b", "state": None, "at": None, "link": "probable"},
    ]
    assert event["end"] == start + timedelta(minutes=5)
    assert event["id"] == "automation.x#0@2027-05-05T05:00:00+00:00"


def test_series_effects_have_no_single_time() -> None:
    targets = (Target("light.a", "on", timedelta(0), True),)
    [series] = days(plan(every(15), targets=targets), date(2027, 5, 5))
    assert [effect["at"] for effect in series["effects"]] == [None]


def test_disabled_automation_is_not_forecast() -> None:
    assert days(plan(at(7), enabled=False), date(2027, 5, 5)) == []


def test_window_is_half_open() -> None:
    start = moment("2027-05-05", "07:00")
    end = moment("2027-05-05", "09:00")
    events = forecast_day([plan(at(7), at(9))], start, end, OBSERVER)
    assert starts(events) == ["2027-05-05T07:00:00+02:00"]
