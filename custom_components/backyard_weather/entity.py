"""Shared entity code."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .hub import Hub


class BackyardWeatherEntity(Entity):
    """An entity that follows the hub."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: Hub, platform: str, key: str) -> None:
        """Initialize. The page's cards look entities up by these ids."""
        self.hub = hub
        self.entity_id = f"{platform}.wx_{key}"
        self._attr_unique_id = f"wx_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub.entry.entry_id)}, name="Backyard Weather", entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Follow the hub."""
        self.async_on_remove(self.hub.listen(self.async_write_ha_state))
