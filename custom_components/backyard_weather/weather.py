"""The weather entity, for any card, automation or voice assistant."""

from __future__ import annotations

from homeassistant.components.weather import Forecast, WeatherEntity, WeatherEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .entity import BackyardWeatherEntity
from .hub import BackyardWeatherEntry, Hub

CONDITION_NAMES = {
    "sunny": "Sunny", "clear-night": "Clear", "partlycloudy": "Partly cloudy", "cloudy": "Cloudy", "fog": "Fog", "rainy": "Rain",
    "pouring": "Heavy rain", "snowy": "Snow", "snowy-rainy": "Wintry mix", "hail": "Hail", "lightning": "Lightning nearby",
    "lightning-rainy": "Thunderstorm",
}


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the weather entity."""
    async_add_entities([HomeWeather(entry.runtime_data)])


def _iso(ts: float) -> str:
    return dt_util.utc_from_timestamp(ts).isoformat()


class HomeWeather(BackyardWeatherEntity, WeatherEntity):
    """Station readings with the blended forecast."""

    _attr_attribution = "Your Ecowitt station; Open-Meteo.com (NOAA, ECMWF); lightning by Blitzortung.org"
    _attr_native_temperature_unit = "°F"
    _attr_native_pressure_unit = "inHg"
    _attr_native_wind_speed_unit = "mph"
    _attr_native_precipitation_unit = "in"
    _attr_supported_features = WeatherEntityFeature.FORECAST_HOURLY | WeatherEntityFeature.FORECAST_DAILY
    _unrecorded_attributes = frozenset({"summary"})
    _sent: tuple | None = None

    def __init__(self, hub: Hub) -> None:
        """Initialize."""
        super().__init__(hub, "weather", "home")
        self.entity_id = "weather.backyard"

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Return one line for the Overview: anything urgent, or the condition."""
        urgent = next((i["text"] for i in self.hub.short["items"] if i["level"] in ("serious", "warning")), None)
        return {"summary": urgent or CONDITION_NAMES.get(self.condition or "", "No forecast yet")}

    async def async_added_to_hass(self) -> None:
        """Follow the hub, and pass new forecasts on to cards."""
        self.async_on_remove(self.hub.listen(self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()
        model = self.hub.data["model"] or {}
        now = (id(self.hub.short["hourly"]), model.get("updated"))
        if now != self._sent:
            self._sent = now
            self.hass.async_create_task(self.async_update_listeners(None))

    @property
    def condition(self) -> str | None:
        """Return the condition: what the station sees, then the forecast."""
        hub, s = self.hub, self.hub.station
        near = hub.lightning["nearest"]
        storm = near is not None and near <= 10
        if hub.raining:
            if storm:
                return "lightning-rainy"
            if s.get("temperature", 50) <= 33:
                return "snowy"
            return "pouring" if s.get("rain_rate", 0) >= 0.3 else "rainy"
        if storm:
            return "lightning"
        if not hub.short["hourly"]:
            return None
        cond = hub.short["hourly"][0]["cond"]
        if cond in ("rainy", "pouring", "lightning-rainy", "hail"):
            return "cloudy"
        if cond in ("sunny", "clear-night"):
            return "sunny" if is_up(self.hass) else "clear-night"
        return cond

    native_temperature = property(lambda self: self.hub.station.get("temperature"))
    native_apparent_temperature = property(lambda self: self.hub.station.get("feels_like"))
    native_dew_point = property(lambda self: self.hub.station.get("dew_point"))
    humidity = property(lambda self: self.hub.station.get("humidity"))
    native_pressure = property(lambda self: self.hub.station.get("pressure"))
    native_wind_speed = property(lambda self: self.hub.station.get("wind_speed"))
    native_wind_gust_speed = property(lambda self: self.hub.station.get("wind_gust"))
    wind_bearing = property(lambda self: self.hub.station.get("wind_dir"))
    uv_index = property(lambda self: self.hub.station.get("uv"))

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the next 24 hours."""
        return [
            Forecast(
                datetime=_iso(h["t"]), condition=h["cond"], native_temperature=h["temp"], native_apparent_temperature=h["feels"], humidity=h["hum"], native_dew_point=h["dew"],
                native_precipitation=h["qpf"], precipitation_probability=h["chance"], native_wind_speed=h["wind"],
                native_wind_gust_speed=h["gust"], wind_bearing=h["dir"],
            )
            for h in self.hub.short["hourly"]
        ]

    async def async_forecast_daily(self) -> list[Forecast] | None:
        """Return the next days."""
        return [
            Forecast(
                datetime=_iso(d["t"]), condition=d["cond"], native_temperature=d["hi"], native_templow=d["lo"], native_precipitation=d["qpf"],
                precipitation_probability=d["chance"], native_wind_gust_speed=d["gust"], uv_index=d["uv"],
            )
            for d in (self.hub.data["model"] or {}).get("daily", [])
        ]
