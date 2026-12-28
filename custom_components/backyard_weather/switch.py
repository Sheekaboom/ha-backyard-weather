"""The page's switches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import BackyardWeatherEntity
from .hub import BackyardWeatherEntry


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the switches."""
    async_add_entities([HailAlerts(entry.runtime_data, "switch", "hail_alerts"), RadarOnPage(entry.runtime_data, "switch", "radar_on_page")])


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


class RadarOnPage(BackyardWeatherEntity, SwitchEntity):
    """Shows the small radar map on the Weather tab, or leaves it out."""

    _attr_icon = "mdi:radar"

    @property
    def is_on(self) -> bool:
        """Return whether the map is shown."""
        return self.hub.data["radar_on_page"]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Show the map."""
        self.hub.set_radar_on_page(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Leave the map out."""
        self.hub.set_radar_on_page(False)
