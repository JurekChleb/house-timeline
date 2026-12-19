"""House Timeline: oś czasu domu, przeszłość i prognoza."""

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import websocket
from .const import CARD_URL, DOMAIN

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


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
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Zatrzymaj integrację."""
    return True
