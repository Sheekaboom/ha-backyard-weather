"""Buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import BackyardWeatherEntity
from .hub import BackyardWeatherEntry


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the buttons."""
    hub = entry.runtime_data
    async_add_entities([TestAlert(hub, "button", "test_alert"), Refresh(hub, "button", "refresh")])


class TestAlert(BackyardWeatherEntity, ButtonEntity):
    """Sends a test alert."""

    _attr_icon = "mdi:cellphone-message"

    async def async_press(self) -> None:
        """Send it."""
        await self.hub.async_test_alert()


class Refresh(BackyardWeatherEntity, ButtonEntity):
    """Downloads everything now."""

    _attr_icon = "mdi:refresh"

    async def async_press(self) -> None:
        """Download."""
        await self.hub.async_refresh()
