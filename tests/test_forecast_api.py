"""Prognoza w API karty, w kalendarzu i w migawce dnia."""

import json
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from helpers import Connect, setup_home, turn_on
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    CLIENT_ID,
    MockConfigEntry,
    MockUser,
    async_fire_time_changed,
)

from custom_components.house_timeline.const import DOMAIN
from custom_components.house_timeline.snapshot import KEY as SNAPSHOT_KEY

WARSAW = ZoneInfo("Europe/Warsaw")
NOW = datetime(2027, 5, 5, 10, tzinfo=WARSAW)
AUTOMATIONS = [
    {
        "id": "morning",
        "alias": "Morning",
        "triggers": [{"trigger": "time", "at": ["07:00", "21:00"]}],
        "actions": [
            {"variables": {"pin": "4321"}},
            {"event": "door_code", "event_data": {"code": "4321"}},
            turn_on("input_boolean.a"),
        ],
    },
    {
        "id": "maybe",
        "alias": "Maybe",
        "triggers": [{"trigger": "time", "at": "22:00"}],
        "conditions": [
            {"condition": "state", "entity_id": "input_boolean.b", "state": "on"},
            "{{ states('input_boolean.c') == '4321' }}",
        ],
        "actions": [],
    },
    {
        "id": "often",
        "alias": "Often",
        "triggers": [{"trigger": "time_pattern", "minutes": "/10"}],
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


async def events_of(call: Any, date: str) -> dict[str, list[dict[str, Any]]]:
    response = await call(type="house_timeline/day", date=date)
    assert response["success"], response
    assert response["result"]["unavailable"] == []
    found: dict[str, list[dict[str, Any]]] = {}
    for event in response["result"]["events"]:
        found.setdefault(event["source"], []).append(event)
    return found


async def test_rest_of_today_is_forecast_without_admin_rights(
    connect: Connect, home: None, hass_read_only_access_token: str
) -> None:
    call = await connect(hass_read_only_access_token)
    response = await call(type="house_timeline/day", date="2027-05-05")
    events = await events_of(call, "2027-05-05")

    # 07:00 już minęła: prognoza zaczyna się od "teraz".
    [evening] = events["automation.morning"]
    assert evening["start"] == "2027-05-05T19:00:00+00:00"
    assert (evening["status"], evening["name"]) == ("planned", "Morning")
    assert evening["cause"]["kind"] == "time"
    assert evening["effects"] == [
        {
            "entity_id": "input_boolean.a",
            "state": "on",
            "at": "2027-05-05T19:00:00+00:00",
            "link": "certain",
        }
    ]

    [maybe] = events["automation.maybe"]
    assert maybe["status"] == "conditional"
    assert maybe["reason"] == {
        "conditions": [
            {"kind": "state", "entities": ["input_boolean.b"]},
            {"kind": "template", "entities": []},
        ]
    }

    [often] = events["automation.often"]
    assert often["start"] == "2027-05-05T08:00:00+00:00"
    assert often["repeat"] == {"count": 84, "every_s": 600}

    text = json.dumps(response)
    assert "4321" not in text
    assert "door_code" not in text


async def test_other_days(
    connect: Connect, home: None, hass_read_only_access_token: str
) -> None:
    call = await connect(hass_read_only_access_token)

    tomorrow = await events_of(call, "2027-05-06")
    assert [event["start"] for event in tomorrow["automation.morning"]] == [
        "2027-05-06T05:00:00+00:00",
        "2027-05-06T19:00:00+00:00",
    ]
    assert await events_of(call, "2027-05-04") == {}
    # Prognoza obejmuje 14 pełnych dni po dzisiejszym.
    last = await events_of(call, "2027-05-19")
    assert len(last["automation.morning"]) == 2
    assert await events_of(call, "2027-05-20") == {}


async def test_hidden_entities_are_removed_from_the_forecast(
    connect: Connect, home: None, hass: HomeAssistant
) -> None:
    visible = ["automation.morning", "automation.maybe"]
    restricted = MockUser().add_to_hass(hass)
    restricted.mock_policy({"entities": {"entity_ids": dict.fromkeys(visible, True)}})
    refresh = await hass.auth.async_create_refresh_token(restricted, CLIENT_ID)
    call = await connect(hass.auth.async_create_access_token(refresh))
    events = await events_of(call, "2027-05-05")

    assert set(events) == set(visible)
    assert events["automation.morning"][0]["effects"] == []
    assert events["automation.maybe"][0]["reason"] == {
        "conditions": [
            {"kind": "state", "entities": []},
            {"kind": "template", "entities": []},
        ]
    }


async def test_forecast_failure_leaves_the_history(
    connect: Connect, home: None, hass_read_only_access_token: str
) -> None:
    call = await connect(hass_read_only_access_token)
    with patch(
        "custom_components.house_timeline.websocket.async_read",
        side_effect=AttributeError("raw_config"),
    ):
        response = await call(type="house_timeline/day", date="2027-05-05")
    assert response["success"]
    assert response["result"]["unavailable"] == ["forecast"]
    assert response["result"]["events"] == []


@pytest.mark.usefixtures("home", "enable_custom_integrations")
async def test_forecast_works_without_the_recorder(
    hass: HomeAssistant, hass_ws_client: Any, hass_read_only_access_token: str
) -> None:
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    client = await hass_ws_client(hass, hass_read_only_access_token)

    await client.send_json_auto_id({"type": "house_timeline/day", "date": "2027-05-05"})
    today = (await client.receive_json())["result"]
    assert today["unavailable"] == ["history"]
    assert len(today["events"]) == 3

    await client.send_json_auto_id({"type": "house_timeline/day", "date": "2027-05-06"})
    assert (await client.receive_json())["result"]["unavailable"] == []


async def test_unexplained_change_is_linked_to_the_run_that_aimed_at_it(
    connect: Connect, hass: HomeAssistant, hass_read_only_access_token: str
) -> None:
    await setup_home(
        hass,
        [
            {
                "id": "go",
                "alias": "Go",
                "triggers": [{"trigger": "event", "event_type": "go"}],
                "actions": [turn_on("input_boolean.a")],
            }
        ],
    )
    # Encja jest już włączona, więc samo uruchomienie niczego nie zmienia: tak
    # wygląda urządzenie, które potwierdza stan z opóźnieniem i bez contextu.
    await hass.services.async_call(
        "input_boolean", "turn_on", {"entity_id": "input_boolean.a"}, blocking=True
    )
    hass.bus.async_fire("go")
    await hass.async_block_till_done()
    hass.states.async_set("input_boolean.a", "off")
    hass.states.async_set("input_boolean.a", "on")

    call = await connect(hass_read_only_access_token)
    date = datetime.now(ZoneInfo(hass.config.time_zone)).date().isoformat()
    events = await events_of(call, date)

    [run] = events["automation.go"]
    assert [(e["entity_id"], e["state"], e["link"]) for e in run["effects"]] == [
        ("input_boolean.a", "on", "probable")
    ]
    # Włączenie sprzed uruchomienia i wyłączenie, które nie było celem akcji,
    # zostają bez znanej przyczyny.
    unexplained = [
        (e["entity_id"], e["state"])
        for event in events[None]
        if event["cause"]["kind"] == "unknown"
        for e in event["effects"]
    ]
    assert unexplained == [("input_boolean.a", "on"), ("input_boolean.a", "off")]


@pytest.fixture
async def calendar(hass: HomeAssistant, home: None) -> None:
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def calendar_events(hass: HomeAssistant, days: int) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": "calendar.house_timeline",
            "start_date_time": NOW - timedelta(days=1),
            "end_date_time": NOW + timedelta(days=days),
        },
        blocking=True,
        return_response=True,
    )
    return response["calendar.house_timeline"]["events"]


@pytest.mark.usefixtures("enable_custom_integrations", "calendar")
async def test_calendar_shows_the_forecast(hass: HomeAssistant) -> None:
    state = hass.states.get("calendar.house_timeline")
    assert state.state == "off"
    assert state.attributes["message"] == "Morning"
    assert state.attributes["start_time"] == "2027-05-05 21:00:00"

    events = await calendar_events(hass, 1)
    # Bez przeszłości i bez serii gęstszej niż co godzinę ("Often").
    assert [(event["start"], event["summary"]) for event in events] == [
        ("2027-05-05T21:00:00+02:00", "Morning"),
        ("2027-05-05T22:00:00+02:00", "Conditional: Maybe"),
        ("2027-05-06T07:00:00+02:00", "Morning"),
    ]
    assert events[0]["end"] == "2027-05-05T21:01:00+02:00"

    hass.config.language = "pl"
    events = await calendar_events(hass, 1)
    assert events[1]["summary"] == "Warunkowo: Maybe"

    far = await calendar_events(hass, 60)
    assert far[-1]["start"] == "2027-05-19T22:00:00+02:00"
    assert "4321" not in json.dumps(far)


@pytest.mark.usefixtures("enable_custom_integrations", "home")
async def test_daily_snapshot(
    hass: HomeAssistant, hass_storage: dict[str, Any], freezer: FrozenDateTimeFactory
) -> None:
    kept = {"from": "2027-04-25T00:00:00+02:00", "events": []}
    hass_storage[SNAPSHOT_KEY] = {
        "version": 1,
        "key": SNAPSHOT_KEY,
        "data": {"2027-04-20": kept, "2027-04-25": kept},
    }
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def starts(day: str) -> list[str]:
        saved = hass_storage[SNAPSHOT_KEY]["data"][day]
        return [event["start"][:16] for event in saved["events"]]

    # HA nie działał o północy: plan od chwili startu. Starsze niż 14 dni znikają.
    assert sorted(hass_storage[SNAPSHOT_KEY]["data"]) == ["2027-04-25", "2027-05-05"]
    assert starts("2027-05-05") == [
        "2027-05-05T08:00",
        "2027-05-05T19:00",
        "2027-05-05T20:00",
    ]

    # Zmiana w ciągu dnia nie rusza zapisanego planu.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(starts("2027-05-05")) == 3

    midnight = datetime(2027, 5, 6, 0, 0, 6, tzinfo=WARSAW)
    freezer.move_to(midnight)
    async_fire_time_changed(hass, midnight)
    await hass.async_block_till_done()
    assert starts("2027-05-06") == [
        "2027-05-05T22:00",
        "2027-05-06T05:00",
        "2027-05-06T19:00",
        "2027-05-06T20:00",
    ]

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert SNAPSHOT_KEY not in hass_storage

