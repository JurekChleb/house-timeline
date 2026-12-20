"""API dla karty. Działa bez uprawnień administratora.

Odpowiedź składa się wyłącznie z pól zdarzenia osi: bez danych akcji, szablonów,
zmiennych, surowej konfiguracji i nazw użytkowników.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.recorder import get_instance
from homeassistant.core import HomeAssistant, callback, valid_entity_id
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.util import dt as dt_util
from sqlalchemy.exc import SQLAlchemyError

from . import snapshot
from .const import (
    CONF_CONFLICT_MINUTES,
    CONF_DOMAINS,
    DEFAULT_CONFLICT_MINUTES,
    DEFAULT_DOMAINS,
    DOMAIN,
    SKIP_POLL,
)
from .devices import (
    Level,
    active,
    fact_intervals,
    link_facts,
    mark_conflicts,
    plan_intervals,
    switchable,
)
from .forecast import Plan, forecast_day, horizon
from .history import read_day, read_states
from .model import Device, Interval, PlanSummary, TimelineEvent
from .sources import async_read

_LOGGER = logging.getLogger(__name__)


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Zarejestruj komendy."""
    websocket_api.async_register_command(hass, ws_day)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "house_timeline/day",
        vol.Required("date"): cv.date,
        vol.Optional("intervals", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_day(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Zwróć zdarzenia jednego dnia w strefie czasowej HA.

    Przeszłość pochodzi z recordera, przyszłość z prognozy. Gdy jedna z części
    zawiedzie, druga działa dalej, a `unavailable` mówi karcie, czego brakuje.
    `plan` porównuje migawkę prognozy dnia z tym, co się wydarzyło, `anytime`
    wymienia automatyzacje, których nie da się przewidzieć, a `devices` (na
    życzenie, bo kosztuje zapytanie do recordera) przedziały włączenia encji.
    """
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "House Timeline is not set up"
        )
        return
    start = dt_util.start_of_local_day(msg["date"])
    end = dt_util.start_of_local_day(msg["date"] + timedelta(days=1))
    now = dt_util.utcnow()
    user = connection.user
    can_read = _reader(user)
    options = entries[0].options
    domains = frozenset(options.get(CONF_DOMAINS, DEFAULT_DOMAINS))
    observer = get_astral_observer(hass)
    events: list[TimelineEvent] = []
    unavailable: list[str] = []
    plan: PlanSummary | None = None

    plans: list[Plan] = []
    try:
        plans = await async_read(hass, domains)
    except Exception:  # wnętrze HA mogło się zmienić, a historia ma działać dalej
        _LOGGER.exception("Reading the automation configuration failed")
        unavailable.append("forecast")

    if start < now:
        targets = {plan.entity_id: plan.targets for plan in plans}
        if "recorder" not in hass.config.components:
            unavailable.append("history")
        else:
            try:
                events += _visible(
                    await get_instance(hass).async_add_executor_job(
                        read_day, hass, start, end, domains, targets
                    ),
                    user,
                )
            except SQLAlchemyError:
                # Schemat recordera to wnętrze HA: po jego zmianie historia ma
                # zgasnąć z czytelnym komunikatem, a nie zabrać ze sobą prognozy.
                _LOGGER.exception("Reading the recorder failed")
                unavailable.append("history")
        if "history" not in unavailable and (
            saved := await snapshot.async_load(entries[0].runtime_data, msg["date"])
        ):
            since, planned = saved
            # Pominięcie trafia do recordera dopiero przy następnym odczycie
            # traces, więc najświeższych wystąpień jeszcze nie rozliczamy.
            # Plan liczymy z tego, co użytkownik widzi: liczby też coś zdradzają.
            missed, plan = snapshot.compare(
                since, _visible(planned, user), events, now - 2 * SKIP_POLL
            )
            events += missed

    ahead = now < end and start < horizon(now)
    if ahead:
        events += _visible(forecast_day(plans, max(start, now), end, observer), user)
    events.sort(key=lambda event: event["start"])
    window = timedelta(
        minutes=options.get(CONF_CONFLICT_MINUTES, DEFAULT_CONFLICT_MINUTES)
    )
    mark_conflicts(events, window)

    devices: list[Device] | None = None
    if msg["intervals"]:
        watched = [
            entity_id
            for entity_id in hass.states.async_entity_ids(domains)
            if switchable(entity_id) and can_read(entity_id)
        ]
        found: dict[str, list[Interval]] = {}
        until = min(end, now)
        if start < now and watched and "history" not in unavailable:
            try:
                states = await get_instance(hass).async_add_executor_job(
                    read_states, hass, start, until, watched
                )
            except SQLAlchemyError:
                _LOGGER.exception("Reading the state history failed")
                unavailable.append("history")
            else:
                for entity_id, changes in states.items():
                    found[entity_id] = fact_intervals(changes, entity_id, start, until)
                link_facts(found, events)
        if ahead:
            planned = _plan_intervals(
                hass, user, plans, events, watched, start, end, now
            )
            for entity_id, intervals in planned.items():
                found.setdefault(entity_id, []).extend(intervals)
        devices = [
            {"entity_id": entity_id, "intervals": intervals}
            for entity_id, intervals in found.items()
            if intervals
        ]
        devices.sort(key=lambda device: device["intervals"][0]["start"])

    connection.send_result(
        msg["id"],
        {
            "start": start,
            "end": end,
            "events": events,
            "plan": plan,
            "anytime": [
                {"entity_id": item.entity_id, "name": item.name}
                for item in plans
                if ahead and item.enabled and item.anytime and can_read(item.entity_id)
            ],
            "devices": devices,
            "unavailable": unavailable,
        },
    )


def _plan_intervals(
    hass: HomeAssistant,
    user: User,
    plans: list[Plan],
    events: list[TimelineEvent],
    watched: list[str],
    start: datetime,
    end: datetime,
    now: datetime,
) -> dict[str, list[Interval]]:
    """Zwróć planowane przedziały włączenia dnia [start, end).

    Stan na początku dnia wynika z planu dni poprzednich, licząc od stanu
    encji w tej chwili. `events` to zdarzenia żądanego dnia, już przefiltrowane
    dla użytkownika; wcześniejsze dni liczymy z tego samego, co on widzi.
    """
    targeted = {target.entity_id for plan in plans for target in plan.targets}
    levels: dict[str, Level] = {}
    for entity_id in watched:
        state = hass.states.get(entity_id)
        on = state is not None and active(entity_id, state.state)
        # Encja włączona teraz zostaje włączona, dopóki plan jej nie wyłączy.
        if on or entity_id in targeted:
            levels[entity_id] = "on" if on else "off"
    observer = get_astral_observer(hass)
    day = dt_util.start_of_local_day(now)
    while day < start:
        following = dt_util.start_of_local_day(
            dt_util.as_local(day).date() + timedelta(days=1)
        )
        earlier = forecast_day(plans, max(day, now), following, observer)
        plan_intervals(levels, _visible(earlier, user), max(day, now), following)
        day = following
    found = plan_intervals(levels, events, max(start, now), end)
    if start > now:
        # W dniach przyszłych pokazujemy tylko encje, których dotyczy plan:
        # reszta byłaby zgadywaniem, że nic się nie zmieni.
        found = {key: value for key, value in found.items() if key in targeted}
    return found


def _reader(user: User) -> Callable[[str | None], bool]:
    """Zwróć funkcję mówiącą, czy użytkownik ma prawo czytać encję."""
    if user.is_admin or user.permissions.access_all_entities(POLICY_READ):
        return lambda entity_id: True
    return lambda entity_id: entity_id is None or user.permissions.check_entity(
        entity_id, POLICY_READ
    )


def _visible(events: list[TimelineEvent], user: User) -> list[TimelineEvent]:
    """Usuń wszystko, czego użytkownik nie ma prawa czytać."""
    if user.is_admin or user.permissions.access_all_entities(POLICY_READ):
        return events
    can_read = _reader(user)

    shown: list[TimelineEvent] = []
    for event in events:
        effects = [e for e in event["effects"] if can_read(e["entity_id"])]
        if not can_read(event["source"]) or (not event["source"] and not effects):
            continue
        shown.append({**event, "effects": effects})

    ids = {event["id"] for event in shown}
    for event in shown:
        cause = event["cause"]
        # Opis wyzwalacza z HA zawiera nazwy encji, np. "time set in
        # input_datetime.x", także wtedy, gdy przyczyna nie wskazuje encji.
        named = [
            word.strip("'\",.;:()")
            for word in (cause["description"] or "").split()
        ]
        if not can_read(cause["entity_id"]) or not all(
            can_read(word) for word in named if valid_entity_id(word)
        ):
            cause = {**cause, "entity_id": None, "description": None}
        if cause["event_id"] not in ids:
            cause = {**cause, "event_id": None}
        event["cause"] = cause
        if event["reason"]:
            event["reason"] = {
                **event["reason"],
                "conditions": [
                    {**item, "entities": [e for e in item["entities"] if can_read(e)]}
                    for item in event["reason"]["conditions"]
                ],
            }
    return shown
