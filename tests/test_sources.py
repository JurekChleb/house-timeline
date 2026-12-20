"""Tłumaczenie konfiguracji HA na opis dla silnika prognozy."""

from copy import deepcopy
from datetime import datetime, time, timedelta
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from helpers import setup_home
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.house_timeline import sources
from custom_components.house_timeline.const import DEFAULT_DOMAINS
from custom_components.house_timeline.forecast import (
    Clock,
    Group,
    Once,
    Plan,
    Sun,
    SunState,
    SunWindow,
    Target,
    TimeWindow,
    Unknown,
)

WARSAW = ZoneInfo("Europe/Warsaw")
NONE = timedelta(0)
IS_ON = {"condition": "state", "entity_id": "input_boolean.a", "state": "on"}


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Wyzwalacze czasu i słońca zostają w kolejce po zatrzymaniu testowego HA."""
    return True


def on(entity_id: str, service: str = "turn_on") -> dict[str, Any]:
    domain = entity_id.split(".")[0]
    return {"action": f"{domain}.{service}", "target": {"entity_id": entity_id}}


async def read(
    hass: HomeAssistant,
    *,
    triggers: list[dict[str, Any]] | None = None,
    conditions: list[Any] | None = None,
    actions: list[dict[str, Any]] | None = None,
    scripts: dict[str, Any] | None = None,
) -> Plan:
    await hass.config.async_set_time_zone("Europe/Warsaw")
    assert await async_setup_component(hass, "script", {"script": scripts or {}})
    await setup_home(
        hass,
        [
            {
                "id": "x",
                "alias": "X",
                "triggers": triggers or [],
                "conditions": conditions or [],
                "actions": actions or [],
            }
        ],
    )
    [plan] = await sources.async_read(hass, DEFAULT_DOMAINS)
    return plan


async def test_time_and_pattern_triggers(hass: HomeAssistant) -> None:
    hass.states.async_set(
        "input_datetime.wake",
        "06:30:00",
        {"has_date": False, "has_time": True, "hour": 6, "minute": 30, "second": 0},
    )
    hass.states.async_set(
        "input_datetime.party",
        "2027-05-05 17:30:00",
        {
            "has_date": True,
            "has_time": True,
            "year": 2027,
            "month": 5,
            "day": 5,
            "hour": 17,
            "minute": 30,
            "second": 0,
        },
    )
    hass.states.async_set(
        "sensor.alarm", "2027-05-06T05:00:00+00:00", {"device_class": "timestamp"}
    )
    hass.states.async_set("sensor.broken", "unknown", {"device_class": "timestamp"})
    plan = await read(
        hass,
        triggers=[
            {
                "trigger": "time",
                "at": [
                    "07:00",
                    "input_datetime.wake",
                    {"entity_id": "input_datetime.wake", "offset": "-07:00:00"},
                    "input_datetime.party",
                    {"entity_id": "sensor.alarm", "offset": "-00:10:00"},
                    "sensor.broken",
                    "input_datetime.missing",
                    "{{ '08:00' }}",
                ],
                "weekday": ["mon", "tue"],
            },
            {"trigger": "time_pattern", "minutes": "/20"},
            {"trigger": "time_pattern", "hours": 3},
            {"trigger": "time", "at": "09:00", "enabled": False},
            {"trigger": "state", "entity_id": "input_boolean.a"},
            {"trigger": "homeassistant", "event": "start"},
        ],
    )
    days = frozenset({"mon", "tue"})
    wake = "time set in input_datetime.wake"
    assert plan == Plan(
        "automation.x",
        "X",
        True,
        (
            Clock((0,), (0,), (7,), "time", days),
            Clock((0,), (30,), (6,), wake, days, "input_datetime.wake"),
            # Przesunięcie przechodzi przez północ: 06:30 - 7 h = 23:30.
            Clock((0,), (30,), (23,), wake, days, "input_datetime.wake"),
            Once(
                datetime(2027, 5, 5, 17, 30, tzinfo=WARSAW),
                "time set in input_datetime.party",
                days,
                "input_datetime.party",
            ),
            Once(
                datetime(2027, 5, 6, 4, 50, tzinfo=ZoneInfo("UTC")),
                "time set in sensor.alarm",
                days,
                "sensor.alarm",
            ),
            Clock((0,), (0, 20, 40), tuple(range(24)), "time pattern"),
            Clock((0,), (0,), (3,), "time pattern"),
        ),
        Group("and", ()),
        (),
        # Wyzwalacz stanu i godzina z szablonu: może zadziałać w każdej chwili.
        anytime=True,
    )


async def test_clock_only_automation_cannot_fire_at_any_time(
    hass: HomeAssistant,
) -> None:
    plan = await read(
        hass,
        triggers=[
            {"trigger": "time", "at": "07:00"},
            {"trigger": "sun", "event": "sunset"},
            {"trigger": "state", "entity_id": "input_boolean.a", "enabled": False},
        ],
    )
    assert len(plan.triggers) == 2
    assert not plan.anytime


async def test_sun_triggers(hass: HomeAssistant) -> None:
    plan = await read(
        hass,
        triggers=[
            {"platform": "sun", "event": "sunset", "offset": "-00:30:00"},
            {"trigger": "sun.sunrise", "options": {"offset": "00:10:00"}},
            {
                "trigger": "sun.solar_noon",
                "options": {"offset": "00:10:00", "offset_type": "after"},
            },
            {"trigger": "sun.dusk", "options": {"type": "nautical"}},
            {"trigger": "sun.dawn"},
            {"trigger": "sun.golden_hour_started"},
            {"trigger": "sun.blue_hour_ended", "options": {"period": "evening"}},
            {
                "trigger": "sun.elevation_crossed_threshold",
                "options": {"threshold": {"type": "above", "value": {"number": 5}}},
            },
        ],
    )
    ten = timedelta(minutes=10)
    assert plan.triggers == (
        Sun((("sunset", None),), timedelta(minutes=-30), "sun event sunset"),
        Sun((("sunrise", None),), -ten, "sun event sunrise"),
        Sun((("noon", None),), ten, "sun event noon"),
        Sun((("dusk", 12.0),), NONE, "sun event dusk"),
        Sun((("dawn", 6.0),), NONE, "sun event dawn"),
        Sun((("dawn", 4.0), ("dusk", -6.0)), NONE, "sun event golden_hour_started"),
        Sun((("dusk", 6.0),), NONE, "sun event blue_hour_ended"),
    )


async def test_conditions(hass: HomeAssistant) -> None:
    hass.states.async_set(
        "input_datetime.wake",
        "06:30:00",
        {"has_date": False, "has_time": True, "hour": 6, "minute": 30, "second": 0},
    )
    plan = await read(
        hass,
        conditions=[
            {
                "condition": "time",
                "after": "input_datetime.wake",
                "before": "22:00",
                "weekday": "mon",
            },
            {"condition": "time", "after": "input_datetime.missing"},
            {"condition": "sun", "after": "sunset", "after_offset": "-01:00:00"},
            {"condition": "sun.is_up"},
            {
                "condition": "or",
                "conditions": [
                    IS_ON,
                    "{{ is_state('input_boolean.b', 'on') }}",
                    {"condition": "sun.is_night", "enabled": False},
                ],
            },
            {"condition": "not", "conditions": [{"condition": "sun.is_set"}]},
            {"condition": "sun.is_golden_hour"},
            {"condition": "trigger", "id": "x"},
            {"condition": "sun.is_up", "enabled": "{{ true }}"},
        ],
    )
    assert plan.condition == Group(
        "and",
        (
            TimeWindow(time(6, 30), time(22), frozenset({"mon"})),
            Unknown("time", ("input_datetime.missing",)),
            SunWindow(None, "sunset", NONE, timedelta(hours=-1)),
            SunState("up"),
            Group(
                "or",
                (Unknown("state", ("input_boolean.a",)), Unknown("template")),
            ),
            Group("not", (SunState("set"),)),
            Unknown("sun.is_golden_hour"),
            Unknown("trigger"),
            Unknown("sun.is_up"),
        ),
    )


async def test_action_targets(hass: HomeAssistant) -> None:
    kitchen = ar.async_get(hass).async_create("Kitchen")
    registry = er.async_get(hass)
    for domain, name in (("light", "ceiling"), ("sensor", "temperature")):
        entry = registry.async_get_or_create(domain, "test", name)
        registry.async_update_entity(entry.entity_id, area_id=kitchen.id)

    five = timedelta(minutes=5)
    plan = await read(
        hass,
        actions=[
            {"action": "light.turn_on", "target": {"area_id": kitchen.id}},
            {"action": "switch.turn_off", "entity_id": "switch.b"},
            {"action": "cover.open_cover", "data": {"entity_id": ["cover.door"]}},
            {"action": "notify.send_message", "target": {"entity_id": "notify.phone"}},
            {"action": "{{ 'light.turn_on' }}", "target": {"entity_id": "light.t"}},
            {"action": "light.turn_on", "target": {"entity_id": "{{ 'light.t' }}"}},
            on("light.gone", "toggle") | {"enabled": False},
            {"delay": "00:05:00"},
            {"scene": "scene.evening"},
            {"variables": {"code": "4321"}},
            {"event": "door_code", "event_data": {"code": "4321"}},
            {
                "if": [{"condition": "sun.is_up"}],
                "then": [on("light.day"), {"delay": 60}],
                "else": [on("light.night")],
            },
            # Po gałęzi z opóźnieniem czas jest nieznany, ale krok jest pewny.
            on("light.after_if", "turn_off"),
            {"wait_template": "{{ true }}"},
            {
                "choose": [
                    {
                        "conditions": "{{ true }}",
                        "sequence": [{"stop": "enough"}, on("light.unreachable")],
                    }
                ],
                "default": [on("light.default")],
            },
            # Gałąź mogła przerwać całość: dalsze kroki nie są pewne.
            on("light.after_stop"),
        ],
    )
    assert plan.targets == (
        Target("light.test_ceiling", "on", NONE, True),
        Target("switch.b", "off", NONE, True),
        Target("cover.door", None, NONE, True),
        Target("scene.evening", None, five, True),
        Target("light.day", "on", five, False),
        Target("light.night", "on", five, False),
        Target("light.after_if", "off", None, True),
        Target("light.default", "on", None, False),
        Target("light.after_stop", "on", None, False),
    )


async def test_condition_step_and_parallel(hass: HomeAssistant) -> None:
    plan = await read(
        hass,
        actions=[
            {"parallel": [on("light.a"), [{"delay": 5}, on("light.b")]]},
            {"repeat": {"count": 2, "sequence": [on("light.c", "toggle")]}},
            IS_ON,
            on("light.d"),
        ],
    )
    assert plan.targets == (
        Target("light.a", "on", NONE, True),
        Target("light.b", "on", timedelta(seconds=5), True),
        Target("light.c", None, None, False),
        Target("light.d", "on", None, False),
    )


async def test_scripts_are_followed(hass: HomeAssistant) -> None:
    def loop(name: str) -> dict[str, Any]:
        return {"sequence": [on(f"light.{name}"), {"action": f"script.{name}"}]}

    plan = await read(
        hass,
        actions=[
            {"action": "script.slow"},
            on("light.after_slow"),
            {"action": "script.turn_on", "target": {"entity_id": "script.fast"}},
            on("light.after_fast"),
            {"action": "script.guarded"},
            on("light.after_guarded"),
            {"action": "script.loop"},
        ],
        scripts={
            "slow": {"sequence": [{"delay": 30}, on("light.slow")]},
            "fast": {"sequence": [{"delay": 10}, on("light.fast")]},
            "guarded": {
                "sequence": [
                    IS_ON,
                    on("light.guarded"),
                ]
            },
            "loop": loop("loop"),
        },
    )
    half = timedelta(seconds=30)
    assert plan.targets == (
        # Wywołanie wprost czeka na koniec skryptu...
        Target("light.slow", "on", half, True),
        Target("light.after_slow", "on", half, True),
        # ...a script.turn_on nie czeka.
        Target("light.fast", "on", timedelta(seconds=40), True),
        Target("light.after_fast", "on", half, True),
        # Warunek przerywa skrypt, ale nie wywołującego.
        Target("light.guarded", "on", half, False),
        Target("light.after_guarded", "on", None, True),
        # Skrypt wołający sam siebie kończy się na limicie głębokości.
        Target("light.loop", "on", None, True),
    )


async def test_targets_outside_tracked_domains_are_dropped(hass: HomeAssistant) -> None:
    await read(hass, actions=[on("light.a"), on("switch.b")])
    [plan] = await sources.async_read(hass, {"switch"})
    assert plan.targets == (Target("switch.b", "on", NONE, True),)


async def test_disabled_and_broken_automations(hass: HomeAssistant) -> None:
    await setup_home(
        hass,
        [
            {"id": "off", "alias": "Off", "triggers": [], "actions": []},
            {"id": "broken", "alias": "Broken", "triggers": [], "actions": [{"x": 1}]},
        ],
    )
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.off"}, blocking=True
    )
    [plan] = await sources.async_read(hass, DEFAULT_DOMAINS)
    assert (plan.entity_id, plan.enabled) == ("automation.off", False)


async def test_validation_runs_once_per_configuration(hass: HomeAssistant) -> None:
    def config(at: str) -> dict[str, Any]:
        # Stara składnia: walidator HA zmienia w niej nazwy kluczy.
        return {
            "automation": [
                {
                    "id": "x",
                    "alias": "X",
                    "trigger": {"platform": "time", "at": at},
                    "action": {"service": "light.turn_on", "entity_id": "light.a"},
                }
            ]
        }

    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "automation", config("07:00"))
    raw = hass.data["automation"].get_entity("automation.x").raw_config
    before = deepcopy(raw)
    with patch.object(
        sources, "validate_automation", wraps=sources.validate_automation
    ) as validate:
        for _ in range(3):
            [plan] = await sources.async_read(hass, DEFAULT_DOMAINS)
        assert validate.call_count == 1
        assert plan.triggers[0].hours == (7,)
        assert plan.targets == (Target("light.a", "on", NONE, True),)
        # Konfiguracja trzymana przez HA zostaje nietknięta.
        assert "trigger" in raw
        assert raw == before

        with patch(
            "homeassistant.config.load_yaml_config_file", return_value=config("08:00")
        ):
            await hass.services.async_call("automation", "reload", blocking=True)
        [plan] = await sources.async_read(hass, DEFAULT_DOMAINS)
        assert validate.call_count == 2
        assert plan.triggers[0].hours == (8,)


@pytest.mark.parametrize("domain", ["automation", "script"])
async def test_missing_component_is_not_an_error(
    hass: HomeAssistant, domain: str
) -> None:
    assert await async_setup_component(hass, domain, {})
    assert await sources.async_read(hass, DEFAULT_DOMAINS) == []
