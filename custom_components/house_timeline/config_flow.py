"""Dodawanie integracji i jej ustawienia w interfejsie Home Assistanta."""

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback, split_entity_id
from homeassistant.helpers import config_validation as cv

from .const import CONF_DOMAINS, DEFAULT_DOMAINS, DOMAIN


class HouseTimelineConfigFlow(ConfigFlow, domain=DOMAIN):
    """Dodanie bez pytań; drugi wpis blokuje single_config_entry w manifeście."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Potwierdzenie dodania."""
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="House Timeline", data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Ustawienia istniejącego wpisu."""
        return HouseTimelineOptionsFlow()


class HouseTimelineOptionsFlow(OptionsFlow):
    """Wybór domen, których zmiany stanu pokazuje oś."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Lista domen: domyślne, już wybrane i wszystkie obecne w HA."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_DOMAINS, DEFAULT_DOMAINS)
        present = {split_entity_id(e)[0] for e in self.hass.states.async_entity_ids()}
        choices = sorted({*DEFAULT_DOMAINS, *current, *present})
        schema = {
            vol.Required(CONF_DOMAINS, default=current): cv.multi_select(choices)
        }
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
