"""Pominięte uruchomienia: z traces, przez zdarzenie HA i recorder, na oś."""

import json
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from helpers import Connect, on_event, setup_home, spin, turn_on
from homeassistant.components.recorder import get_instance
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    CLIENT_ID,
    MockUser,
    async_fire_time_changed,
)

from custom_components.house_timeline.const import (
    DEFAULT_DOMAINS,
    DOMAIN,
    EVENT_SKIPPED,
)
from custom_components.house_timeline.history import read_day
from custom_components.house_timeline.snapshot import KEY as SNAPSHOT_KEY
from custom_components.house_timeline.sources import async_read, read_skipped

WARSAW = ZoneInfo("Europe/Warsaw")
NOW = datetime(2027, 5, 5, 10, tzinfo=WARSAW)
AUTOMATIONS = [
    {
        "id": "guarded",
        "alias": "Guarded",
        "triggers": [{"trigger": "state", "entity_id": "input_boolean.c", "to": "on"}],
        "conditions": [
            {"condition": "state", "entity_id": "input_boolean.a", "state": "off"},
            {
                "condition": "or",
                "conditions": [
                    {
                        "condition": "state",
                        "entity_id": "input_boolean.b",
                        "state": "on",
                    },
                    "{{ states('input_boolean.b') == '4321' }}",
                ],
            },
            {"condition": "state", "entity_id": "input_boolean.c", "state": "off"},
        ],
        "actions": [turn_on("input_boolean.a")],
    },
    {
        "id": "slow",
        "alias": "Slow",
        "triggers": on_event("slow"),
        "actions": [{"variables": {"pin": "4321"}}, {"delay": 30}],
    },
    {
        "alias": "Without id",
        "triggers": on_event("slow"),
        "conditions": ["{{ false }}"],
        "actions": [],
    },
    {
        "id": "morning",
        "alias": "Morning",
        "triggers": [{"trigger": "time", "at": ["07:00", "09:59:30", "21:00"]}],
        "conditions": [
            {"condition": "state", "entity_id": "input_boolean.b", "state": "on"}
        ],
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


async def skip_runs(hass: HomeAssistant, guarded: int) -> None:
    """Wywołaj niespełniony warunek `guarded` razy i jedno „already running”."""
    for _ in range(guarded):
        await hass.services.async_call(
            "input_boolean", "toggle", {"entity_id": "input_boolean.c"}, blocking=True
        )
        await hass.services.async_call(
            "input_boolean", "toggle", {"entity_id": "input_boolean.c"}, blocking=True
        )
    for _ in range(2):
        hass.bus.async_fire("slow")
        await spin()


async def test_skipped_runs_are_read_from_traces(
    hass: HomeAssistant, home: None, freezer: FrozenDateTimeFactory
) -> None:
    await async_read(hass, DEFAULT_DOMAINS)
    since = dt_util.utcnow()
    await skip_runs(hass, 2)
    freezer.tick(30)
    await hass.services.async_call(
        "input_boolean", "turn_on", {"entity_id": "input_boolean.c"}, blocking=True
    )
    until = since + timedelta(seconds=60)

    skipped = read_skipped(hass, since, until)
    assert skipped == [
        {
            "entity_id": "automation.guarded",
            "name": "Guarded",
            "reason": "conditions",
            "count": 3,
            "at_least": False,
            "first": since.isoformat(),
            "last": (since + timedelta(seconds=30)).isoformat(),
            "trigger": "state of input_boolean.c",
            "trigger_entity_id": "input_boolean.c",
            # Tylko warunek, który zatrzymał uruchomienie: grupa z jej encjami.
            "conditions": [{"kind": "or", "entities": ["input_boolean.b"]}],
        },
        {
            "entity_id": "automation.slow",
            "name": "Slow",
            "reason": "running",
            "count": 1,
            "at_least": False,
            "first": since.isoformat(),
            "last": since.isoformat(),
            "trigger": "event 'slow'",
            "trigger_entity_id": None,
            "conditions": [],
        },
    ]
    assert "4321" not in json.dumps(skipped)

    # Następny odczyt zaczyna się tam, gdzie skończył się poprzedni.
    assert read_skipped(hass, until, until + timedelta(seconds=60)) == []
    assert len(read_skipped(hass, since, since + timedelta(seconds=1))) == 2

    freezer.tick(60)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_more_skips_than_traces_are_counted_from_below(
    hass: HomeAssistant, home: None
) -> None:
    since = dt_util.utcnow()
    await skip_runs(hass, 7)

    guarded = read_skipped(hass, since, since + timedelta(seconds=60))[0]
    # HA trzyma 5 ostatnich traces; bez wcześniejszego odczytu konfiguracji
    # nie wiemy, który warunek zawiódł.
    assert (guarded["count"], guarded["at_least"]) == (5, True)
    assert guarded["conditions"] == []


async def test_skipped_runs_reach_the_timeline_without_admin_rights(
    connect: Connect,
    home: None,
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    hass_read_only_access_token: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    call = await connect(hass_read_only_access_token)
    # Pierwsze zapytanie karty zostawia zwalidowaną konfigurację w pamięci.
    await call(type="house_timeline/day", date="2027-05-05")
    await skip_runs(hass, 2)

    async def day() -> dict[str, Any]:
        # Nowe połączenie: skok zegara zamyka poprzednie.
        call = await connect(hass_read_only_access_token)
        response = await call(type="house_timeline/day", date="2027-05-05")
        assert response["success"], response
        assert response["result"]["unavailable"] == []
        return response["result"]

    def skipped(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {
            event["source"]: event
            for event in result["events"]
            if event["status"] == "skipped"
        }

    freezer.tick(61)
    async_fire_time_changed(hass)
    result = await day()
    events = skipped(result)

    guarded = events["automation.guarded"]
    assert guarded["start"] == "2027-05-05T08:00:00+00:00"
    assert guarded["name"] == "Guarded"
    assert guarded["cause"] == {
        "kind": "state",
        "entity_id": "input_boolean.c",
        "event_id": None,
        "description": "state of input_boolean.c",
    }
    assert guarded["reason"] == {
        "skip": "conditions",
        "conditions": [{"kind": "or", "entities": ["input_boolean.b"]}],
    }
    assert guarded["repeat"] == {"count": 2, "every_s": None, "at_least": False}
    assert guarded["effects"] == []

    slow = events["automation.slow"]
    assert slow["reason"] == {"skip": "running", "conditions": []}
    assert slow["repeat"] is None
    assert set(events) == {"automation.guarded", "automation.slow"}
    # Pierwsze uruchomienie "Slow" się odbyło: jest na osi obok pominięcia.
    assert [
        event["status"]
        for event in result["events"]
        if event["source"] == "automation.slow"
    ] == ["executed", "skipped"]

    text = json.dumps(result)
    assert "4321" not in text

    # Pominięcia są w recorderze: zostają po ponownym uruchomieniu integracji
    # i nie są zgłaszane drugi raz.
    [entry] = hass.config_entries.async_entries(DOMAIN)
    await hass.config_entries.async_reload(entry.entry_id)
    freezer.tick(61)
    async_fire_time_changed(hass)
    assert skipped(await day()) == events


async def test_skip_reported_after_midnight_stays_on_its_day(
    connect: Connect, hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    midnight = datetime(2027, 5, 6, tzinfo=WARSAW)
    late = (midnight - timedelta(seconds=10)).isoformat()
    # Odczyt traces następuje do minuty po fakcie, tu już następnego dnia.
    freezer.move_to(midnight + timedelta(seconds=40))
    hass.bus.async_fire(
        EVENT_SKIPPED,
        {
            "entity_id": "automation.x",
            "reason": "running",
            "count": 1,
            "first": late,
            "last": late,
        },
    )
    # Zdarzenie o tej nazwie może wysłać każdy: zepsute nie psuje osi.
    for broken in (
        {"reason": "failed_conditions"},
        {"entity_id": "automation.x", "reason": "?", "count": 1, "first": late},
        {"entity_id": "automation.x", "reason": "running", "count": "many"},
        {"entity_id": "automation.x", "reason": "running", "count": 1, "first": 5},
    ):
        hass.bus.async_fire(EVENT_SKIPPED, broken)
    await hass.async_block_till_done()
    recorder = get_instance(hass)
    await recorder.async_block_till_done()

    def read(start: datetime) -> list[Any]:
        return read_day(hass, start, start + timedelta(days=1), frozenset(), {})

    [event] = await recorder.async_add_executor_job(read, midnight - timedelta(days=1))
    assert (event["status"], event["source"]) == ("skipped", "automation.x")
    assert event["start"].isoformat() == late
    assert event["cause"]["kind"] == "unknown"
    assert await recorder.async_add_executor_job(read, midnight) == []


async def test_skipped_run_hides_what_the_user_may_not_read(
    connect: Connect, home: None, hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    restricted = MockUser().add_to_hass(hass)
    restricted.mock_policy({"entities": {"entity_ids": {"automation.guarded": True}}})
    refresh = await hass.auth.async_create_refresh_token(restricted, CLIENT_ID)
    call = await connect(hass.auth.async_create_access_token(refresh))
    await call(type="house_timeline/day", date="2027-05-05")
    await skip_runs(hass, 1)
    freezer.tick(61)
    async_fire_time_changed(hass)

    response = await call(type="house_timeline/day", date="2027-05-05")
    [guarded] = response["result"]["events"]
    assert guarded["status"] == "skipped"
    assert guarded["cause"] == {
        "kind": "state",
        "entity_id": None,
        "event_id": None,
        "description": None,
    }
    assert guarded["reason"] == {
        "skip": "conditions",
        "conditions": [{"kind": "or", "entities": []}],
    }


async def test_trace_failure_stops_only_the_skipped_runs(
    connect: Connect,
    home: None,
    hass: HomeAssistant,
    hass_read_only_access_token: str,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await skip_runs(hass, 1)
    with patch(
        "custom_components.house_timeline.read_skipped",
        side_effect=AttributeError("runs"),
    ) as read:
        for _ in range(3):
            freezer.tick(61)
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
    # Jeden wpis w logu, potem cisza: nie zalewamy logu co minutę.
    assert read.call_count == 1
    assert caplog.text.count("Reading traces failed") == 1

    call = await connect(hass_read_only_access_token)
    response = await call(type="house_timeline/day", date="2027-05-05")
    assert response["result"]["unavailable"] == []
    statuses = {event["status"] for event in response["result"]["events"]}
    assert statuses == {"executed", "conditional"}


async def test_plan_is_compared_with_what_happened(
    connect: Connect,
    home: None,
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    hass_read_only_access_token: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    call = await connect(hass_read_only_access_token)
    result = (await call(type="house_timeline/day", date="2027-05-05"))["result"]
    [evening] = result["events"]
    assert evening["start"][11:16] == "19:00"

    # Dzień, w którym HA działał od północy: migawka z trzema uruchomieniami.
    def planned(start: str) -> dict[str, Any]:
        return {**evening, "id": start, "start": start}

    hass_storage[SNAPSHOT_KEY] = {
        "version": 1,
        "key": SNAPSHOT_KEY,
        "data": {
            "2027-05-05": {
                "from": "2027-05-04T22:00:00+00:00",
                "events": [
                    planned("2027-05-05T05:00:00+00:00"),
                    planned("2027-05-05T07:59:30+00:00"),
                    planned("2027-05-05T19:00:00+00:00"),
                ],
            }
        },
    }
    [entry] = hass.config_entries.async_entries(DOMAIN)
    await hass.config_entries.async_reload(entry.entry_id)

    result = (await call(type="house_timeline/day", date="2027-05-05"))["result"]
    # 07:59:30 jest zbyt świeże: pominięcie mogło jeszcze nie dotrzeć.
    assert result["plan"] == {
        "since": "2027-05-04T22:00:00+00:00",
        "planned": 1,
        "executed": 0,
        "skipped": 0,
        "missed": 1,
    }
    statuses = [(event["start"][11:16], event["status"]) for event in result["events"]]
    assert statuses == [("05:00", "missed"), ("19:00", "conditional")]
    [gone, _] = result["events"]
    assert gone["reason"] == {
        "conditions": [{"kind": "state", "entities": ["input_boolean.b"]}]
    }

    # Plan liczy się z tego, co użytkownik widzi: liczby też coś zdradzają.
    restricted = MockUser().add_to_hass(hass)
    restricted.mock_policy({"entities": {"entity_ids": {"automation.guarded": True}}})
    refresh = await hass.auth.async_create_refresh_token(restricted, CLIENT_ID)
    narrow = await connect(hass.auth.async_create_access_token(refresh))
    hidden = (await narrow(type="house_timeline/day", date="2027-05-05"))["result"]
    assert hidden["events"] == []
    assert hidden["plan"]["planned"] == 0

    # Dzień bez migawki i dzień przyszły nie mają czego porównywać.
    for date in ("2027-05-04", "2027-05-06"):
        other = (await call(type="house_timeline/day", date=date))["result"]
        assert other["plan"] is None
