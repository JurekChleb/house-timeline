"""Dodanie i usunięcie integracji."""

from typing import Any

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.house_timeline.const import (
    CARD_URL,
    CONF_CONFLICT_MINUTES,
    CONF_DOMAINS,
    DOMAIN,
)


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


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_card_is_served_and_loaded_by_the_frontend(
    hass: HomeAssistant, hass_client_no_auth: Any
) -> None:
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    client = await hass_client_no_auth()

    card = await client.get(CARD_URL)
    assert card.status == 200
    assert 'customElements.define("house-timeline-card"' in await card.text()

    assert f"{CARD_URL}?v=0.4.0" in hass.data[DATA_EXTRA_MODULE_URL].urls


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_choose_tracked_domains(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    hass.states.async_set("binary_sensor.door", "off")

    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["type"] is FlowResultType.FORM
    assert "binary_sensor" in form["data_schema"].schema[CONF_DOMAINS].options

    assert form["data_schema"]({CONF_DOMAINS: ["light"]})[CONF_CONFLICT_MINUTES] == 10

    chosen = {CONF_DOMAINS: ["binary_sensor", "light"], CONF_CONFLICT_MINUTES: 5}
    done = await hass.config_entries.options.async_configure(form["flow_id"], chosen)
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == chosen
