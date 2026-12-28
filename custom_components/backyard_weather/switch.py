"""The hail alert switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import BackyardWeatherEntity
from .hub import BackyardWeatherEntry


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the switch."""
    async_add_entities([HailAlerts(entry.runtime_data, "switch", "hail_alerts")])


class HailAlerts(BackyardWeatherEntity, SwitchEntity):
    """Turns hail alerts on and off."""

    _attr_icon = "mdi:weather-hail"

    @property
    def is_on(self) -> bool:
        """Return whether alerts are sent."""
        return self.hub.data["hail_alerts"]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Send alerts."""
        self.hub.set_hail_alerts(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop sending alerts."""
        self.hub.set_hail_alerts(False)
