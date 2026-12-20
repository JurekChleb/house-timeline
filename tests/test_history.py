"""Przeszłość na osi: składanie łańcuchów i odczyt recordera przez API."""

import json
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from helpers import Connect, on_event, setup_home, spin, turn_on
from homeassistant.auth.models import User
from homeassistant.components.recorder import get_instance
from homeassistant.core import Context, HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import ulid_to_bytes
from pytest_homeassistant_custom_component.common import (
    CLIENT_ID,
    MockUser,
    async_fire_time_changed,
)

from custom_components.house_timeline.const import DEFAULT_DOMAINS
from custom_components.house_timeline.forecast import Target
from custom_components.house_timeline.history import Row, build_events, read_day

A, B, C, D, E_ = (bytes([n]) * 16 for n in range(1, 6))


def run(at: float, context: bytes, parent: bytes | None = None, **extra: Any) -> Row:
    return Row(at, context, parent, False, "run", "automation.x", name="x", **extra)


def change(
    at: float,
    context: bytes,
    entity_id: str,
    parent: bytes | None = None,
    by_user: bool = False,
) -> Row:
    return Row(at, context, parent, by_user, "state", entity_id, "on")


def test_cause_comes_from_the_trigger_when_nothing_else_is_known() -> None:
    events = build_events(
        [
            run(1, A, trigger="time"),
            run(2, B, trigger="time pattern"),
            run(3, C, trigger="sun event sunset"),
            run(4, D, trigger="mqtt topic x"),
            run(5, E_),
        ],
        {},
        {},
    )
    kinds = [event["cause"]["kind"] for event in events]
    assert kinds == ["time", "time", "sun", "unknown", "unknown"]
    assert events[3]["cause"]["description"] == "mqtt topic x"


def test_change_without_a_run_joins_the_event_that_caused_it() -> None:
    [event] = build_events(
        [
            run(1, A, trigger="time"),
            change(2, A, "climate.room"),
            change(3, B, "switch.heater", parent=A),
        ],
        {},
        {},
    )
    assert [effect["entity_id"] for effect in event["effects"]] == [
        "climate.room",
        "switch.heater",
    ]
    assert event["end"] == dt_util.utc_from_timestamp(3)


def test_manual_and_unexplained_changes() -> None:
    manual, unexplained = build_events(
        [change(1, A, "light.a", by_user=True), change(2, B, "light.b")], {}, {}
    )
    assert (manual["source"], manual["cause"]["kind"]) == (None, "user")
    assert (unexplained["source"], unexplained["cause"]["kind"]) == (None, "unknown")


def test_runs_without_effects_collapse_into_one_entry() -> None:
    rows = [run(at, bytes([at]) * 16, trigger="time") for at in range(10, 14)]
    rows.append(change(13.5, bytes([12]) * 16, "sensor.untracked"))
    rows[-1] = Row(13.5, E_, bytes([12]) * 16, False, "run", "automation.child")
    series, child = build_events(rows, {}, {})

    assert series["repeat"] == {"count": 4, "every_s": None}
    assert series["end"] == dt_util.utc_from_timestamp(13)
    assert child["cause"]["kind"] == "automation"
    assert ulid_to_bytes(child["cause"]["event_id"]) == bytes([10]) * 16


def test_unexplained_change_joins_the_run_that_aimed_at_it() -> None:
    def link(*rows: Row) -> list[list[tuple[str, str, str]]]:
        targets = {
            "automation.x": [
                Target("light.slow", "on", timedelta(0), True),
                Target("light.later", None, timedelta(seconds=300), True),
                Target("light.waited", "on", None, True),
            ]
        }
        events = build_events([run(100, A, trigger="time"), *rows], {}, targets)
        return [
            [(e["entity_id"], e["state"], e["link"]) for e in event["effects"]]
            for event in events
        ]

    # Urządzenie potwierdziło stan po 20 s, bez związku z uruchomieniem.
    assert link(change(120, B, "light.slow")) == [[("light.slow", "on", "probable")]]
    # Akcja po delay: okno liczy się od spodziewanej chwili akcji.
    assert link(change(430, B, "light.later")) == [
        [("light.later", "on", "probable")]
    ]
    early = change(250, B, "light.later")
    assert link(early) == [[], [("light.later", "on", "certain")]]
    # Za późno, przed uruchomieniem, inna encja albo nieznany czas akcji.
    for row in (
        change(161, B, "light.slow"),
        change(99, B, "light.slow"),
        change(120, B, "light.other"),
        change(120, B, "light.waited"),
    ):
        assert [len(effects) for effects in link(row)] in ([0, 1], [1, 0])
    # Akcja włącza, a encja się wyłączyła: to nie jej skutek.
    off = Row(120, B, None, False, "state", "light.slow", "off")
    assert link(off) == [[], [("light.slow", "off", "certain")]]
    # Zmiana ze znaną przyczyną zostaje przy swojej przyczynie.
    by_user = change(120, B, "light.slow", by_user=True)
    assert link(by_user) == [[], [("light.slow", "on", "certain")]]


def test_run_with_a_probable_effect_is_not_folded_into_a_series() -> None:
    targets = {"automation.x": [Target("light.slow", "on", timedelta(0), True)]}
    rows = [run(at, bytes([at]) * 16, trigger="time") for at in (10, 20, 30, 40)]
    events = build_events([*rows, change(25, E_, "light.slow")], {}, targets)
    assert [(event["repeat"], len(event["effects"])) for event in events] == [
        (None, 0),
        (None, 1),
        (None, 0),
        (None, 0),
    ]


def skip(at: float, count: int = 1, reason: str = "conditions", **repeat: Any) -> Any:
    start = dt_util.utc_from_timestamp(at)
    return {
        "id": f"skip-{at}",
        "start": start,
        "end": start + timedelta(seconds=20) if count > 1 else None,
        "source": "automation.x",
        "name": "x",
        "status": "skipped",
        "cause": {
            "kind": "time",
            "entity_id": None,
            "event_id": None,
            "description": "time pattern",
        },
        "effects": [],
        "repeat": {"count": count, "every_s": None, **repeat} if count > 1 else None,
        "reason": {"skip": reason, "conditions": []},
    }


def test_consecutive_skips_with_one_reason_fold_into_one_entry() -> None:
    # Jeden odczyt traces na minutę: migający czujnik dałby setki wpisów.
    skipped = [
        skip(60, 5, at_least=True),
        skip(120, 5),
        skip(180),
        skip(300, reason="running"),
        skip(360),
        skip(420, 2),
    ]
    events = build_events([run(240, A, trigger="time pattern")], {}, {}, skipped)

    assert [(event["status"], event["start"].timestamp()) for event in events] == [
        ("skipped", 60),
        ("executed", 240),
        ("skipped", 300),
        ("skipped", 360),
        ("skipped", 420),
    ]
    folded = events[0]
    assert folded["repeat"] == {"count": 11, "every_s": None, "at_least": True}
    assert folded["end"].timestamp() == 180
    assert folded["reason"] == {"skip": "conditions", "conditions": []}
    # Uruchomienie i inny powód przerywają serię, a dwa wpisy to jeszcze nie seria.
    assert events[3]["repeat"] is None
    assert events[4]["repeat"] == {"count": 2, "every_s": None}


def test_two_runs_are_not_a_series() -> None:
    events = build_events([run(1, A), run(2, B)], {}, {})
    assert [event["repeat"] for event in events] == [None, None]


def today() -> str:
    return dt_util.now().date().isoformat()


async def day(call: Callable[..., Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    response = await call(type="house_timeline/day", date=today())
    assert response["success"], response
    return {event["source"]: event for event in response["result"]["events"]}


async def chain_home(hass: HomeAssistant, user: User) -> None:
    """Dom z czterema przyczynami: zdarzenie, automatyzacja, użytkownik, czujnik."""
    await setup_home(
        hass,
        [
            {
                "id": "first",
                "alias": "First",
                "triggers": on_event("go"),
                "actions": [turn_on("input_boolean.a")],
            },
            {
                "id": "second",
                "alias": "Second",
                "triggers": [
                    {"trigger": "state", "entity_id": "input_boolean.a", "to": "on"}
                ],
                "actions": [turn_on("input_boolean.b")],
            },
            {
                "id": "after_manual",
                "alias": "After manual",
                "triggers": [
                    {"trigger": "state", "entity_id": "input_boolean.c", "to": "on"}
                ],
                "actions": [{"event": "door_code", "event_data": {"code": "4321"}}],
            },
            {
                "id": "on_motion",
                "alias": "On motion",
                "triggers": [
                    {
                        "trigger": "state",
                        "entity_id": "binary_sensor.motion",
                        "to": "on",
                    }
                ],
                "actions": [],
            },
        ],
    )
    hass.bus.async_fire("go")
    await hass.async_block_till_done()
    await hass.services.async_call(
        "input_boolean",
        "turn_on",
        {"entity_id": "input_boolean.c"},
        blocking=True,
        context=Context(user_id=user.id),
    )
    hass.states.async_set("binary_sensor.motion", "off")
    hass.states.async_set("binary_sensor.motion", "on")
    await hass.async_block_till_done()


def effects(event: dict[str, Any]) -> list[tuple[str, str]]:
    return [(effect["entity_id"], effect["state"]) for effect in event["effects"]]


async def test_day_without_admin_rights(
    connect: Connect,
    hass: HomeAssistant,
    hass_admin_user: User,
    hass_read_only_access_token: str,
) -> None:
    await chain_home(hass, hass_admin_user)
    call = await connect(hass_read_only_access_token)
    response = await call(type="house_timeline/day", date=today())
    events = await day(call)

    first = events["automation.first"]
    assert first["name"] == "First"
    assert first["status"] == "executed"
    assert first["cause"]["description"] == "event 'go'"
    assert effects(first) == [("input_boolean.a", "on")]

    second = events["automation.second"]
    assert second["cause"] == {
        "kind": "automation",
        "entity_id": "automation.first",
        "event_id": first["id"],
        "description": "state of input_boolean.a",
    }
    assert effects(second) == [("input_boolean.b", "on")]

    manual = events[None]
    assert manual["cause"]["kind"] == "user"
    assert effects(manual) == [("input_boolean.c", "on")]
    after_manual = events["automation.after_manual"]
    assert after_manual["cause"]["kind"] == "user"
    assert after_manual["cause"]["event_id"] == manual["id"]
    assert after_manual["effects"] == []

    on_motion = events["automation.on_motion"]
    assert on_motion["cause"]["kind"] == "state"
    assert on_motion["cause"]["entity_id"] == "binary_sensor.motion"
    assert len(events) == 5

    text = json.dumps(response)
    assert "4321" not in text
    assert hass_admin_user.id not in text


async def test_every_logbook_run_is_on_the_timeline(
    connect: Connect,
    hass: HomeAssistant,
    hass_admin_user: User,
    hass_read_only_access_token: str,
) -> None:
    assert await async_setup_component(hass, "logbook", {})
    await chain_home(hass, hass_admin_user)
    call = await connect(hass_read_only_access_token)
    events = await day(call)
    start = (dt_util.utcnow() - timedelta(minutes=5)).isoformat()
    logbook = (await call(type="logbook/get_events", start_time=start))["result"]

    runs = [row for row in logbook if row.get("domain") == "automation"]
    assert len(runs) == 4
    for row in runs:
        assert events[row["entity_id"]]["id"] == row["context_id"]

    caused = [row for row in logbook if "state" in row and "context_entity_id" in row]
    assert caused
    for row in caused:
        event = events[row["context_entity_id"]]
        assert (row["entity_id"], row["state"]) in effects(event)


async def test_hidden_entities_are_removed(
    connect: Connect, hass: HomeAssistant, hass_admin_user: User
) -> None:
    await chain_home(hass, hass_admin_user)
    visible = ["automation.first", "automation.second", "input_boolean.b"]
    restricted = MockUser().add_to_hass(hass)
    restricted.mock_policy({"entities": {"entity_ids": dict.fromkeys(visible, True)}})
    refresh = await hass.auth.async_create_refresh_token(restricted, CLIENT_ID)
    events = await day(await connect(hass.auth.async_create_access_token(refresh)))

    assert set(events) == {"automation.first", "automation.second"}
    assert events["automation.first"]["effects"] == []
    assert effects(events["automation.second"]) == [("input_boolean.b", "on")]


async def test_run_started_before_the_window_keeps_its_source(
    connect: Connect, hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    await setup_home(
        hass,
        [
            {
                "id": "slow",
                "alias": "Slow",
                "triggers": on_event("go"),
                "actions": [
                    turn_on("input_boolean.a"),
                    {"delay": 10},
                    turn_on("input_boolean.b"),
                ],
            }
        ],
    )
    hass.bus.async_fire("go")
    await spin()
    freezer.tick(5)
    window_start = dt_util.utcnow()
    freezer.tick(6)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    recorder = get_instance(hass)
    await recorder.async_block_till_done()

    [event] = await recorder.async_add_executor_job(
        read_day,
        hass,
        window_start,
        window_start + timedelta(hours=1),
        frozenset(DEFAULT_DOMAINS),
        {},
    )
    assert event["source"] == "automation.slow"
    assert event["start"] < window_start
    assert effects(event) == [("input_boolean.b", "on")]
    assert event["cause"]["description"] == "event 'go'"


async def test_day_follows_the_clock_change(
    connect: Connect, hass: HomeAssistant, hass_read_only_access_token: str
) -> None:
    await hass.config.async_set_time_zone("Europe/Warsaw")
    call = await connect(hass_read_only_access_token)
    result = (await call(type="house_timeline/day", date="2027-03-28"))["result"]
    assert result["start"] == "2027-03-28T00:00:00+01:00"
    assert result["end"] == "2027-03-29T00:00:00+02:00"
    assert result["events"] == []
