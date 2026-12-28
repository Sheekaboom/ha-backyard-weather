"""One-tap fixes under Settings > Repairs."""

from __future__ import annotations

from typing import Any

from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
import voluptuous as vol

from .companions import REPOSITORIES, CompanionError, async_install


class InstallCompanion(RepairsFlow):
    """Installs a missing companion once the user confirms."""

    def __init__(self, name: str) -> None:
        """Initialize."""
        self._name = name

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Start."""
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Ask, then install."""
        errors, reason = {}, ""
        if user_input is not None:
            try:
                await async_install(self.hass, self._name)
            except CompanionError as err:
                errors["base"], reason = "install_failed", str(err)
            else:
                return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="confirm", data_schema=vol.Schema({}), errors=errors,
            description_placeholders={"repository": f"https://github.com/{REPOSITORIES[self._name]}", "reason": reason},
        )


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None) -> RepairsFlow:
    """Return the fix for an issue."""
    return InstallCompanion(issue_id.removeprefix("missing_"))
