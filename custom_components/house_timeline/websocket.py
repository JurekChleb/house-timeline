"""API dla karty. Działa bez uprawnień administratora.

Odpowiedź składa się wyłącznie z pól zdarzenia osi: bez danych akcji, szablonów,
zmiennych, surowej konfiguracji i nazw użytkowników.
"""

import logging
from datetime import timedelta
from typing import Any

import voluptuous as vol
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.recorder import get_instance
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.util import dt as dt_util
from sqlalchemy.exc import SQLAlchemyError

from . import snapshot
from .const import CONF_DOMAINS, DEFAULT_DOMAINS, DOMAIN, SKIP_POLL
from .forecast import Plan, forecast_day, horizon
from .history import read_day
from .model import PlanSummary, TimelineEvent
from .sources import async_read

_LOGGER = logging.getLogger(__name__)


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Zarejestruj komendy."""
    websocket_api.async_register_command(hass, ws_day)


@websocket_api.websocket_command(
    {vol.Required("type"): "house_timeline/day", vol.Required("date"): cv.date}
)
@websocket_api.async_response
async def ws_day(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Zwróć zdarzenia jednego dnia w strefie czasowej HA.

    Przeszłość pochodzi z recordera, przyszłość z prognozy. Gdy jedna z części
    zawiedzie, druga działa dalej, a `unavailable` mówi karcie, czego brakuje.
    `plan` porównuje migawkę prognozy dnia z tym, co się wydarzyło.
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
    domains = frozenset(entries[0].options.get(CONF_DOMAINS, DEFAULT_DOMAINS))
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

    if now < end and start < horizon(now):
        events += _visible(
            forecast_day(plans, max(start, now), end, get_astral_observer(hass)), user
        )
    events.sort(key=lambda event: event["start"])

    connection.send_result(
        msg["id"],
        {
            "start": start,
            "end": end,
            "events": events,
            "plan": plan,
            "unavailable": unavailable,
        },
    )


def _visible(events: list[TimelineEvent], user: User) -> list[TimelineEvent]:
    """Usuń wszystko, czego użytkownik nie ma prawa czytać."""
    if user.is_admin or user.permissions.access_all_entities(POLICY_READ):
        return events

    def can_read(entity_id: str | None) -> bool:
        return entity_id is None or user.permissions.check_entity(
            entity_id, POLICY_READ
        )

    shown: list[TimelineEvent] = []
    for event in events:
        effects = [e for e in event["effects"] if can_read(e["entity_id"])]
        if not can_read(event["source"]) or (not event["source"] and not effects):
            continue
        shown.append({**event, "effects": effects})

    ids = {event["id"] for event in shown}
    for event in shown:
        cause = event["cause"]
        if not can_read(cause["entity_id"]):
            # Opis wyzwalacza zawiera nazwę encji, więc znika razem z nią.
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
                ]
            }
    return shown
