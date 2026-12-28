"""Constants for the Backyard Weather integration."""

from datetime import timedelta

DOMAIN = "backyard_weather"
DASHBOARD_URL = "backyard-weather"
STATIC_URL = "/backyard_weather_files"

CONF_COMPANIONS = "companions"
CONF_OVERVIEW = "overview"
CONF_PHONES = "phones"
CONF_SENSORS = "sensors"

MODEL_EVERY = timedelta(minutes=15)
ALERTS_EVERY = timedelta(minutes=1)
AIR_EVERY = timedelta(minutes=30)
GROUND_EVERY = timedelta(hours=3)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
ALERTS_URL = "https://api.weather.gov/alerts/active"

# Forecast models and their weight in the average.
MODELS = {"ncep_nbm_conus": 2, "best_match": 1, "ecmwf_ifs025": 1}

# Station reading -> Ecowitt sensor keys, best first, and the unit used here.
# The keys are the last part of the Ecowitt integration's unique ids, so they
# do not depend on the gateway model or on renamed entities.
READINGS: dict[str, tuple[tuple[str, ...], str | None]] = {
    "temperature": (("tempf", "tempc"), "°F"),
    "humidity": (("humidity",), "%"),
    "dew_point": (("dewpointf", "dewpointc"), "°F"),
    "feels_like": (("tempfeelsf", "tempfeelsc"), "°F"),
    "pressure": (("baromrelin", "baromrelhpa"), "inHg"),
    "wind_speed": (("windspeedmph", "windspeedkmh"), "mph"),
    "wind_gust": (("windgustmph", "windgustkmh"), "mph"),
    "wind_dir": (("winddir",), "°"),
    "max_gust": (("maxdailygust", "maxdailygustkmh"), "mph"),
    "rain_rate": (("rrain_piezo", "rrain_piezomm", "rainratein", "rainratemm"), "in/h"),
    "rain_event": (("erain_piezo", "erain_piezomm", "eventrainin", "eventrainmm"), "in"),
    "rain_today": (("drain_piezo", "drain_piezomm", "dailyrainin", "dailyrainmm"), "in"),
    "rain_month": (("mrain_piezo", "mrain_piezomm", "monthlyrainin", "monthlyrainmm"), "in"),
    "rain_year": (("yrain_piezo", "yrain_piezomm", "yearlyrainin", "yearlyrainmm"), "in"),
    "solar": (("solarradiation",), "W/m²"),
    "uv": (("uv",), None),
}
