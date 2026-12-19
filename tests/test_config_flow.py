"""Dodanie i usunięcie integracji."""

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.house_timeline.const import DOMAIN


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_add_and_remove(hass: HomeAssistant) -> None:
    flow = hass.config_entries.flow
    form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert form["type"] is FlowResultType.FORM

    created = await flow.async_configure(form["flow_id"], {})
    await hass.async_block_till_done()
    assert created["type"] is FlowResultType.CREATE_ENTRY
    entry = created["result"]
    assert entry.state is ConfigEntryState.LOADED

    second = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "single_instance_allowed"

    await hass.config_entries.async_remove(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert not hass.config_entries.async_entries(DOMAIN)
