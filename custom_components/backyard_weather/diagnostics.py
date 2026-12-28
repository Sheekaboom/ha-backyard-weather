"""Diagnostics, without the location."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .hub import BackyardWeatherEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: BackyardWeatherEntry) -> dict[str, Any]:
    """Return what the page knows."""
    hub = entry.runtime_data
    return {
        "station": hub.station, "sources": hub.sources, "short_term": hub.short, "learned": (hub.data["learned"] or {}).get("stats"),
        "model_updated": (hub.data["model"] or {}).get("updated"), "strikes": hub.lightning["count_30"],
        "phones": len(entry.options.get("phones", [])),
    }
