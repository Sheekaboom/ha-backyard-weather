"""Sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass as Dev
from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.components.sensor import SensorStateClass as Kind
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import BackyardWeatherEntity
from .hub import BackyardWeatherEntry, Hub
from .logic import FIRE_LEVELS


@dataclass(frozen=True, kw_only=True)
class Sensor(SensorEntityDescription):
    """A sensor with its value and, for the cards, attributes."""

    value: Callable[[Hub], Any]
    attrs: Callable[[Hub], dict[str, Any]] | None = None
    # Station readings are unavailable, not unknown, while the station is silent
    station: bool = False
    known: Callable[[Hub], bool] = lambda hub: True


def _station(key: str, unit: str | None, dev: Dev | None, digits: int, kind: Kind = Kind.MEASUREMENT, icon: str | None = None) -> Sensor:
    return Sensor(
        key=key, native_unit_of_measurement=unit, device_class=dev, state_class=kind, icon=icon,
        suggested_display_precision=digits, station=True, value=lambda hub: hub.station.get(key),
    )


SENSORS = (
    _station("temperature", "°F", Dev.TEMPERATURE, 1),
    _station("feels_like", "°F", Dev.TEMPERATURE, 1),
    _station("dew_point", "°F", Dev.TEMPERATURE, 1),
    _station("humidity", "%", Dev.HUMIDITY, 0),
    _station("pressure", "inHg", Dev.ATMOSPHERIC_PRESSURE, 2),
    _station("wind_speed", "mph", Dev.WIND_SPEED, 0),
    _station("wind_gust", "mph", Dev.WIND_SPEED, 0),
    _station("max_gust", "mph", Dev.WIND_SPEED, 0),
    _station("wind_dir", "°", Dev.WIND_DIRECTION, 0, Kind.MEASUREMENT_ANGLE),
    _station("rain_rate", "in/h", Dev.PRECIPITATION_INTENSITY, 2),
    _station("rain_event", "in", Dev.PRECIPITATION, 2, Kind.TOTAL_INCREASING),
    _station("rain_today", "in", Dev.PRECIPITATION, 2, Kind.TOTAL_INCREASING),
    _station("rain_month", "in", Dev.PRECIPITATION, 2, Kind.TOTAL_INCREASING),
    _station("rain_year", "in", Dev.PRECIPITATION, 2, Kind.TOTAL_INCREASING),
    _station("solar", "W/m²", Dev.IRRADIANCE, 0),
    _station("uv", "UV index", None, 0, icon="mdi:sun-wireless"),
    Sensor(key="high_today", native_unit_of_measurement="°F", device_class=Dev.TEMPERATURE, suggested_display_precision=1, value=lambda h: h.today.get("hi")),
    Sensor(key="low_today", native_unit_of_measurement="°F", device_class=Dev.TEMPERATURE, suggested_display_precision=1, value=lambda h: h.today.get("lo")),
    Sensor(key="pressure_change_3h", native_unit_of_measurement="inHg", icon="mdi:gauge", suggested_display_precision=2, value=lambda h: h.pressure_change),
    Sensor(
        key="model", device_class=Dev.TIMESTAMP,
        value=lambda h: dt_util.parse_datetime((h.data["model"] or {}).get("updated") or ""),
        attrs=lambda h: {"daily": (h.data["model"] or {}).get("daily", [])},
    ),
    Sensor(
        key="short_term", icon="mdi:weather-partly-cloudy",
        value=lambda h: h.short["items"][0]["text"][:250] if h.short["items"] else ("Nothing notable in the next 12 hours" if h.short["hourly"] else None),
        attrs=lambda h: h.short,
    ),
    Sensor(
        key="lightning", icon="mdi:flash", native_unit_of_measurement="mi", device_class=Dev.DISTANCE, suggested_display_precision=1,
        value=lambda h: h.lightning["nearest"], attrs=lambda h: h.lightning, known=lambda h: h.lightning.get("watching", False) or h.lightning["clear_at"] is not None,
    ),
    Sensor(
        key="alerts", icon="mdi:alert", value=lambda h: None if h.alerts is None else len(h.alerts),
        attrs=lambda h: {"alerts": h.alerts or []}, known=lambda h: bool(h.alerts) or not h.no_alerts,
    ),
    Sensor(
        key="fire_danger", icon="mdi:fire-alert", device_class=Dev.ENUM, options=list(FIRE_LEVELS),
        value=lambda h: h.fire["level"], attrs=lambda h: h.fire,
    ),
    Sensor(key="fire_index", icon="mdi:fire", state_class=Kind.MEASUREMENT, value=lambda h: h.fire["index"]),
    Sensor(
        key="air_quality", device_class=Dev.AQI, state_class=Kind.MEASUREMENT, value=lambda h: h.air.get("us_aqi"),
        attrs=lambda h: {k: h.air.get(k) for k in ("pm2_5", "pm10", "ozone")},
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the sensors."""
    async_add_entities(PageSensor(entry.runtime_data, d) for d in SENSORS)


class PageSensor(BackyardWeatherEntity, SensorEntity):
    """One of the page's sensors."""

    entity_description: Sensor
    # Whole forecasts have no place in the history database
    _unrecorded_attributes = frozenset({
        "daily", "items", "hourly", "rain15", "miss_models", "miss_station", "checked", "alerts", "strikes",
        "nearest", "bearing", "compass", "nearest_time", "latest_time", "count_10", "count_30", "trend", "clear_at", "watching",
        "hours", "days", "peak", "index", "warning", "ground", "dry_days", "snow_in",
    })

    def __init__(self, hub: Hub, description: Sensor) -> None:
        """Initialize."""
        super().__init__(hub, "sensor", description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Return whether there is a reading."""
        return self.entity_description.known(self.hub) and (not self.entity_description.station or self.native_value is not None)

    @property
    def native_value(self) -> Any:
        """Return the value."""
        return self.entity_description.value(self.hub)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the data for the cards."""
        return self.entity_description.attrs(self.hub) if self.entity_description.attrs else None
