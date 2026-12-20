"""Porównanie planu dnia z tym, co się wydarzyło."""

from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from custom_components.house_timeline.snapshot import compare

DAY = datetime(2027, 5, 5, tzinfo=dt_util.UTC)
NOON = DAY + timedelta(hours=12)


def at(hour: float) -> datetime:
    return DAY + timedelta(hours=hour)


def event(status: str, hour: float, source: str = "automation.x", **extra: Any) -> Any:
    found = {
        "id": f"{source}@{hour}",
        "start": at(hour),
        "end": None,
        "source": source,
        "name": "x",
        "status": status,
        "cause": {
            "kind": "time",
            "entity_id": None,
            "event_id": None,
            "description": "time",
        },
        "effects": [],
        "repeat": None,
        "reason": None,
    }
    return {**found, **extra}


def summary(planned: list[Any], events: list[Any]) -> tuple[int, int, int, int]:
    result = compare(DAY, planned, events, NOON)[1]
    assert result["since"] == DAY
    return (
        result["planned"],
        result["executed"],
        result["skipped"],
        result["missed"],
    )


def test_run_within_a_minute_fulfils_the_plan() -> None:
    planned = [event("planned", 6), event("planned", 7), event("planned", 8)]
    events = [
        event("executed", 6 + 30 / 3600),
        # Dwie minuty po czasie to już inne uruchomienie.
        event("executed", 7 + 120 / 3600),
        event("skipped", 8),
        # Uruchomienie innej automatyzacji niczego nie tłumaczy.
        event("executed", 7, "automation.other"),
    ]
    missed, result = compare(DAY, planned, events, NOON)

    assert summary(planned, events) == (3, 1, 1, 1)
    assert result["missed"] == 1
    [gone] = missed
    assert (gone["start"], gone["status"]) == (at(7), "missed")
    assert gone["id"] == "missed:automation.x@7"


def test_future_part_of_the_plan_is_not_judged() -> None:
    planned = [event("planned", 11), event("planned", 12.5), event("planned", 20)]
    assert summary(planned, []) == (1, 0, 0, 1)


def test_one_run_does_not_fulfil_two_plans() -> None:
    planned = [event("planned", 6), event("planned", 6 + 20 / 3600)]
    events = [event("executed", 6 + 10 / 3600)]
    assert summary(planned, events) == (2, 1, 0, 1)


def test_run_lasting_long_counts_at_its_start() -> None:
    # Koniec uruchomienia to jego ostatni skutek, np. po delay.
    planned = [event("planned", 6), event("planned", 6.5)]
    events = [event("executed", 6, end=at(7))]
    assert summary(planned, events) == (2, 1, 0, 1)


def test_missed_conditional_run_keeps_what_it_depended_on() -> None:
    reason = {"conditions": [{"kind": "state", "entities": ["input_boolean.b"]}]}
    effects = [{"entity_id": "light.x", "state": "on", "at": at(6), "link": "certain"}]
    planned = [event("conditional", 6, reason=reason, effects=effects)]
    [gone] = compare(DAY, planned, [], NOON)[0]

    assert gone["status"] == "missed"
    assert gone["reason"] == reason
    # Skutek był planem, nie faktem.
    assert gone["effects"] == []


def test_series_counts_what_was_due_so_far() -> None:
    every_hour = {"count": 10, "every_s": 3600}
    planned = [event("planned", 8, end=at(17), repeat=every_hour)]
    # Do południa: 8, 9, 10, 11, 12.
    events = [
        event("executed", 8),
        event("executed", 9, end=at(10), repeat={"count": 2, "every_s": None}),
        event("skipped", 11),
    ]
    missed, _ = compare(DAY, planned, events, NOON)

    assert summary(planned, events) == (5, 3, 1, 1)
    [gone] = missed
    assert (gone["start"], gone["end"]) == (at(8), NOON)
    assert gone["repeat"] == {"count": 1, "every_s": 3600}


def test_skips_counted_from_below_explain_the_whole_series() -> None:
    every_minute = {"count": 60, "every_s": 60}
    planned = [event("conditional", 8, end=at(8) + timedelta(minutes=59))]
    planned[0]["repeat"] = every_minute
    lower_bound = {"count": 5, "every_s": None, "at_least": True}
    events = [event("skipped", 8, end=at(9), repeat=lower_bound)]

    assert summary(planned, events) == (60, 0, 60, 0)
    assert compare(DAY, planned, events, NOON)[0] == []


def test_series_too_dense_to_count_needs_one_trace() -> None:
    dense = {"count": None, "every_s": 5}
    planned = [event("planned", 0, end=at(24), repeat=dense)]
    assert summary(planned, [event("executed", 3)]) == (1, 1, 0, 0)

    [gone] = compare(DAY, planned, [], NOON)[0]
    assert gone["repeat"] == dense
    assert gone["end"] == NOON


def test_finished_uneven_series_counts_all_its_runs() -> None:
    uneven = {"count": 3, "every_s": None}
    planned = [event("planned", 6, end=at(7), repeat=uneven)]
    assert summary(planned, [event("executed", 6.5)]) == (3, 1, 0, 2)
