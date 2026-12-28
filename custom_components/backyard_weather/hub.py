"""Collects station, model, lightning and alert data and keeps the results."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
import copy
from datetime import datetime, timedelta
import logging
from typing import Any

import aiohttp
from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, UnitOfLength
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_added_domain,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import (
    DistanceConverter,
    PressureConverter,
    SpeedConverter,
    TemperatureConverter,
)

from . import logic
from .companions import REPOSITORIES, CompanionError, async_install, async_is_missing
from .const import (
    AIR_EVERY,
    AIR_URL,
    ALERTS_EVERY,
    ALERTS_URL,
    CONF_COMPANIONS,
    CONF_PHONES,
    CONF_SENSORS,
    DASHBOARD_URL,
    DOMAIN,
    FORECAST_URL,
    GROUND_EVERY,
    MODEL_EVERY,
    MODELS,
    READINGS,
)

_LOGGER = logging.getLogger(__name__)
type BackyardWeatherEntry = ConfigEntry[Hub]

CONVERT = {"°F": TemperatureConverter, "mph": SpeedConverter, "inHg": PressureConverter, "in": DistanceConverter}


def _number(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _clock(ts: float, minutes: bool) -> str:
    t = dt_util.as_local(dt_util.utc_from_timestamp(ts))
    return f"{t.hour % 12 or 12}{f':{t.minute:02d}' if minutes else ''} {'PM' if t.hour >= 12 else 'AM'}"


def _stamp(text: str | None) -> int | None:
    t = dt_util.parse_datetime(text or "")
    return int(t.timestamp()) if t else None


class Hub:
    """The state behind the page."""

    _loaded = False

    def __init__(self, hass: HomeAssistant, entry: BackyardWeatherEntry) -> None:
        """Initialize."""
        self.hass = hass
        self.entry = entry
        self.station: dict[str, float] = {}
        self.sources: dict[str, str] = {}
        self.short: dict[str, Any] = {"items": [], "hourly": [], "rain15": []}
        self.lightning: dict[str, Any] = logic.summarize_strikes([], 0)
        self.alerts: list[dict] | None = None
        self.hail: dict[str, Any] | None = None
        self.no_alerts = False
        self._alerts_at = dt_util.utcnow().timestamp()
        self._noted = False
        self._telling = asyncio.Lock()
        self._stopped = False
        self._short_at = 0.0
        self.air: dict[str, Any] = {}
        self.fire: dict[str, Any] = {"level": None, "index": None, "hours": [], "days": [], "warning": False}
        self.raining = False
        # Kept across restarts
        self.data: dict[str, Any] = {
            "model": None, "learned": None, "day": None, "pressure": [], "hail_alerts": True, "radar_on_page": True, "sent": {},
            "rain": {}, "ground": None, "close_strike": 0,
        }
        self._store: Store[dict[str, Any]] = Store(hass, 1, DOMAIN)
        self._session = async_get_clientsession(hass)
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[CALLBACK_TYPE] = []
        self._unsub_station: CALLBACK_TYPE | None = None
        self._candidates: dict[str, list[str]] = {}
        self._pending: dict[str, CALLBACK_TYPE] = {}
        self._wind: deque[tuple[float, float]] = deque()
        self._last_rain = 0.0
        self._failing: set[str] = set()

    # ------------------------------------------------------------ lifecycle

    async def async_start(self) -> None:
        """Load saved data and start listening."""
        if saved := await self._store.async_load():
            self.data.update({k: v for k, v in saved.items() if k in self.data})
        self._loaded = True
        now = async_track_time_interval
        self._unsub += [
            now(self.hass, self._tick, timedelta(seconds=20)),
            now(self.hass, self._later(self.async_update_model), MODEL_EVERY),
            now(self.hass, self._later(self.async_update_alerts), ALERTS_EVERY),
            now(self.hass, self._later(self.async_update_air), AIR_EVERY),
            now(self.hass, self._later(self.async_update_ground), GROUND_EVERY),
            async_track_time_change(self.hass, self._learn, minute=1, second=0),
            async_track_state_added_domain(self.hass, "geo_location", self._on_strike),
            self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._on_registry),
            async_at_started(self.hass, self._check_setup),
        ]
        self._find_sensors()
        self._read_station()
        self._update_lightning()
        self._update_short()
        self.entry.async_create_background_task(self.hass, self.async_refresh(), "backyard_weather first refresh")

    async def async_stop(self) -> None:
        """Stop and save."""
        self._stopped = True
        for unsub in (*self._unsub, *self._pending.values()):
            unsub()
        self._unsub, self._pending = [], {}
        if self._unsub_station:
            self._unsub_station()
        if self._loaded:
            await self._store.async_save(copy.deepcopy(self.data))

    async def async_refresh(self) -> None:
        """Download everything now."""
        await asyncio.gather(self.async_update_model(), self.async_update_alerts(), self.async_update_air(), self.async_update_ground())

    def _later(self, method: Callable) -> Callable:
        async def run(_now: datetime) -> None:
            await method()

        return run

    @callback
    def listen(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        """Call update whenever something changes."""
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def _changed(self) -> None:
        for update in list(self._listeners):
            try:
                update()
            except Exception:  # one entity must not stop the others, or an alert
                _LOGGER.exception("Could not update an entity")

    def _save(self, delay: float = 60) -> None:
        """Save soon. Asking again does not put it off."""
        if self._loaded and not self._stopped:
            self._soon("save now" if delay < 60 else "save", delay, self._write)

    @callback
    def _write(self) -> None:
        self.hass.async_create_task(self._store.async_save(copy.deepcopy(self.data)))

    @callback
    def _soon(self, key: str, delay: float, action: Callable[[], None]) -> None:
        """Run action once after delay, however often it is asked for."""
        if key in self._pending or self._stopped:
            return

        @callback
        def run(_now: datetime) -> None:
            self._pending.pop(key, None)
            action()

        self._pending[key] = async_call_later(self.hass, delay, run)

    # ------------------------------------------------------------ station

    @callback
    def _on_registry(self, event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        entry = er.async_get(self.hass).async_get(event.data["entity_id"])
        if event.data["action"] == "remove" or (entry and entry.platform == "ecowitt"):
            self._soon("find", 1, self._find_sensors)

    @callback
    def _find_sensors(self) -> None:
        """Find every Ecowitt sensor that could give each reading."""
        by_key: dict[str, list[str]] = {}
        for e in er.async_get(self.hass).entities.values():
            if e.platform == "ecowitt" and e.domain == "sensor" and not e.disabled:
                by_key.setdefault(e.unique_id.rsplit("-", 1)[-1], []).append(e.entity_id)
        chosen = self.entry.options.get(CONF_SENSORS, {})
        self._candidates = {
            name: [chosen[name]] if chosen.get(name) else [e for k in keys for e in sorted(by_key.get(k, []))]
            for name, (keys, _unit) in READINGS.items()
        }
        if self._unsub_station:
            self._unsub_station()
        ids = {e for es in self._candidates.values() for e in es}
        self._unsub_station = async_track_state_change_event(self.hass, ids, self._on_station) if ids else None
        self._read_station()

    @callback
    def _on_station(self, _event: Event) -> None:
        # One upload changes many sensors at once
        self._soon("station", 0.3, self._read_station)

    @callback
    def _read_station(self) -> None:
        """Read the station. A sensor that is reporting wins over a dead one."""
        station: dict[str, float] = {}
        self.sources = {}
        for name, (_keys, unit) in READINGS.items():
            for entity_id in self._candidates[name]:
                state = self.hass.states.get(entity_id)
                value = _number(state.state) if state else None
                if value is not None:
                    value = self._to_us(value, state.attributes.get(ATTR_UNIT_OF_MEASUREMENT), unit)
                if value is None:
                    continue
                station[name] = value
                self.sources[name] = entity_id
                break
        if {"temperature", "humidity"} <= station.keys():
            t, rh = station["temperature"], station["humidity"]
            station.setdefault("dew_point", logic.dew_point(t, rh))
            station.setdefault("feels_like", logic.feels_like(t, rh, station.get("wind_speed", 0)))
        self.station = station
        self._track_history()
        self._changed()
        # Once a minute is plenty for a forecast, and easier on the database
        self._soon("short", max(1, self._short_at + 60 - dt_util.utcnow().timestamp()), self._update_short)

    @staticmethod
    def _to_us(value: float, source: str | None, unit: str | None) -> float | None:
        """Convert to the page's units. A sensor of another kind gives nothing."""
        if source is None or unit is None or source == unit:
            return value
        if unit == "in/h":
            source, per, time = source.partition("/")
            if time != "h":
                return None
            unit = "in"
        converter = CONVERT.get(unit)
        if converter is None or source not in converter.VALID_UNITS:
            return None
        return converter.convert(value, source, unit)

    def _track_history(self) -> None:
        now = dt_util.utcnow().timestamp()
        s = self.station
        if "wind_speed" in s:
            self._wind.append((now, s["wind_speed"]))
        while self._wind and self._wind[0][0] < now - 600:
            self._wind.popleft()
        if s.get("rain_rate", 0) > 0:
            self._last_rain = now
        self.raining = now - self._last_rain < 600
        if "temperature" in s:
            day, t = dt_util.now().date().isoformat(), s["temperature"]
            old = self.data["day"]
            if not old or old["date"] != day:
                old = {"date": day, "hi": t, "lo": t}
            self.data["day"] = {"date": day, "hi": max(old["hi"], t), "lo": min(old["lo"], t)}
        if "rain_today" in s:
            logic.track_rain(self.data["rain"], round(s["rain_today"], 3), dt_util.now().date().isoformat(), now)
        if "pressure" in s:
            p = self.data["pressure"]
            if not p or now - p[-1][0] >= 300:
                p.append([int(now), round(s["pressure"], 3)])
            self.data["pressure"] = [x for x in p if x[0] > now - 3.25 * 3600]
        self._save()

    @property
    def today(self) -> dict[str, float]:
        """Return today's measured high and low."""
        day = self.data["day"]
        return day if day and day["date"] == dt_util.now().date().isoformat() else {}

    @property
    def pressure_change(self) -> float | None:
        """Return the pressure change over 3 hours, once there is enough history."""
        p = self.data["pressure"]
        if "pressure" not in self.station or not p or p[-1][0] - p[0][0] < 2 * 3600:
            return None
        return round(self.station["pressure"] - p[0][1], 3)

    @property
    def _obs(self) -> dict[str, float | None]:
        # Wind jumps around, so compare a 10-minute average with the models
        wind = sum(w for _, w in self._wind) / len(self._wind) if self._wind and "wind_speed" in self.station else None
        return {"temp": self.station.get("temperature"), "dew": self.station.get("dew_point"), "wind": wind}

    # ------------------------------------------------------------ forecast

    async def _get(self, url: str, params: dict[str, Any], headers: dict[str, str] | None = None) -> dict | None:
        """Download something. Nothing counts once the page is unloaded."""
        reply = await self._download(url, params, headers)
        return None if self._stopped else reply

    async def _download(self, url: str, params: dict[str, Any], headers: dict[str, str] | None) -> dict | None:
        try:
            async with self._session.get(url, params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as r:
                r.raise_for_status()
                reply = await r.json(content_type=None)
                self._failing.discard(url)
                return reply
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            # The full error would put the home location in the log
            reason = f"status {err.status}" if isinstance(err, aiohttp.ClientResponseError) else type(err).__name__
            _LOGGER.log(logging.DEBUG if url in self._failing else logging.WARNING, "Could not download %s: %s", url, reason)
            self._failing.add(url)
            return None

    @property
    def _place(self) -> dict[str, float]:
        c = self.hass.config
        return {"latitude": round(c.latitude, 2), "longitude": round(c.longitude, 2)}  # about half a mile

    async def async_update_model(self) -> None:
        """Download the online models. The last good copy stays if this fails."""
        common = {**self._place, "precipitation_unit": "inch", "timeformat": "unixtime", "timezone": "auto"}
        models, rain = await asyncio.gather(
            self._get(FORECAST_URL, {
                **common, "models": ",".join(MODELS), "forecast_days": 10, "past_hours": 2, "forecast_hours": 180,
                "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
                "hourly": "temperature_2m,dew_point_2m,wind_speed_10m,wind_gusts_10m,wind_direction_10m,"
                "precipitation_probability,precipitation,snowfall,cape,weather_code,is_day,snow_depth",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,"
                "snowfall_sum,wind_gusts_10m_max,uv_index_max,weather_code,sunrise,sunset",
            }),
            self._get(FORECAST_URL, {**common, "minutely_15": "precipitation", "forecast_minutely_15": 20}),
        )
        old = self.data["model"] or {}
        try:
            new = {**logic.blend_models(models, MODELS), "updated": dt_util.utcnow().isoformat()} if models else {}
        except (KeyError, TypeError, IndexError):
            _LOGGER.warning("Unexpected forecast reply", exc_info=True)
            new = {}
        for day in new.get("daily", []):
            # The reply uses one clock offset throughout, so days slip when clocks change
            local = dt_util.as_local(dt_util.utc_from_timestamp(day["t"] + 43200))
            day["t"] = int(dt_util.start_of_local_day(local.date()).timestamp())
        rain15 = {"rain15": rain["minutely_15"]} if rain and "minutely_15" in rain else {}
        if not new and not rain15:
            return
        self.data["model"] = {**old, **new, **rain15}
        self._save()
        self._update_short()

    @callback
    def _update_short(self) -> None:
        now = self._short_at = dt_util.utcnow().timestamp()
        self._drop_ended(now)
        model = self.data["model"] or {}
        stats = (self.data["learned"] or {}).get("stats")
        hours = logic.short_term(model["hourly"], stats, self._obs, self.raining, now) if "hourly" in model else []
        rain = logic.rain_next(model.get("rain15"), self.station.get("rain_rate", 0), now)
        updated = dt_util.parse_datetime(model.get("updated") or "")
        self._update_fire(model.get("hourly") or {}, hours, now)
        items = logic.headlines(
            hours, rain, self.raining, self.station.get("temperature"), self.pressure_change, self.lightning, self.hail, self.fire, _clock,
            no_alerts=self.no_alerts, model_age=now - updated.timestamp() if updated and hours else 0,
        )
        temps = stats["temp"] if stats else []
        self.short = {
            "items": items, "hourly": hours, "rain15": rain, "miss_models": [s["raw"] for s in temps],
            "miss_station": [s["cor"] for s in temps], "checked": temps[2]["n"] if temps else 0,
        }
        self._changed()

    @callback
    def _learn(self, now: datetime) -> None:
        self._check_setup()
        hourly = (self.data["model"] or {}).get("hourly")
        if not hourly or "temperature" not in self.station:
            return
        hour = int(now.timestamp() // 3600 * 3600)
        self.data["learned"] = logic.learn(self.data["learned"], hourly, self._obs, hour)
        self._save()
        self._update_short()

    async def async_update_ground(self) -> None:
        """Download recent rain and the snow on the ground, for fire danger."""
        reply = await self._get(FORECAST_URL, {
            **self._place, "daily": "precipitation_sum", "past_days": 30, "forecast_days": 1, "current": "snow_depth",
            "precipitation_unit": "inch", "timezone": "auto",
        })
        if not reply or "daily" not in reply:
            return
        depth = _number((reply.get("current") or {}).get("snow_depth")) or 0
        unit = (reply.get("current_units") or {}).get("snow_depth", "m")
        inches = logic.TO_INCHES.get(unit, 39.37)
        daily = reply["daily"]
        self.data["ground"] = {"at": dt_util.utcnow().timestamp(), "snow_in": round(depth * inches, 1), "rain": dict(zip(daily["time"], daily["precipitation_sum"], strict=False))}
        self._save()
        self._update_short()

    def _update_fire(self, hourly: dict, tuned: list[dict], now: float) -> None:
        ground = self.data["ground"] or {}
        # Snow melts. After a day without news, the forecast's own snow cover counts
        snow = ground.get("snow_in") if now - ground.get("at", 0) < 86400 else None
        today = dt_util.now().date()
        dates = [(today - timedelta(days=n)).isoformat() for n in range(30, -1, -1)]
        # The station's own gauge wins for days it has measured
        gauge, models = self.data["rain"], ground.get("rain") or {}
        rain = [gauge.get("days", {}).get(d, models.get(d)) for d in dates]
        log = list(gauge.get("log", []))
        if gauge.get("since", now) > now - 86400 and models.get(dates[-1]):
            # The gauge has not been watched for a day yet
            log.append([now, max(0, models[dates[-1]] - sum(q for _, q in log))])
        self.fire = logic.fire_outlook(
            hourly, tuned, self._obs, self.station.get("wind_gust"), self.station.get("humidity"),
            raining=self.raining, rain=log, snow_in=snow, ts=now,
            day_of=lambda t: dt_util.as_local(dt_util.utc_from_timestamp(t)).date().isoformat(),
            warnings=[a for a in self.alerts or [] if a["event"] == "Red Flag Warning"],
        )
        known = [r for r in rain if r is not None]
        self.fire["dry_days"] = logic.dry_days(rain) if len(known) > 7 else None

    async def async_update_air(self) -> None:
        """Download air quality."""
        reply = await self._get(AIR_URL, {**self._place, "current": "us_aqi,pm2_5,pm10,ozone", "timezone": "auto"})
        if reply and reply.get("current"):
            self.air = reply["current"]
            self._changed()

    # ------------------------------------------------------------ lightning

    @callback
    def _on_strike(self, event: Event) -> None:
        state = event.data["new_state"]
        if state and state.attributes.get("source") == "blitzortung":
            self._soon("strike", 1, self._update_lightning)

    @callback
    def _tick(self, _now: datetime) -> None:
        was = self.raining
        self.raining = dt_util.utcnow().timestamp() - self._last_rain < 600
        self._update_lightning()
        if was != self.raining:
            self._soon("short now", 1, self._update_short)
        elif _now.second < 20:
            self._soon("short", 1, self._update_short)

    @callback
    def _update_lightning(self) -> None:
        now, c, strikes = dt_util.utcnow().timestamp(), self.hass.config, []
        for s in self.hass.states.async_all("geo_location"):
            a = s.attributes
            miles, at = _number(s.state), a.get("publication_date")
            at = dt_util.parse_datetime(at) if isinstance(at, str) else at
            if a.get("source") != "blitzortung" or miles is None or at is None:
                continue
            if a.get(ATTR_UNIT_OF_MEASUREMENT) == UnitOfLength.KILOMETERS:
                miles *= 0.621371
            strikes.append({
                "mi": round(miles, 1), "t": int(at.timestamp()),
                "b": logic.bearing(c.latitude, c.longitude, a["latitude"], a["longitude"]),
            })
        was = self.lightning["nearest"]
        close = max((s["t"] for s in strikes if s["mi"] <= 10), default=0)
        if close > self.data["close_strike"]:
            self.data["close_strike"] = close
            self._save(5)
        self.lightning = logic.summarize_strikes(strikes, now, self.data["close_strike"])
        entries = self.hass.config_entries.async_entries("blitzortung")
        self.lightning["watching"] = bool(strikes) or any(e.state is ConfigEntryState.LOADED and e.options.get("max_tracked_lightnings", 1) for e in entries)
        self._changed()
        if was != self.lightning["nearest"]:
            self._soon("short now", 1, self._update_short)

    # ------------------------------------------------------------ alerts

    async def async_update_alerts(self) -> None:
        """Download National Weather Service alerts for home."""
        c = self.hass.config
        reply = await self._get(
            ALERTS_URL, {"point": f"{round(c.latitude, 3)},{round(c.longitude, 3)}"},
            {"User-Agent": "ha-backyard-weather", "Accept": "application/geo+json"},
        )
        now = dt_util.utcnow().timestamp()
        if reply is None or "features" not in reply:
            if now - self._alerts_at > 600 and not self.no_alerts and not self._stopped:
                self.no_alerts = True
                self._update_short()
            await self._hail_alert()  # a phone may still be waiting
            return
        self._alerts_at, self.no_alerts = now, False
        found = []
        for p in (f["properties"] for f in reply["features"]):
            if p.get("status") != "Actual" or p.get("messageType") == "Cancel":
                continue
            found.append({
                "key": logic.alert_key(p), "event": p.get("event"), "severity": p.get("severity"), "seen": int(now),
                "onset": _stamp(p.get("onset") or p.get("effective")), "ends": _stamp(p.get("ends") or p.get("expires")),
                "text": (p.get("description") or "")[:1500], "do": (p.get("instruction") or "")[:800], **logic.hail_in_alert(p),
            })
        self.alerts = found
        # The phone comes first. Nothing on the page may hold it up.
        await self._hail_alert()
        self._update_short()

    def _drop_ended(self, now: float) -> None:
        """Forget alerts that are over, also while no new ones can be loaded."""
        if self.alerts is not None:
            self.alerts = [a for a in self.alerts if a["ends"] is None and now - a["seen"] < 43200 or (a["ends"] or 0) > now]
        hail = [a for a in self.alerts or [] if a["hail"]]
        self.hail = {
            "size": max(a["hail_in"] for a in hail), "seen": any(a["hail_seen"] for a in hail),
            "ends": max((a["ends"] for a in hail if a["ends"]), default=None), "tornado": any(a["event"] == "Tornado Warning" for a in hail),
        } if hail else None

    async def _hail_alert(self) -> None:
        """Tell each phone once about each warning, and again if the hail grows.

        A phone that could not be reached is tried again with the next check.
        """
        async with self._telling:
            await self._async_tell_new()

    async def _async_tell_new(self) -> None:
        now = dt_util.utcnow().timestamp()
        self._drop_ended(now)
        warnings = [a for a in self.alerts or [] if a["hail"]]
        sent = self.data["sent"] = logic.forget_ended(self.data["sent"], warnings, now)
        if not warnings and self._noted:
            persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_hail")
            self._noted = False
        if not self.data["hail_alerts"]:
            return
        for phone in ("", *self.entry.options.get(CONF_PHONES, [])):
            due = logic.alerts_due(warnings, sent, phone)
            if due and await self._async_tell(phone, *logic.alert_text(due, _clock), f"{DOMAIN}_hail"):
                logic.mark_sent(due, sent, phone, now)
                self._noted = self._noted or not phone
                self._save(1)

    async def _async_tell(self, phone: str, title: str, message: str, tag: str) -> bool:
        """Alert one phone, or Home Assistant itself. Return whether it was handed over."""
        if not phone:
            persistent_notification.async_create(self.hass, message, title, tag)
            return True
        try:
            async with asyncio.timeout(20):
                await self.hass.services.async_call("notify", phone, {
                    "title": title, "message": message,
                    "data": {
                        "tag": tag, "url": f"/{DASHBOARD_URL}/home", "clickAction": f"/{DASHBOARD_URL}/home",
                        "ttl": 0, "priority": "high", "channel": "Hail", "importance": "high",
                        "push": {"interruption-level": "time-sensitive"},
                    },
                }, blocking=True)
        except Exception as err:  # noqa: BLE001 - one phone must not stop the others
            _LOGGER.warning("Could not alert a phone: %s. Trying again with the next check", type(err).__name__)
            return False
        return True

    async def async_test_alert(self) -> None:
        """Send a test to the chosen phones and to Home Assistant itself."""
        for phone in ("", *self.entry.options.get(CONF_PHONES, [])):
            await self._async_tell(phone, "Hail alert test", "This is only a test. Hail alerts will reach this phone.", f"{DOMAIN}_test")

    def set_hail_alerts(self, on: bool) -> None:
        """Turn hail alerts on or off."""
        self.data["hail_alerts"] = on
        self._save(1)
        self._changed()

    def set_radar_on_page(self, on: bool) -> None:
        """Show or leave out the map on the Weather tab."""
        self.data["radar_on_page"] = on
        self._save(1)
        self._changed()

    # ------------------------------------------------------------ setup hints

    async def _async_install_companions(self) -> None:
        """Install what the user asked for during setup."""
        for name in REPOSITORIES:
            if await async_is_missing(self.hass, name):
                try:
                    await async_install(self.hass, name)
                except CompanionError as err:
                    _LOGGER.warning("Could not install %s: %s", REPOSITORIES[name], err)
        await self._async_check_setup()

    async def _async_check_setup(self) -> None:
        """Point out missing pieces under Settings > Repairs."""
        missing = {name: await async_is_missing(self.hass, name) for name in REPOSITORIES}
        missing["ecowitt"] = not self.hass.config_entries.async_entries("ecowitt")
        for name, gone in missing.items():
            if not gone:
                ir.async_delete_issue(self.hass, DOMAIN, f"missing_{name}")
                continue
            ir.async_create_issue(
                self.hass, DOMAIN, f"missing_{name}", is_fixable=name in REPOSITORIES, severity=ir.IssueSeverity.WARNING,
                translation_key=f"missing_{name}",
                learn_more_url=None if name in REPOSITORIES else "https://www.home-assistant.io/integrations/ecowitt/",
            )

    @callback
    def _check_setup(self, _hass: HomeAssistant | None = None) -> None:
        data = dict(self.entry.data)
        if CONF_COMPANIONS in data:
            del data[CONF_COMPANIONS]
            self.hass.config_entries.async_update_entry(self.entry, data=data)
            task = self._async_install_companions()
        else:
            task = self._async_check_setup()
        self.entry.async_create_background_task(self.hass, task, "backyard_weather check setup")
