"""Widok per urządzenie: przedziały włączenia z faktów i z planu, konflikty."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from helpers import Connect, on_event, setup_home, turn_on
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import CLIENT_ID, MockUser

from custom_components.house_timeline.const import CONF_CONFLICT_MINUTES, DOMAIN
from custom_components.house_timeline.devices import (
    active,
    fact_intervals,
    link_facts,
    mark_conflicts,
    plan_intervals,
)
from custom_components.house_timeline.websocket import _visible

WARSAW = ZoneInfo("Europe/Warsaw")
NOW = datetime(2027, 5, 5, 10, tzinfo=WARSAW)
DAY = datetime(2027, 5, 5, tzinfo=dt_util.UTC)
LAMP = "light.lamp"


def at(hour: float) -> datetime:
    return DAY + timedelta(hours=hour)


def planned(
    key: str, hour: float, state: str | None, entity_id: str = LAMP, **extra: Any
) -> Any:
    """Zdarzenie prognozy o identyfikatorze `key` z jednym skutkiem."""
    effect = {"entity_id": entity_id, "state": state, "at": at(hour), "link": "certain"}
    return {
        "id": key,
        "start": at(hour),
        "end": None,
        "source": f"automation.{key}",
        "name": key,
        "status": "planned",
        "cause": {
            "kind": "time",
            "entity_id": None,
            "event_id": None,
            "description": "time",
        },
        "effects": [effect],
        "repeat": None,
        "reason": None,
        **extra,
    }


def spans(intervals: list[Any]) -> list[tuple[float, float | None, str]]:
    return [
        (
            (item["start"] - DAY) / timedelta(hours=1),
            item["end"] and (item["end"] - DAY) / timedelta(hours=1),
            item["status"],
        )
        for item in intervals
    ]


def test_what_counts_as_switched_on() -> None:
    assert active("light.x", "on")
    assert active("climate.x", "heat")
    assert active("cover.x", "open")
    assert active("media_player.x", "idle")
    assert active("light.x", "off") is False
    assert active("light.x", "unavailable") is False
    assert active("cover.x", "closed") is False
    assert active("vacuum.x", "docked") is False
    assert active("lock.x", "locked") is False
    # Stan jest tu wartością, a nie włączeniem.
    assert active("input_number.x", "5") is None
    assert active("scene.x", "2027-05-05T10:00:00") is None


def test_fact_intervals_follow_the_state_history() -> None:
    changes = [
        (at(-3), "on"),
        (at(2), "off"),
        (at(6), "on"),
        (at(7), "unavailable"),
        (at(8), "off"),
        (at(9), "on"),
    ]
    found = fact_intervals(changes, LAMP, at(0), at(10))
    # Włączona od wczoraj, zniknięcie urządzenia kończy przedział, a ostatni
    # trwa do końca okna.
    assert spans(found) == [
        (0, 2, "executed"),
        (6, 7, "executed"),
        (9, 10, "executed"),
    ]

    heating = [(at(1), "heat"), (at(2), "cool"), (at(3), "off")]
    assert spans(fact_intervals(heating, "climate.x", at(0), at(10))) == [
        (1, 3, "executed")
    ]
    assert fact_intervals([(at(1), "5")], "input_number.x", at(0), at(10)) == []


def test_facts_are_linked_to_the_events_that_caused_them() -> None:
    found = {LAMP: fact_intervals([(at(1), "on"), (at(2), "off")], LAMP, at(0), at(9))}
    events = [
        {**planned("on", 1, "on"), "status": "executed"},
        {**planned("off", 2, "off"), "status": "executed"},
        # Prognoza o tej samej porze nie jest przyczyną faktu.
        planned("plan", 1, "on"),
    ]
    link_facts(found, events)
    assert (found[LAMP][0]["start_event"], found[LAMP][0]["end_event"]) == ("on", "off")


def test_planned_interval_ends_with_the_planned_switch_off() -> None:
    levels = {LAMP: "off"}
    events = [planned("on", 18, "on"), planned("off", 22, "off")]
    [found] = plan_intervals(levels, events, at(10), at(24))[LAMP]

    assert spans([found]) == [(18, 22, "planned")]
    assert (found["start_event"], found["end_event"]) == ("on", "off")
    assert levels == {LAMP: "off"}


def test_interval_without_a_known_end_stays_open() -> None:
    levels = {LAMP: "off", "light.other": "on"}
    found = plan_intervals(levels, [planned("on", 18, "on")], at(10), at(24))

    # Końca nie zgadujemy. Encja włączona teraz zostaje włączona.
    assert spans(found[LAMP]) == [(18, None, "planned")]
    assert spans(found["light.other"]) == [(10, None, "planned")]
    assert levels == {LAMP: "on", "light.other": "on"}

    # Następny dzień zaczyna tam, gdzie skończył się poprzedni.
    tomorrow = plan_intervals(levels, [planned("off", 30, "off")], at(24), at(48))
    assert spans(tomorrow[LAMP]) == [(24, 30, "planned")]


def test_uncertain_actions_make_the_state_uncertain() -> None:
    uncertain = {"status": "conditional"}
    cases = {
        # Wyłączenie, które może się nie wykonać: potem nie wiadomo.
        ("on", "off"): [(10, 20, "planned"), (20, None, "conditional")],
        # Włączenie, które może się nie wykonać.
        ("off", "on"): [(20, None, "conditional")],
        # Akcja zgodna z obecnym stanem niczego nie zmienia.
        ("on", "on"): [(10, None, "planned")],
        ("off", "off"): [],
        # Przełączenie: stanu po nim nie znamy.
        ("on", None): [(10, 20, "planned"), (20, None, "conditional")],
    }
    for (level, state), expected in cases.items():
        levels: dict[str, Any] = {LAMP: level}
        found = plan_intervals(
            levels, [planned("x", 20, state, **uncertain)], at(10), at(24)
        )
        assert spans(found.get(LAMP, [])) == expected, (level, state)

    # Pewne wyłączenie kończy także stan niepewny.
    events = [planned("maybe", 18, "on", **uncertain), planned("off", 22, "off")]
    found = plan_intervals({LAMP: "off"}, events, at(10), at(24))
    assert spans(found[LAMP]) == [(18, 22, "conditional")]


def test_series_and_unknown_time_are_uncertain() -> None:
    series = planned("series", 12, "on", repeat={"count": 4, "every_s": 900})
    series["effects"][0]["at"] = None
    found = plan_intervals({LAMP: "off"}, [series], at(10), at(24))
    assert spans(found[LAMP]) == [(12, None, "conditional")]

    depends = planned("if", 12, "on")
    depends["effects"][0]["link"] = "probable"
    found = plan_intervals({LAMP: "off"}, [depends], at(10), at(24))
    assert spans(found[LAMP]) == [(12, None, "conditional")]

    # Encje spoza listy i fakty nie wpływają na plan.
    events = [
        planned("other", 12, "on", "light.unknown"),
        {**planned("fact", 12, "on"), "status": "executed"},
    ]
    assert plan_intervals({LAMP: "off"}, events, at(10), at(24)) == {}


def test_two_sources_fighting_over_one_entity_are_a_conflict() -> None:
    events = [
        planned("on", 18, "on"),
        planned("off", 18.1, "off", status="conditional"),
        planned("late", 19, "off"),
        planned("same", 18.05, "on"),
        {**planned("fact", 18.05, "off"), "status": "executed"},
        planned("elsewhere", 18.05, "off", "light.other"),
        {**planned("twin", 18.02, "off"), "source": "automation.on"},
    ]
    mark_conflicts(events, timedelta(minutes=10))
    found = {
        event["id"]: [item["id"] for item in event["conflict"]] for event in events
    }

    assert found == {
        "on": ["off"],
        # Warunkowe też się liczy; "same" włącza, więc kłóci się z wyłączeniem.
        "off": ["on", "same"],
        "late": [],
        "same": ["twin", "off"],
        "fact": [],
        "elsewhere": [],
        # To samo źródło co "on" nie kłóci się samo ze sobą.
        "twin": ["same"],
    }
    assert events[0]["conflict"] == [{"id": "off", "entity_id": LAMP}]

    mark_conflicts(events, timedelta(minutes=2))
    assert events[0]["conflict"] == []


AUTOMATIONS = [
    {
        "id": "evening",
        "alias": "Evening",
        "triggers": [{"trigger": "time", "at": "18:00"}],
        "actions": [turn_on("input_boolean.a"), turn_on("input_boolean.b")],
    },
    {
        "id": "saver",
        "alias": "Saver",
        "triggers": [
            {"trigger": "time", "at": "18:05"},
            {"trigger": "state", "entity_id": "input_boolean.c", "to": "on"},
        ],
        "actions": [
            {
                "action": "input_boolean.turn_off",
                "target": {"entity_id": "input_boolean.a"},
            }
        ],
    },
    {
        "id": "guest",
        "alias": "Guest",
        "triggers": [{"trigger": "time", "at": "20:00"}],
        "conditions": [
            {"condition": "state", "entity_id": "input_boolean.b", "state": "on"}
        ],
        "actions": [turn_on("input_boolean.c")],
    },
    {
        "id": "sleeping",
        "alias": "Sleeping",
        "initial_state": False,
        "triggers": on_event("never"),
        "actions": [],
    },
]


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Wyzwalacze czasu zostają w kolejce po zatrzymaniu testowego HA."""
    return True


@pytest.fixture
async def home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOW)
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await setup_home(hass, AUTOMATIONS)


def clock(value: str | None) -> str | None:
    return value and dt_util.as_local(datetime.fromisoformat(value)).strftime("%H:%M")


def devices(result: dict[str, Any]) -> dict[str, list[tuple[Any, ...]]]:
    return {
        device["entity_id"]: [
            (clock(item["start"]), clock(item["end"]), item["status"])
            for item in device["intervals"]
        ]
        for device in result["devices"]
    }


async def test_past_intervals_match_the_native_history(
    connect: Connect,
    home: None,
    hass: HomeAssistant,
    hass_read_only_access_token: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    assert await async_setup_component(hass, "history", {})
    entities = [
        "input_boolean.a",
        "input_boolean.b",
        "input_boolean.c",
        "light.kitchen",
        "cover.garage",
    ]
    # Całość mieści się w 30 minutach ważności tokenu.
    steps = [
        (1, "input_boolean.a", "on"),
        (3, "light.kitchen", "on"),
        (6, "input_boolean.a", "off"),
        (8, "cover.garage", "open"),
        (10, "light.kitchen", "unavailable"),
        (13, "light.kitchen", "on"),
        (16, "light.kitchen", "off"),
        (19, "cover.garage", "closed"),
        (20, "input_boolean.b", "on"),
    ]
    hass.states.async_set("light.kitchen", "off")
    hass.states.async_set("cover.garage", "closed")
    for minute, entity_id, state in steps:
        freezer.move_to(NOW + timedelta(minutes=minute))
        if entity_id.startswith("input_boolean"):
            await hass.services.async_call(
                "input_boolean", f"turn_{state}", {"entity_id": entity_id}
            )
            await hass.async_block_till_done()
        else:
            hass.states.async_set(entity_id, state)
    freezer.move_to(NOW + timedelta(minutes=25))

    call = await connect(hass_read_only_access_token)
    response = await call(type="house_timeline/day", date="2027-05-05", intervals=True)
    result = response["result"]
    assert result["unavailable"] == []
    facts = {
        entity_id: [item[:2] for item in found if item[2] == "executed"]
        for entity_id, found in devices(result).items()
    }
    ours = {entity_id: found for entity_id, found in facts.items() if found}
    assert ours == {
        "input_boolean.a": [("10:01", "10:06")],
        "light.kitchen": [("10:03", "10:10"), ("10:13", "10:16")],
        "cover.garage": [("10:08", "10:19")],
        "input_boolean.b": [("10:20", "10:25")],
    }

    # To samo policzone z odpowiedzi natywnej historii HA.
    native = await call(
        type="history/history_during_period",
        start_time="2027-05-05T00:00:00+02:00",
        end_time="2027-05-05T10:25:00+02:00",
        entity_ids=entities,
        minimal_response=True,
        no_attributes=True,
    )
    expected: dict[str, list[tuple[str | None, str | None]]] = {}
    until = (NOW + timedelta(minutes=25)).timestamp()
    for entity_id, states in native["result"].items():
        for index, state in enumerate(states):
            if not active(entity_id, state["s"]):
                continue
            end = states[index + 1]["lu"] if index + 1 < len(states) else until
            expected.setdefault(entity_id, []).append(
                tuple(
                    clock(dt_util.utc_from_timestamp(moment).isoformat())
                    for moment in (state.get("lc", state["lu"]), end)
                )
            )
    assert ours == expected

    # Przedział wie, które zdarzenia osi go zaczęły i zakończyły.
    [lamp] = [d for d in result["devices"] if d["entity_id"] == "input_boolean.a"]
    ids = {event["id"] for event in result["events"]}
    first = lamp["intervals"][0]
    assert {first["start_event"], first["end_event"]} < ids
    # Włączona teraz i bez planu wyłączenia: przedział zostaje otwarty.
    assert devices(result)["input_boolean.b"][-1] == ("10:25", None, "planned")

    # Bez prośby o przedziały nie pytamy recordera o stany.
    plain = await call(type="house_timeline/day", date="2027-05-05")
    assert plain["result"]["devices"] is None


async def test_planned_intervals_conflicts_and_unpredictable_automations(
    connect: Connect, home: None, hass: HomeAssistant, hass_read_only_access_token: str
) -> None:
    hass.states.async_set("light.porch", "on")
    call = await connect(hass_read_only_access_token)
    response = await call(type="house_timeline/day", date="2027-05-05", intervals=True)
    result = response["result"]
    events = {event["source"]: event for event in result["events"]}

    assert devices(result) == {
        # Włączona teraz, żadna automatyzacja jej nie dotyczy: zostaje włączona.
        "light.porch": [("10:00", None, "planned")],
        # Włączenie o 18:00, wyłączenie przez inną automatyzację o 18:05.
        "input_boolean.a": [("18:00", "18:05", "planned")],
        # Nic jej nie wyłącza: koniec zostaje otwarty, nie zgadnięty.
        "input_boolean.b": [("18:00", None, "planned")],
        # Zależy od warunku: stan niepewny.
        "input_boolean.c": [("20:00", None, "conditional")],
    }
    [lamp] = [d for d in result["devices"] if d["entity_id"] == "input_boolean.a"]
    assert lamp["intervals"][0]["start_event"] == events["automation.evening"]["id"]
    assert lamp["intervals"][0]["end_event"] == events["automation.saver"]["id"]

    # Dwie automatyzacje o przeciwnym skutku w odstępie 5 minut.
    assert events["automation.evening"]["conflict"] == [
        {"id": events["automation.saver"]["id"], "entity_id": "input_boolean.a"}
    ]
    assert events["automation.saver"]["conflict"] == [
        {"id": events["automation.evening"]["id"], "entity_id": "input_boolean.a"}
    ]
    assert events["automation.guest"]["conflict"] == []

    # "Saver" ma też wyzwalacz stanu; wyłączona automatyzacja się nie liczy.
    assert result["anytime"] == [{"entity_id": "automation.saver", "name": "Saver"}]

    # Jutro "b" jest włączona od północy, bo plan z dziś jej nie wyłącza.
    # Lampy spoza planu jutro nie pokazujemy: to byłoby zgadywanie.
    response = await call(type="house_timeline/day", date="2027-05-06", intervals=True)
    assert devices(response["result"]) == {
        "input_boolean.b": [("00:00", None, "planned")],
        "input_boolean.a": [("18:00", "18:05", "planned")],
        "input_boolean.c": [("00:00", None, "conditional")],
    }
    past = await call(type="house_timeline/day", date="2027-05-04", intervals=True)
    assert (past["result"]["devices"], past["result"]["anytime"]) == ([], [])

    # Próg konfliktu z ustawień.
    [entry] = hass.config_entries.async_entries(DOMAIN)
    hass.config_entries.async_update_entry(entry, options={CONF_CONFLICT_MINUTES: 3})
    response = await call(type="house_timeline/day", date="2027-05-05")
    assert all(event["conflict"] == [] for event in response["result"]["events"])


async def test_device_view_shows_only_what_the_user_may_read(
    connect: Connect, home: None, hass: HomeAssistant
) -> None:
    visible = ["automation.evening", "automation.saver", "input_boolean.b"]
    restricted = MockUser().add_to_hass(hass)
    restricted.mock_policy({"entities": {"entity_ids": dict.fromkeys(visible, True)}})
    refresh = await hass.auth.async_create_refresh_token(restricted, CLIENT_ID)
    call = await connect(hass.auth.async_create_access_token(refresh))
    response = await call(type="house_timeline/day", date="2027-05-05", intervals=True)
    result = response["result"]

    assert devices(result) == {"input_boolean.b": [("18:00", None, "planned")]}
    # Spór toczy się o encję, której użytkownik nie widzi.
    assert all(event["conflict"] == [] for event in result["events"])
    assert [item["entity_id"] for item in result["anytime"]] == ["automation.saver"]


def test_trigger_description_naming_a_hidden_entity_is_removed(
    hass: HomeAssistant,
) -> None:
    user = MockUser().add_to_hass(hass)
    user.mock_policy({"entities": {"entity_ids": {"automation.on": True}}})
    event = {**planned("on", 7, "on"), "status": "executed", "effects": []}
    event["cause"]["description"] = "time set in input_datetime.wake"
    [shown] = _visible([event], user)
    assert shown["cause"]["description"] is None

    event["cause"]["description"] = "time pattern"
    [shown] = _visible([event], user)
    assert shown["cause"]["description"] == "time pattern"
