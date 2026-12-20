"""Zachowania HA core, na których opiera się plan (PLAN.md, pkt 1).

Nie testują naszego kodu. Gdy któryś padnie po zmianie wersji HA, zmieniło się
założenie projektu, a nie integracja.
"""

from datetime import datetime, time, timedelta
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
import voluptuous as vol
from freezegun.api import FrozenDateTimeFactory
from helpers import of_entity, on_event, setup_home, spin, turn_on
from homeassistant.auth.models import User
from homeassistant.components.automation.config import (
    async_validate_config_item as validate_automation,
)
from homeassistant.components.recorder import get_instance, history
from homeassistant.components.recorder.db_schema import (
    EventData,
    Events,
    EventTypes,
    States,
    StatesMeta,
)
from homeassistant.components.script.config import (
    async_validate_config_item as validate_script,
)
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.recorder import session_scope
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import bytes_to_ulid
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from sqlalchemy import select

WARSAW = ZoneInfo("Europe/Warsaw")


async def test_context_survives_delay_and_wait(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    events = await setup_home(
        hass,
        [
            {
                "id": "parent",
                "alias": "parent",
                "triggers": on_event("go"),
                "actions": [
                    turn_on("input_boolean.a"),
                    {"delay": 10},
                    turn_on("input_boolean.b"),
                    {"wait_for_trigger": on_event("continue")},
                    turn_on("input_boolean.c"),
                ],
            },
            {
                "id": "child",
                "alias": "child",
                "triggers": [
                    {"trigger": "state", "entity_id": "input_boolean.b", "to": "on"}
                ],
                "actions": [],
            },
        ],
    )
    hass.bus.async_fire("go")
    await spin()
    freezer.tick(11)
    async_fire_time_changed(hass)
    await spin()
    hass.bus.async_fire("continue")
    await hass.async_block_till_done()

    [parent] = of_entity(events, "automation_triggered", "automation.parent")
    for name in "abc":
        [change] = of_entity(events, "state_changed", f"input_boolean.{name}")
        assert change.context.id == parent.context.id
    [child] = of_entity(events, "automation_triggered", "automation.child")
    assert child.context.parent_id == parent.context.id


async def test_timer_breaks_the_chain(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    events = await setup_home(
        hass,
        [
            {
                "id": "starter",
                "alias": "starter",
                "triggers": on_event("go"),
                "actions": [
                    {"action": "timer.start", "target": {"entity_id": "timer.t"}}
                ],
            }
        ],
    )
    hass.bus.async_fire("go")
    await hass.async_block_till_done()
    freezer.tick(6)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    [starter] = of_entity(events, "automation_triggered", "automation.starter")
    [finished] = of_entity(events, "timer.finished", "timer.t")
    assert finished.context.id != starter.context.id
    assert finished.context.parent_id is None


async def test_entity_forgets_context_after_five_seconds(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    entity = Entity()
    entity.hass = hass
    entity.entity_id = "test.slow"
    cause = Context()
    entity.async_set_context(cause)

    freezer.tick(4)
    entity.async_write_ha_state()
    assert hass.states.get("test.slow").context.id == cause.id

    freezer.tick(2)
    entity._attr_extra_state_attributes = {"changed": True}
    entity.async_write_ha_state()
    assert hass.states.get("test.slow").context.id != cause.id


async def test_skipped_runs_leave_only_traces(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    never_true = [
        {"condition": "state", "entity_id": "input_boolean.a", "state": "on"}
    ]
    events = await setup_home(
        hass,
        [
            {
                "id": "blocked",
                "alias": "blocked",
                "triggers": on_event("go"),
                "conditions": never_true,
                "actions": [],
            },
            {
                "alias": "without id",
                "triggers": on_event("go"),
                "conditions": never_true,
                "actions": [],
            },
            {
                "id": "single",
                "alias": "single",
                "triggers": on_event("go_single"),
                "actions": [{"delay": 60}],
            },
        ],
    )
    for _ in range(7):
        hass.bus.async_fire("go")
        await spin()
    for _ in range(2):
        hass.bus.async_fire("go_single")
        await spin()

    assert not of_entity(events, "automation_triggered", "automation.blocked")
    assert len(of_entity(events, "automation_triggered", "automation.single")) == 1

    def executions(key: str) -> list[str | None]:
        runs = hass.data["trace"][key].runs.values()
        return [run.as_short_dict()["script_execution"] for run in runs]

    assert set(hass.data["trace"]) == {"automation.blocked", "automation.single"}
    assert executions("automation.blocked") == ["failed_conditions"] * 5
    assert executions("automation.single") == [None, "failed_single"]

    freezer.tick(61)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_recorder_keeps_context_but_public_history_does_not(
    recorder_mock: Any, hass: HomeAssistant, hass_admin_user: User
) -> None:
    events = await setup_home(
        hass,
        [
            {
                "id": "parent",
                "alias": "parent",
                "triggers": on_event("go"),
                "actions": [turn_on("input_boolean.a")],
            }
        ],
    )
    start = dt_util.utcnow()
    hass.bus.async_fire("go")
    await hass.async_block_till_done()
    await hass.services.async_call(
        "input_boolean",
        "turn_on",
        {"entity_id": "input_boolean.c"},
        blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    hass.bus.async_fire("house_timeline_skipped", {"reason": "failed_conditions"})
    await hass.async_block_till_done()
    recorder = get_instance(hass)
    await recorder.async_block_till_done()

    def read() -> tuple[dict[str, Any], list[str]]:
        with session_scope(hass=hass, read_only=True) as session:
            states = session.execute(
                select(
                    StatesMeta.entity_id,
                    States.context_id_bin,
                    States.context_parent_id_bin,
                    States.context_user_id_bin,
                )
                .join(StatesMeta, States.metadata_id == StatesMeta.metadata_id)
                .where(States.last_updated_ts >= start.timestamp())
            ).all()
            skipped = session.execute(
                select(EventData.shared_data)
                .join(Events, Events.data_id == EventData.data_id)
                .join(EventTypes, Events.event_type_id == EventTypes.event_type_id)
                .where(EventTypes.event_type == "house_timeline_skipped")
            ).all()
        return {row.entity_id: row for row in states}, [row[0] for row in skipped]

    states, skipped = await recorder.async_add_executor_job(read)
    [parent] = of_entity(events, "automation_triggered", "automation.parent")
    changed = states["input_boolean.a"]
    assert bytes_to_ulid(changed.context_id_bin) == parent.context.id
    assert bytes_to_ulid(changed.context_parent_id_bin) == parent.context.parent_id
    manual = states["input_boolean.c"]
    assert manual.context_user_id_bin.hex() == hass_admin_user.id
    assert skipped == ['{"reason":"failed_conditions"}']

    public = await recorder.async_add_executor_job(
        history.state_changes_during_period, hass, start, None, "input_boolean.a"
    )
    assert public["input_boolean.a"][-1].context.id != parent.context.id


async def test_websocket_access_without_admin(
    recorder_mock: Any,
    hass: HomeAssistant,
    hass_ws_client: Any,
    hass_read_only_access_token: str,
) -> None:
    await setup_home(
        hass,
        [
            {
                "id": "parent",
                "alias": "parent",
                "triggers": on_event("go"),
                "actions": [turn_on("input_boolean.a")],
            }
        ],
    )
    assert await async_setup_component(hass, "logbook", {})
    start = dt_util.utcnow() - timedelta(minutes=1)
    hass.bus.async_fire("go")
    await hass.async_block_till_done()
    await get_instance(hass).async_block_till_done()

    client = await hass_ws_client(hass, hass_read_only_access_token)

    async def call(**message: Any) -> dict[str, Any]:
        await client.send_json_auto_id(message)
        return await client.receive_json()

    logbook = await call(type="logbook/get_events", start_time=start.isoformat())
    assert logbook["success"]
    [change] = [row for row in logbook["result"] if "state" in row]
    assert change["context_entity_id"] == "automation.parent"
    assert "context_id" not in change

    for message in (
        {"type": "trace/list", "domain": "automation"},
        {"type": "automation/config", "entity_id": "automation.parent"},
    ):
        denied = await call(**message)
        assert denied["error"]["code"] == "unauthorized"


# HA nie ma publicznego sposobu na zatrzymanie encji schedule z YAML.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_get_schedule_returns_weekly_pattern(hass: HomeAssistant) -> None:
    block = {"from": "17:00:00", "to": "24:00:00"}
    config = {"schedule": {"s": {"name": "s", "monday": [block]}}}
    assert await async_setup_component(hass, "schedule", config)

    response = await hass.services.async_call(
        "schedule",
        "get_schedule",
        {"entity_id": "schedule.s"},
        blocking=True,
        return_response=True,
    )
    week = response["schedule.s"]
    assert len(week) == 7
    assert week["monday"] == [{"from": time(17), "to": time.max}]
    assert week["tuesday"] == []


async def test_raw_config_needs_normalising(hass: HomeAssistant) -> None:
    """raw_config ma kształt z pliku; sources.py normalizuje go walidatorem HA."""
    legacy = [
        {"platform": "time", "at": "07:00"},
        {"trigger": "sun", "event": "sunset", "offset": "-00:30:00"},
    ]
    automation = {
        "id": "x",
        "alias": "x",
        "trigger": legacy,
        "condition": "{{ true }}",
        "action": {"service": "light.turn_on", "entity_id": "light.a"},
    }
    await setup_home(hass, [automation])

    raw = hass.data["automation"].get_entity("automation.x").raw_config
    assert raw["trigger"] == legacy

    # Ten sam walidator, którego używa edytor automatyzacji w HA.
    config = await validate_automation(hass, "x", raw)
    time_trigger, sun_trigger = config["triggers"]
    assert time_trigger == {"platform": "time", "at": [time(7)]}
    assert sun_trigger["options"] == {
        "event": "sunset",
        "offset": timedelta(minutes=-30),
    }
    assert [item["condition"] for item in config["conditions"]] == ["template"]
    assert config["actions"] == [{"action": "light.turn_on", "entity_id": ["light.a"]}]

    script = await validate_script(hass, "s", {"sequence": {"delay": 5}})
    assert script["sequence"] == [{"delay": timedelta(seconds=5)}]

    with pytest.raises(vol.Invalid):
        await validate_automation(hass, "x", {**automation, "action": {"bad": 1}})

    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.x"}, blocking=True
    )


async def test_changed_automation_gets_a_new_raw_config(hass: HomeAssistant) -> None:
    """Pamięć walidacji w sources.py rozpoznaje zmianę po tożsamości raw_config."""

    def config(at: str) -> dict[str, Any]:
        item = {"id": "x", "alias": "x", "trigger": {"platform": "time", "at": at}}
        return {"automation": [{**item, "action": []}]}

    await setup_home(hass, config("07:00")["automation"])
    before = hass.data["automation"].get_entity("automation.x").raw_config
    with patch(
        "homeassistant.config.load_yaml_config_file", return_value=config("08:00")
    ):
        await hass.services.async_call("automation", "reload", blocking=True)
    after = hass.data["automation"].get_entity("automation.x").raw_config
    assert after is not before
    assert after["trigger"]["at"] == "08:00"

    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.x"}, blocking=True
    )


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (
            datetime(2027, 3, 27, 12, tzinfo=WARSAW),
            ["2027-03-29T02:30:00+02:00", "2027-03-30T02:30:00+02:00"],
        ),
        (
            datetime(2027, 10, 30, 12, tzinfo=WARSAW),
            [
                "2027-10-31T02:30:00+02:00",
                "2027-10-31T02:30:00+01:00",
                "2027-11-01T02:30:00+01:00",
            ],
        ),
    ],
)
async def test_time_trigger_on_clock_change(
    hass: HomeAssistant, start: datetime, expected: list[str]
) -> None:
    await hass.config.async_set_time_zone("Europe/Warsaw")
    found = []
    moment = start
    for _ in expected:
        moment = dt_util.find_next_time_expression_time(moment, [0], [30], [2])
        found.append(moment.isoformat())
        # Krok w UTC: w czasie lokalnym jesienna godzina powtarzałaby się bez końca.
        moment = dt_util.as_local(dt_util.as_utc(moment) + timedelta(seconds=1))
    assert found == expected
