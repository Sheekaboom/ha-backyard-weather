"""Setup and settings."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
import voluptuous as vol

from .const import CONF_COMPANIONS, CONF_OVERVIEW, CONF_PHONES, CONF_SENSORS, DOMAIN, READINGS


def _phones_schema(hass: HomeAssistant, chosen: list[str]) -> vol.Schema:
    services = {s for s in hass.services.async_services_for_domain("notify") if s.startswith("mobile_app_")}
    options = [
        SelectOptionDict(value=s, label=s.removeprefix("mobile_app_").replace("_", " ").title())
        for s in sorted(services | set(chosen))
    ]
    return vol.Schema({
        vol.Optional(CONF_PHONES, default=chosen): SelectSelector(SelectSelectorConfig(options=options, multiple=True))
    })


class BackyardWeatherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up the page."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask which phones get hail alerts, and about the Overview."""
        if user_input is not None:
            # Done once, right after this
            install = {CONF_COMPANIONS: True} if user_input[CONF_COMPANIONS] else {}
            return self.async_create_entry(title="Backyard Weather", data=install, options={
                CONF_PHONES: user_input.get(CONF_PHONES, []), CONF_OVERVIEW: user_input[CONF_OVERVIEW],
            })
        schema = _phones_schema(self.hass, []).extend({
            vol.Required(CONF_COMPANIONS, default=True): bool, vol.Required(CONF_OVERVIEW, default=True): bool,
        })
        return self.async_show_form(step_id="user", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> BackyardWeatherOptionsFlow:
        """Return the settings."""
        return BackyardWeatherOptionsFlow()


class BackyardWeatherOptionsFlow(OptionsFlowWithReload):
    """Change the settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose what to change."""
        return self.async_show_menu(step_id="init", menu_options=["phones", "overview", "sensors"])

    async def async_step_phones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose phones."""
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(data={**options, CONF_PHONES: user_input.get(CONF_PHONES, [])})
        return self.async_show_form(step_id="phones", data_schema=_phones_schema(self.hass, options.get(CONF_PHONES, [])))

    async def async_step_overview(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose whether to replace the Overview's Weather summary."""
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(data={**options, **user_input})
        schema = vol.Schema({vol.Required(CONF_OVERVIEW, default=options.get(CONF_OVERVIEW, True)): bool})
        return self.async_show_form(step_id="overview", data_schema=schema)

    async def async_step_sensors(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose station sensors by hand."""
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(data={**options, CONF_SENSORS: {k: v for k, v in user_input.items() if v}})
        schema = vol.Schema({vol.Optional(k): EntitySelector(EntitySelectorConfig(domain="sensor")) for k in READINGS})
        return self.async_show_form(
            step_id="sensors", data_schema=self.add_suggested_values_to_schema(schema, options.get(CONF_SENSORS, {}))
        )
