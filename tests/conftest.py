"""Wspólne fixtures testów."""

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from helpers import Connect
from homeassistant.components.recorder import get_instance
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.house_timeline.const import DOMAIN


@pytest.fixture
async def connect(
    recorder_mock: Any,
    enable_custom_integrations: None,
    hass: HomeAssistant,
    hass_ws_client: Any,
) -> Connect:
    """Uruchom integrację; zwrócona funkcja loguje do API podanym tokenem."""
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    async def _connect(token: str) -> Callable[..., Awaitable[dict[str, Any]]]:
        client = await hass_ws_client(hass, token)

        async def call(**message: Any) -> dict[str, Any]:
            await hass.async_block_till_done()
            await get_instance(hass).async_block_till_done()
            await client.send_json_auto_id(message)
            return await client.receive_json()

        return call

    return _connect
