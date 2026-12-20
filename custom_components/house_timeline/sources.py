"""Jedyne miejsce, które czyta konfiguracje i traces automatyzacji z wnętrza HA.

Konfiguracje tłumaczy na opis niezależny od HA (forecast.Plan), a z traces
wybiera pominięte uruchomienia. Po zmianie w HA core ma się zepsuć najwyżej
ten plik.
"""

from collections import defaultdict
from collections.abc import Awaitable, Callable, Collection
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

import astral
import voluptuous as vol
from homeassistant.components import automation, script
from homeassistant.components.automation.config import (
    async_validate_config_item as validate_automation,
)
from homeassistant.components.script.config import (
    async_validate_config_item as validate_script,
)
from homeassistant.components.sun.const import (
    ELEVATION_BLUE_HOUR_HIGH,
    ELEVATION_BLUE_HOUR_LOW,
    ELEVATION_GOLDEN_HOUR_HIGH,
    ELEVATION_GOLDEN_HOUR_LOW,
)
from homeassistant.components.trace.const import DATA_TRACE
from homeassistant.const import (
    ATTR_AREA_ID,
    ATTR_DEVICE_ID,
    ATTR_ENTITY_ID,
    ATTR_FLOOR_ID,
    ATTR_LABEL_ID,
    CONF_ACTION,
    CONF_ACTIONS,
    CONF_CONDITION,
    CONF_CONDITIONS,
    CONF_ENABLED,
    CONF_ENTITY_ID,
    CONF_OFFSET,
    CONF_OPTIONS,
    CONF_PLATFORM,
    CONF_SEQUENCE,
    CONF_SERVICE_DATA,
    CONF_TARGET,
    CONF_TRIGGERS,
    CONF_TYPE,
    ENTITY_MATCH_ALL,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, callback, split_entity_id
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.target import (
    TargetSelection,
    async_extract_referenced_entity_ids,
)
from homeassistant.helpers.template import Template
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .forecast import (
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
)

# Skrypt wywołany ze skryptu rozwijamy najwyżej do tej głębokości.
MAX_DEPTH = 5

# Walidacja konfiguracji to jedyny kosztowny krok. Wynik trzymamy razem z
# obiektem raw_config: HA tworzy nowy przy każdej zmianie automatyzacji lub
# skryptu, więc pamięć unieważnia się sama i dokładnie wtedy, kiedy trzeba.
_VALIDATED: HassKey[dict[str, tuple[ConfigType, ConfigType | None]]] = HassKey(
    "house_timeline_validated"
)

_SUN_EVENTS = {
    "sun.sunrise": "sunrise",
    "sun.sunset": "sunset",
    "sun.solar_noon": "noon",
    "sun.solar_midnight": "midnight",
    "sun.dawn": "dawn",
    "sun.dusk": "dusk",
}
# Wysokość słońca przy przejściu porannym i wieczornym.
_SUN_HOURS = {
    "sun.golden_hour_started": (ELEVATION_GOLDEN_HOUR_LOW, ELEVATION_GOLDEN_HOUR_HIGH),
    "sun.golden_hour_ended": (ELEVATION_GOLDEN_HOUR_HIGH, ELEVATION_GOLDEN_HOUR_LOW),
    "sun.blue_hour_started": (ELEVATION_BLUE_HOUR_LOW, ELEVATION_BLUE_HOUR_HIGH),
    "sun.blue_hour_ended": (ELEVATION_BLUE_HOUR_HIGH, ELEVATION_BLUE_HOUR_LOW),
}
_SUN_STATES = {"sun.is_up": "up", "sun.is_set": "set", "sun.is_night": "night"}
_TIMESTAMP_CLASSES = ("timestamp", "uptime")
_NO_STATE = (STATE_UNAVAILABLE, STATE_UNKNOWN)

_TARGET_KEYS = (
    ATTR_ENTITY_ID,
    ATTR_DEVICE_ID,
    ATTR_AREA_ID,
    ATTR_FLOOR_ID,
    ATTR_LABEL_ID,
)
_SERVICE_STATES = {"turn_on": STATE_ON, "turn_off": STATE_OFF}
# Wynik przebiegu zapisany w trace → powód pominięcia na osi.
_SKIPS = {
    "failed_conditions": "conditions",
    "failed_single": "running",
    "failed_max_runs": "running",
}
# Domeny, w których turn_on i turn_off dają stan "on" i "off".
_SWITCHED = frozenset(
    {
        "automation",
        "fan",
        "group",
        "humidifier",
        "input_boolean",
        "light",
        "remote",
        "siren",
        "switch",
    }
)


async def async_read(hass: HomeAssistant, domains: Collection[str]) -> list[Plan]:
    """Zwróć automatyzacje gotowe do prognozy.

    `domains` ogranicza cele akcji do obserwowanych domen. Wartości encji
    (input_datetime, czujniki czasu) i stan włączenia są brane z tej chwili.
    """
    known = hass.data.get(_VALIDATED, {})
    fresh = hass.data[_VALIDATED] = {}

    async def validated(
        entity: Any, validate: Callable[..., Awaitable[ConfigType | None]]
    ) -> ConfigType | None:
        raw = entity.raw_config
        if raw is None:
            return None
        hit = known.get(entity.entity_id)
        if hit is None or hit[0] is not raw:
            try:
                # Kopia: walidator zmienia nazwy kluczy w przekazanym słowniku,
                # a raw_config należy do HA.
                config = await validate(hass, entity.unique_id or "", deepcopy(raw))
            except (vol.Invalid, HomeAssistantError):
                # Błędna konfiguracja: HA też takiej nie uruchomi.
                config = None
            hit = (raw, config)
        fresh[entity.entity_id] = hit
        return hit[1]

    sequences: dict[str, list[ConfigType]] = {}
    for entity in _entities(hass, script.DOMAIN):
        if config := await validated(entity, validate_script):
            sequences[entity.entity_id] = config[CONF_SEQUENCE]

    plans = []
    for entity in _entities(hass, automation.DOMAIN):
        if (config := await validated(entity, validate_automation)) is None:
            continue
        state = hass.states.get(entity.entity_id)
        triggers, anytime = _triggers(hass, config[CONF_TRIGGERS])
        plans.append(
            Plan(
                entity_id=entity.entity_id,
                name=state.name if state else entity.entity_id,
                enabled=state is not None and state.state == STATE_ON,
                triggers=triggers,
                condition=_group(hass, "and", config.get(CONF_CONDITIONS, [])),
                targets=_targets(hass, config[CONF_ACTIONS], sequences, domains),
                anytime=anytime,
            )
        )
    return plans


@callback
def read_skipped(
    hass: HomeAssistant, since: datetime, until: datetime
) -> list[dict[str, Any]]:
    """Zwróć uruchomienia pominięte w [since, until), po jednym wpisie na powód.

    Przy niespełnionym warunku i przy „already running” HA nie wysyła żadnego
    zdarzenia: ślad zostaje tylko w traces, w pamięci. Wynik to dane zdarzenia
    house_timeline_skipped, więc składa się wyłącznie z typów JSON i nie
    zawiera treści warunków ani zmiennych.
    """
    traces = hass.data.get(DATA_TRACE, {})
    validated = hass.data.get(_VALIDATED, {})
    found: list[dict[str, Any]] = []
    for domain in (automation.DOMAIN, script.DOMAIN):
        for entity in _entities(hass, domain):
            if (buckets := traces.get(f"{domain}.{entity.unique_id}")) is None:
                continue
            fresh = []
            for trace in buckets.runs.values():
                short = trace.as_short_dict()
                at = short["timestamp"]["start"]
                # Ślady wczytane z dysku po restarcie mają czas zapisany tekstem
                # i pochodzą sprzed startu integracji.
                if isinstance(at, datetime) and since <= at < until:
                    fresh.append((at, short, trace))
            fresh.sort(key=lambda item: item[0])
            # Kubełek pełen nowych śladów: starsze mogły już z niego wypaść.
            limit = buckets.runs.size_limit
            lossy = limit is not None and len(fresh) >= limit
            groups: dict[str, list[tuple[datetime, dict[str, Any], Any]]] = (
                defaultdict(list)
            )
            for item in fresh:
                if reason := _SKIPS.get(item[1]["script_execution"]):
                    groups[reason].append(item)
            if not groups:
                continue
            state = hass.states.get(entity.entity_id)
            config = validated.get(entity.entity_id, (None, None))[1] or {}
            conditions: list[ConfigType] = config.get(CONF_CONDITIONS, [])
            for reason, items in groups.items():
                details = [_trace_details(trace) for _, _, trace in items]
                failed = dict.fromkeys(
                    index
                    for _, indexes in details
                    for index in indexes
                    if index < len(conditions)
                )
                found.append(
                    {
                        ATTR_ENTITY_ID: entity.entity_id,
                        "name": state.name if state else entity.entity_id,
                        "reason": reason,
                        "count": len(items),
                        "at_least": lossy,
                        "first": items[0][0].isoformat(),
                        "last": items[-1][0].isoformat(),
                        "trigger": items[0][1].get("trigger"),
                        "trigger_entity_id": details[0][0],
                        "conditions": [
                            {"kind": item.kind, "entities": list(item.entities)}
                            for item in (_describe(conditions[i]) for i in failed)
                        ],
                    }
                )
    return found


def _trace_details(trace: Any) -> tuple[str | None, list[int]]:
    """Zwróć encję wyzwalacza i numery niespełnionych warunków automatyzacji."""
    entity_id = None
    failed = []
    for path, steps in trace.as_extended_dict()["trace"].items():
        kind, _, index = path.partition("/")
        if kind == "trigger":
            trigger = steps[0].get("changed_variables", {}).get("trigger") or {}
            if isinstance(found := trigger.get(ATTR_ENTITY_ID), str):
                entity_id = found
        # Głębsze ścieżki to warunki wewnątrz grup and, or, not.
        elif (
            kind == "condition"
            and index.isdecimal()
            and any(step.get("result", {}).get("result") is False for step in steps)
        ):
            failed.append(int(index))
    return entity_id, failed


def _entities(hass: HomeAssistant, domain: str) -> list[Any]:
    component = hass.data.get(domain)
    return list(component.entities) if component else []


def _weekdays(value: str | list[str] | None) -> frozenset[str] | None:
    if value is None:
        return None
    return frozenset([value] if isinstance(value, str) else value)


def _triggers(
    hass: HomeAssistant, configs: list[ConfigType]
) -> tuple[tuple[Trigger, ...], bool]:
    """Przetłumacz wyzwalacze przewidywalne w czasie.

    Druga wartość mówi, czy któryś włączony wyzwalacz jest nieprzewidywalny
    (zmiana stanu, zdarzenie, szablon): automatyzacja może wtedy zadziałać
    w każdej chwili.
    """
    found: list[Trigger] = []
    anytime = False
    for config in configs:
        if config.get(CONF_ENABLED, True) is not True:
            continue
        translated, complete = _trigger(hass, config)
        anytime = anytime or not complete
        found += translated
    return tuple(found), anytime


def _trigger(hass: HomeAssistant, config: ConfigType) -> tuple[list[Trigger], bool]:
    """Przetłumacz jeden wyzwalacz; fałsz, gdy nie w całości da się go przewidzieć."""
    found: list[Trigger] = []
    platform: str = config[CONF_PLATFORM]
    options: ConfigType = config.get(CONF_OPTIONS) or {}
    if platform == "time":
        weekdays = _weekdays(config.get("weekday"))
        parts = [_time_at(hass, at, weekdays) for at in config["at"]]
        # Godzina z szablonu albo z encji, która jej teraz nie podaje.
        return [trigger for part in parts for trigger in part], all(parts)
    if platform == "time_pattern":
        hours, minutes, seconds = (
            config.get(key) for key in ("hours", "minutes", "seconds")
        )
        # Jak w HA: podana większa jednostka zeruje mniejsze.
        if minutes is None and hours is not None:
            minutes = 0
        if seconds is None and minutes is not None:
            seconds = 0
        found.append(
            Clock(
                tuple(dt_util.parse_time_expression(seconds, 0, 59)),
                tuple(dt_util.parse_time_expression(minutes, 0, 59)),
                tuple(dt_util.parse_time_expression(hours, 0, 23)),
                "time pattern",
            )
        )
    elif platform == "sun":
        crossings = ((options["event"], None),)
        description = f"sun event {options['event']}"
        found.append(Sun(crossings, options[CONF_OFFSET], description))
    elif platform in _SUN_EVENTS or platform in _SUN_HOURS:
        offset: timedelta = options[CONF_OFFSET]
        if options["offset_type"] == "before":
            offset = -offset
        name = platform.removeprefix("sun.")
        if platform in _SUN_HOURS:
            rising, setting = _SUN_HOURS[platform]
            period = options["period"]
            crossings = tuple(
                (event, -elevation)
                for event, elevation, skipped in (
                    ("dawn", rising, "evening"),
                    ("dusk", setting, "morning"),
                )
                if period != skipped
            )
        else:
            name = _SUN_EVENTS[platform]
            twilight = options.get(CONF_TYPE)
            depression = (
                float(astral.Depression[twilight.upper()].value)
                if twilight
                else None
            )
            crossings = ((name, depression),)
        found.append(Sun(crossings, offset, f"sun event {name}"))
    return found, bool(found)


def _time_at(
    hass: HomeAssistant, at: Any, weekdays: frozenset[str] | None
) -> list[Trigger]:
    """Przetłumacz jedną pozycję `at` wyzwalacza czasu."""
    if isinstance(at, time):
        return [Clock((at.second,), (at.minute,), (at.hour,), "time", weekdays)]
    if isinstance(at, Template):
        return []
    if isinstance(at, str):
        entity_id, offset = at, timedelta(0)
    else:
        entity_id, offset = at[CONF_ENTITY_ID], at.get(CONF_OFFSET, timedelta(0))
    if (state := hass.states.get(entity_id)) is None:
        return []
    description = f"time set in {entity_id}"
    attrs = state.attributes
    if state.domain == "input_datetime":
        clock = (
            time(attrs["hour"], attrs["minute"], attrs["second"])
            if attrs["has_time"]
            else time(0)
        )
        if attrs["has_date"]:
            at = datetime(
                attrs["year"],
                attrs["month"],
                attrs["day"],
                clock.hour,
                clock.minute,
                clock.second,
                tzinfo=dt_util.get_default_time_zone(),
            )
            return [Once(at + offset, description, weekdays, entity_id)]
        if not attrs["has_time"]:
            return []
        # Jak w HA: przesunięcie zmienia samą godzinę, także przez północ.
        moved = datetime.combine(date(2000, 1, 1), clock) + offset
        return [
            Clock(
                (moved.second,),
                (moved.minute,),
                (moved.hour,),
                description,
                weekdays,
                entity_id,
            )
        ]
    if (
        state.domain == "sensor"
        and attrs.get("device_class") in _TIMESTAMP_CLASSES
        and state.state not in _NO_STATE
        and (at := dt_util.parse_datetime(state.state)) is not None
    ):
        return [Once(at + offset, description, weekdays, entity_id)]
    return []


def _group(hass: HomeAssistant, op: str, configs: list[ConfigType]) -> Group:
    items = [_condition(hass, config) for config in configs]
    return Group(op, tuple(item for item in items if item is not None))


def _condition(hass: HomeAssistant, config: ConfigType) -> Condition | None:
    """Przetłumacz warunek; wyłączony daje None, bo HA go pomija."""
    key: str = config[CONF_CONDITION]
    enabled = config.get(CONF_ENABLED, True)
    if enabled is False:
        return None
    options: ConfigType = config.get(CONF_OPTIONS) or {}
    if enabled is not True:
        pass
    elif key in ("and", "or", "not"):
        return _group(hass, key, config[CONF_CONDITIONS])
    elif key == "time":
        try:
            return TimeWindow(
                _clock(hass, config.get("after")),
                _clock(hass, config.get("before")),
                _weekdays(config.get("weekday")),
            )
        except LookupError:
            # Encja nie podaje teraz godziny: wynik warunku jest nieznany.
            pass
    elif key == "sun":
        return SunWindow(
            options.get("before"),
            options.get("after"),
            options.get("before_offset") or timedelta(0),
            options.get("after_offset") or timedelta(0),
        )
    elif key in _SUN_STATES:
        return SunState(_SUN_STATES[key])
    return _describe(config)


def _describe(config: ConfigType) -> Unknown:
    """Opisz warunek rodzajem i encjami, bez jego treści."""
    options = config.get(CONF_OPTIONS)
    entities = [
        value
        for part in (config, config.get(CONF_TARGET), options)
        if isinstance(part, dict)
        for value in _static(part.get(ATTR_ENTITY_ID))
    ]
    entities += [
        value
        for value in (config.get("after"), config.get("before"))
        if isinstance(value, str)
    ]
    # Grupa and, or, not: encje jej warunków.
    for inner in config.get(CONF_CONDITIONS, []):
        entities += _describe(inner).entities
    return Unknown(config[CONF_CONDITION], tuple(dict.fromkeys(entities)))


def _clock(hass: HomeAssistant, value: time | str | None) -> time | None:
    """Zwróć godzinę z warunku czasu; LookupError, gdy encja jej nie podaje."""
    if not isinstance(value, str):
        return value
    state = hass.states.get(value)
    found = None
    if state is None or state.state in _NO_STATE:
        pass
    elif state.domain == "input_datetime":
        attrs = state.attributes
        found = time(
            attrs.get("hour", 23), attrs.get("minute", 59), attrs.get("second", 59)
        )
    elif state.domain == "time":
        found = dt_util.parse_time(state.state)
    elif state.attributes.get("device_class") in _TIMESTAMP_CLASSES and (
        at := dt_util.parse_datetime(state.state)
    ):
        found = dt_util.as_local(at).time()
    if found is None:
        raise LookupError(value)
    return found


def _static(value: Any) -> list[str]:
    """Zwróć identyfikatory podane wprost; szablonu nie da się przewidzieć."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [
        item for item in value if isinstance(item, str) and item != ENTITY_MATCH_ALL
    ]


@dataclass(slots=True)
class _Flow:
    """Stan przebiegu akcji w danym miejscu sekwencji."""

    delay: timedelta | None
    certain: bool
    # Sekwencja może się skończyć przed końcem (warunek, stop).
    may_stop: bool = False


def _targets(
    hass: HomeAssistant,
    actions: list[ConfigType],
    sequences: dict[str, list[ConfigType]],
    domains: Collection[str],
) -> tuple[Target, ...]:
    """Znajdź encje, na które działają akcje, z opóźnieniem i pewnością."""
    found: list[Target] = []

    def add(entity_id: str, service: str | None, flow: _Flow) -> None:
        domain = split_entity_id(entity_id)[0]
        if domain in domains:
            state = _SERVICE_STATES.get(service) if domain in _SWITCHED else None
            found.append(Target(entity_id, state, flow.delay, flow.certain))

    def side(
        steps: list[ConfigType], flow: _Flow, depth: int, certain: bool = False
    ) -> _Flow:
        branch = _Flow(flow.delay, flow.certain and certain)
        walk(steps, branch, depth)
        return branch

    def walk(steps: list[ConfigType], flow: _Flow, depth: int) -> None:
        for step in steps:
            enabled = step.get(CONF_ENABLED, True)
            if enabled is False:
                continue
            kind = cv.determine_script_action(step)
            branches: list[_Flow] = []
            if enabled is not True:
                # Włączenie zależy od szablonu: krok może się nie wykonać.
                branches = [side([{**step, CONF_ENABLED: True}], flow, depth)]
            elif kind == cv.SCRIPT_ACTION_DELAY:
                delay = step["delay"]
                known = flow.delay is not None and isinstance(delay, timedelta)
                flow.delay = flow.delay + delay if known else None
            elif kind in (
                cv.SCRIPT_ACTION_WAIT_TEMPLATE,
                cv.SCRIPT_ACTION_WAIT_FOR_TRIGGER,
            ):
                flow.delay = None
            elif kind == cv.SCRIPT_ACTION_CHECK_CONDITION:
                flow.certain, flow.may_stop = False, True
            elif kind == cv.SCRIPT_ACTION_STOP:
                flow.certain, flow.may_stop = False, True
                return
            elif kind == cv.SCRIPT_ACTION_SEQUENCE:
                walk(step[CONF_SEQUENCE], flow, depth)
            elif kind == cv.SCRIPT_ACTION_PARALLEL:
                branches = [
                    side(branch[CONF_SEQUENCE], flow, depth, certain=True)
                    for branch in step["parallel"]
                ]
            elif kind == cv.SCRIPT_ACTION_CHOOSE:
                options = [option[CONF_SEQUENCE] for option in step["choose"]]
                options.append(step.get("default", []))
                branches = [side(option, flow, depth) for option in options]
            elif kind == cv.SCRIPT_ACTION_IF:
                branches = [
                    side(step["then"], flow, depth),
                    side(step.get("else", []), flow, depth),
                ]
            elif kind == cv.SCRIPT_ACTION_REPEAT:
                branches = [side(step["repeat"][CONF_SEQUENCE], flow, depth)]
            elif kind == cv.SCRIPT_ACTION_ACTIVATE_SCENE:
                add(step["scene"], None, flow)
            elif kind == cv.SCRIPT_ACTION_DEVICE_AUTOMATION:
                entity_id = er.async_resolve_entity_id(
                    er.async_get(hass), step.get(CONF_ENTITY_ID, "")
                )
                if entity_id:
                    add(entity_id, step.get(CONF_TYPE), flow)
            elif kind == cv.SCRIPT_ACTION_CALL_SERVICE:
                call(step, flow, depth)
            if any(branch.may_stop for branch in branches):
                flow.certain, flow.may_stop = False, True
            if any(branch.delay != flow.delay for branch in branches):
                flow.delay = None

    def call(step: ConfigType, flow: _Flow, depth: int) -> None:
        name = step[CONF_ACTION]
        if not isinstance(name, str):
            return
        domain, _, service = name.partition(".")
        selection: dict[str, list[str]] = {}
        for part in (step.get(CONF_SERVICE_DATA), step.get(CONF_TARGET)):
            if isinstance(part, dict):
                selection |= {
                    key: _static(part[key]) for key in _TARGET_KEYS if key in part
                }
        if CONF_ENTITY_ID in step:
            selection[ATTR_ENTITY_ID] = _static(step[CONF_ENTITY_ID])
        selected = async_extract_referenced_entity_ids(hass, TargetSelection(selection))
        entity_ids = sorted(selected.referenced | selected.indirectly_referenced)
        if domain != "script":
            for entity_id in entity_ids:
                # Obszar lub etykieta wskazują encje wszystkich domen, a usługa
                # działa tylko na swoje.
                if domain in ("homeassistant", split_entity_id(entity_id)[0]):
                    add(entity_id, service, flow)
        elif depth >= MAX_DEPTH:
            return
        elif service == "turn_on":
            # Wywołujący nie czeka na koniec skryptu.
            for entity_id in entity_ids:
                side(sequences.get(entity_id, []), flow, depth + 1, certain=True)
        elif steps := sequences.get(name):
            # Wywołujący czeka; przerwanie skryptu nie przerywa wywołującego.
            done = side(steps, flow, depth + 1, certain=True)
            flow.delay = None if done.may_stop else done.delay

    walk(actions, _Flow(timedelta(0), True), 0)
    return tuple(dict.fromkeys(found))
