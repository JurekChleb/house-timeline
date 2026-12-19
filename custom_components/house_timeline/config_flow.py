"""Dodawanie integracji z interfejsu Home Assistanta."""

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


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
