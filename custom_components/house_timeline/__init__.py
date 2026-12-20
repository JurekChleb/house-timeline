"""House Timeline: oś czasu domu, przeszłość i prognoza."""

import logging
from datetime import datetime
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import (
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from . import snapshot, websocket
from .const import (
    CARD_URL,
    CONF_DOMAINS,
    DEFAULT_DOMAINS,
    DOMAIN,
    EVENT_SKIPPED,
    SKIP_POLL,
)
from .sources import read_skipped

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.CALENDAR]

type TimelineConfigEntry = ConfigEntry[snapshot.Snapshots]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Udostępnij kartę i API.

    Raz na uruchomienie HA: ścieżek i komend nie da się wyrejestrować.
    """
    integration = await async_get_integration(hass, DOMAIN)
    card = Path(__file__).parent / "www" / "house-timeline-card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(card), cache_headers=False)]
    )
    # Wersja w adresie: po aktualizacji przeglądarka nie zostaje przy starym pliku.
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    websocket.async_setup(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TimelineConfigEntry) -> bool:
    """Uruchom integrację z wpisu konfiguracji."""
    store = entry.runtime_data = snapshot.async_store(hass)

    async def save(start: datetime) -> None:
        domains = frozenset(entry.options.get(CONF_DOMAINS, DEFAULT_DOMAINS))
        await snapshot.async_save(hass, store, domains, start)

    async def at_midnight(now: datetime) -> None:
        await save(dt_util.start_of_local_day(now))

    async def at_start(hass: HomeAssistant) -> None:
        # HA nie działał o północy albo integracja jest nowa: plan od teraz.
        await save(dt_util.utcnow())

    last = dt_util.utcnow()

    @callback
    def report_skipped(now: datetime) -> None:
        """Wyślij pominięte uruchomienia jako zdarzenia, które zapisze recorder."""
        nonlocal last
        try:
            skipped = read_skipped(hass, last, now)
        except Exception:  # traces to wnętrze HA: po zmianie giną tylko pominięcia
            _LOGGER.exception("Reading traces failed, skipped runs are not reported")
            stop()
            return
        last = now
        for data in skipped:
            hass.bus.async_fire(EVENT_SKIPPED, data)

    stop = async_track_time_interval(hass, report_skipped, SKIP_POLL)
    entry.async_on_unload(stop)

    # Kilka sekund po północy, żeby nie trafić w poprzedni dzień.
    entry.async_on_unload(
        async_track_time_change(hass, at_midnight, hour=0, minute=0, second=5)
    )
    # Dopiero po starcie HA wszystkie automatyzacje są wczytane.
    entry.async_on_unload(async_at_started(hass, at_start))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TimelineConfigEntry) -> bool:
    """Zatrzymaj integrację."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Usuń zapisane migawki razem z integracją."""
    await snapshot.async_store(hass).async_remove()
