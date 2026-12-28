"""Binary sensors."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import BackyardWeatherEntity
from .hub import BackyardWeatherEntry


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the binary sensors."""
    hub = entry.runtime_data
    async_add_entities([Raining(hub, "binary_sensor", "raining"), Storm(hub, "binary_sensor", "thunderstorm_near"), Hail(hub, "binary_sensor", "hail_warning")])


class Raining(BackyardWeatherEntity, BinarySensorEntity):
    """On while the gauge measures rain, and for 10 minutes after."""

    _attr_device_class = BinarySensorDeviceClass.MOISTURE

    @property
    def is_on(self) -> bool:
        """Return whether it rains."""
        return self.hub.raining


class Storm(BackyardWeatherEntity, BinarySensorEntity):
    """On when lightning struck within 60 miles in the last 30 minutes."""

    _attr_icon = "mdi:weather-lightning"

    @property
    def is_on(self) -> bool:
        """Return whether a storm is near."""
        near = self.hub.lightning["nearest"]
        return (near is not None and near <= 60) or self.hub.lightning["clear_at"] is not None


class Hail(BackyardWeatherEntity, BinarySensorEntity):
    """On while a warning that mentions hail covers home."""

    _attr_icon = "mdi:weather-hail"

    @property
    def available(self) -> bool:
        """Return whether it is known. Silence is not the same as no warning."""
        return self.hub.hail is not None or not self.hub.no_alerts

    @property
    def is_on(self) -> bool:
        """Return whether there is a hail warning."""
        return self.hub.hail is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the expected size in inches and the end time."""
        return self.hub.hail or {"size": 0, "seen": False, "ends": None, "tornado": False}
