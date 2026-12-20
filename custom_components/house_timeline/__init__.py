"""House Timeline: oś czasu domu, przeszłość i prognoza."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from . import websocket
from .const import CARD_URL, CONF_DOMAINS, DEFAULT_DOMAINS, DOMAIN, SNAPSHOT_DAYS
from .forecast import forecast_day
from .sources import async_read

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.CALENDAR]
SNAPSHOT_KEY = f"{DOMAIN}.snapshots"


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


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Uruchom integrację z wpisu konfiguracji."""
    store: Store[dict[str, Any]] = Store(hass, 1, SNAPSHOT_KEY)

    async def snapshot(start: datetime) -> None:
        """Zapisz prognozę dnia od `start`, jeśli dzień jeszcze jej nie ma.

        Porównanie planu z wykonaniem liczone z bieżącej konfiguracji dawałoby
        fałszywe wyniki po każdej edycji automatyzacji.
        """
        today = dt_util.as_local(start).date()
        saved = await store.async_load() or {}
        if today.isoformat() in saved:
            return
        domains = frozenset(entry.options.get(CONF_DOMAINS, DEFAULT_DOMAINS))
        events = forecast_day(
            await async_read(hass, domains),
            start,
            dt_util.start_of_local_day(today + timedelta(days=1)),
            get_astral_observer(hass),
        )
        oldest = (today - timedelta(days=SNAPSHOT_DAYS)).isoformat()
        saved = {day: plan for day, plan in saved.items() if day >= oldest}
        saved[today.isoformat()] = {"from": start, "events": events}
        await store.async_save(saved)

    async def at_midnight(now: datetime) -> None:
        await snapshot(dt_util.start_of_local_day(now))

    async def at_start(hass: HomeAssistant) -> None:
        # HA nie działał o północy albo integracja jest nowa: plan od teraz.
        await snapshot(dt_util.utcnow())

    # Kilka sekund po północy, żeby nie trafić w poprzedni dzień.
    entry.async_on_unload(
        async_track_time_change(hass, at_midnight, hour=0, minute=0, second=5)
    )
    # Dopiero po starcie HA wszystkie automatyzacje są wczytane.
    entry.async_on_unload(async_at_started(hass, at_start))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Zatrzymaj integrację."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Usuń zapisane migawki razem z integracją."""
    await Store(hass, 1, SNAPSHOT_KEY).async_remove()
