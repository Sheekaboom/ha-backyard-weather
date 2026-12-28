"""Forecast maths. No Home Assistant imports, so it can be tested on its own.

Units are °F, mph, inHg and inches. Times are Unix seconds.
"""

from __future__ import annotations

from math import atan2, cos, degrees, exp, floor, log, radians, sin, sqrt
import re
from statistics import median
from typing import Any

LEADS = 12
VARIABLES = ("temp", "dew", "wind")
# How much evidence it takes to move away from the starting guess.
PRIOR = {"temp": 60, "dew": 60, "wind": 120}
MEMORY = 0.996  # per hour, about ten days


def dew_point(temp: float, humidity: float) -> float:
    """Return the dew point (Magnus formula)."""
    c = (temp - 32) / 1.8
    g = log(max(humidity, 1) / 100) + 17.625 * c / (243.04 + c)
    return round(243.04 * g / (17.625 - g) * 1.8 + 32, 1)


def humidity_from(temp: float, dew: float) -> int:
    """Return relative humidity from temperature and dew point."""
    c, d = (temp - 32) / 1.8, (dew - 32) / 1.8
    return round(min(100, 100 * exp(17.625 * d / (243.04 + d) - 17.625 * c / (243.04 + c))))


def feels_like(t: float, rh: float, wind: float) -> float:
    """Return the National Weather Service wind chill or heat index."""
    if t <= 50 and wind > 3:
        v = wind**0.16
        return round(35.74 + 0.6215 * t - 35.75 * v + 0.4275 * t * v, 1)
    if t >= 80:
        return round(
            -42.379 + 2.04901523 * t + 10.14333127 * rh - 0.22475541 * t * rh
            - 0.00683783 * t * t - 0.05481717 * rh * rh + 0.00122874 * t * t * rh
            + 0.00085282 * t * rh * rh - 0.00000199 * t * t * rh * rh, 1)
    return round(t, 1)


def condition(code: float | None, day: Any = True) -> str:
    """Turn a WMO weather code into a Home Assistant condition."""
    c = 3 if code is None else int(code)
    if c <= 1:
        return "sunny" if day else "clear-night"
    if c in (96, 99):
        return "hail"
    for codes, name in (
        ((2,), "partlycloudy"), ((3,), "cloudy"), ((45, 48), "fog"), ((56, 57, 66, 67), "snowy-rainy"),
        ((65, 82), "pouring"), ((71, 73, 75, 77, 85, 86), "snowy"), ((95,), "lightning-rainy"),
    ):
        if c in codes:
            return name
    return "rainy" if c >= 51 else "cloudy"


# ---------------------------------------------------------------- models


TO_INCHES = {"m": 39.37, "ft": 12, "cm": 0.3937, "inch": 1, "in": 1}


def _average(block: dict, var: str, models: dict[str, int], i: int) -> tuple[float | None, list[float]]:
    total = weight = 0.0
    seen = []
    for model, w in models.items():
        series = block.get(f"{var}_{model}")
        if series and i < len(series) and series[i] is not None:
            total += w * series[i]
            weight += w
            seen.append(series[i])
    return (total / weight if weight else None), seen


def _first(block: dict, var: str, models: dict[str, int]) -> list:
    for model in ("best_match", *models):
        series = block.get(f"{var}_{model}")
        if series and any(v is not None for v in series):
            return series
    return []


def blend_models(content: dict, models: dict[str, int]) -> dict[str, Any]:
    """Average several models from one Open-Meteo reply."""
    h, d = content["hourly"], content["daily"]
    hourly: dict[str, list] = {"time": h["time"]}
    for var, key in {
        "temperature_2m": "temp", "dew_point_2m": "dew", "wind_speed_10m": "wind", "wind_gusts_10m": "gust",
        "precipitation_probability": "chance", "precipitation": "qpf", "snowfall": "snow", "cape": "cape",
    }.items():
        column = []
        for i in range(len(h["time"])):
            v, _ = _average(h, var, models, i)
            column.append(None if v is None else round(v, 3 if key == "qpf" else 1))
        hourly[key] = column
    for var, key in {"weather_code": "code", "wind_direction_10m": "dir", "is_day": "day"}.items():
        hourly[key] = _first(h, var, models)
    # These describe the hour before their time stamp. A row here starts at its time.
    for key in ("gust", "chance", "qpf", "snow"):
        hourly[key] = [*hourly[key][1:], None]
    # Snow lying on the ground, in inches. A model without it reports no usable unit.
    hourly["snow_in"] = []
    for model in ("best_match", *models):
        series = h.get(f"snow_depth_{model}")
        factor = TO_INCHES.get((content.get("hourly_units") or {}).get(f"snow_depth_{model}"))
        if series and factor and any(v is not None for v in series):
            hourly["snow_in"] = [None if v is None else round(v * factor, 1) for v in series]
            break

    daily = []
    codes, rises, sets = (_first(d, v, models) for v in ("weather_code", "sunrise", "sunset"))
    for i, t in enumerate(d["time"]):
        row: dict[str, Any] = {"t": t}
        for var, key in {
            "temperature_2m_max": "hi", "temperature_2m_min": "lo", "precipitation_probability_max": "chance",
            "precipitation_sum": "qpf", "snowfall_sum": "snow", "wind_gusts_10m_max": "gust", "uv_index_max": "uv",
        }.items():
            v, seen = _average(d, var, models, i)
            row[key] = None if v is None else round(v, 2 if key in ("qpf", "snow") else 0)
            if key in ("hi", "lo") and len(seen) > 1:
                row[f"{key}_range"] = [round(min(seen)), round(max(seen))]
        if row["hi"] is None or row["lo"] is None:
            continue
        row["cond"] = condition(codes[i] if i < len(codes) else 3)
        row["sunrise"] = rises[i] if i < len(rises) else None
        row["sunset"] = sets[i] if i < len(sets) else None
        daily.append(row)
    return {"hourly": hourly, "daily": daily}


# ---------------------------------------------------------------- learning


def _start(lead: float) -> float:
    return exp(-lead / 5)


def learn(prev: dict | None, hourly: dict, obs: dict[str, float | None], ts: int) -> dict[str, Any]:
    """Score the last 12 hours of forecasts and re-fit the station correction.

    "k" is the share of today's station-minus-model gap that is still there
    1..12 hours later.
    """
    prev = prev or {}
    issued = prev.get("issued", [])
    by_time = {f["t"]: f for f in issued}
    i0 = round((ts - hourly["time"][0]) / 3600)
    stats: dict[str, list] = {}
    new: dict[str, Any] = {"t": ts, "gap": {}, "raw": {}, "cor": {}}
    for var in VARIABLES:
        rows = []
        for lead in range(1, LEADS + 1):
            s = (prev.get("stats") or {}).get(var)
            s = s[lead - 1] if s else {"xy": 0, "xx": 0, "raw": 0, "cor": 0, "n": 0, "k": _start(lead)}
            f = by_time.get(ts - lead * 3600)
            if f and obs[var] is not None and f["gap"][var] is not None and f["raw"][var][lead - 1] is not None:
                e_raw = obs[var] - f["raw"][var][lead - 1]
                e_cor = obs[var] - f["cor"][var][lead - 1]
                gap, n = f["gap"][var], s["n"] * MEMORY
                xy, xx = s["xy"] * MEMORY + gap * e_raw, s["xx"] * MEMORY + gap * gap
                k = (xy + PRIOR[var] * _start(lead)) / (xx + PRIOR[var])
                s = {
                    "xy": round(xy, 2), "xx": round(xx, 2), "n": round(n + 1, 2), "k": round(min(1, max(0, k)), 3),
                    "raw": round((s["raw"] * n + abs(e_raw)) / (n + 1), 3),
                    "cor": round((s["cor"] * n + abs(e_cor)) / (n + 1), 3),
                }
            rows.append(s)
        stats[var] = rows
        series = hourly[var]
        base = series[i0] if 0 <= i0 < len(series) else None
        gap = None if obs[var] is None or base is None else round(obs[var] - base, 2)
        raw = [series[i0 + n] if 0 <= i0 + n < len(series) else None for n in range(1, LEADS + 1)]
        new["gap"][var] = gap
        new["raw"][var] = raw
        new["cor"][var] = [None if x is None else round(x + (gap or 0) * rows[i]["k"], 2) for i, x in enumerate(raw)]
    kept = [f for f in issued if ts - LEADS * 3600 < f["t"] < ts]
    return {"stats": stats, "issued": [*kept, new]}


def _keep(stats: dict | None, var: str, lead: float) -> float:
    def at(n: int) -> float:
        return 1.0 if n == 0 else (stats[var][n - 1]["k"] if stats else _start(n))

    if lead >= LEADS:
        return at(LEADS) * exp(-(lead - LEADS) / 5)
    a = floor(max(lead, 0))
    return at(a) + (at(a + 1) - at(a)) * (max(lead, 0) - a)


# ---------------------------------------------------------------- short term


def short_term(hourly: dict, stats: dict | None, obs: dict[str, float | None], raining: bool, ts: float) -> list[dict]:
    """Return the next 24 hours, models corrected by the station."""
    times = hourly["time"]
    pos = (ts - times[0]) / 3600
    i0, part = floor(pos), pos - floor(pos)
    gap: dict[str, float] = {}
    for var in VARIABLES:
        s = hourly[var]
        ok = 0 <= i0 < len(s) - 1 and s[i0] is not None and s[i0 + 1] is not None and obs[var] is not None
        gap[var] = obs[var] - (s[i0] * (1 - part) + s[i0 + 1] * part) if ok else 0
    rows = []

    def get(key: str, i: int, default: Any = None) -> Any:
        s = hourly.get(key) or []
        return s[i] if i < len(s) and s[i] is not None else default

    for i in range(max(i0 + 1, 0), min(i0 + 25, len(times))):
        if hourly["temp"][i] is None:
            continue
        lead = (times[i] - ts) / 3600
        v = {
            var: None if hourly[var][i] is None else hourly[var][i] + gap[var] * _keep(stats, var, lead)
            for var in VARIABLES
        }
        temp = v["temp"]
        dew = None if v["dew"] is None else min(v["dew"], temp)
        wind = None if v["wind"] is None else max(v["wind"], 0)
        model_wind = hourly["wind"][i]
        ratio = min(1.5, max(0.5, wind / model_wind)) if wind is not None and model_wind and model_wind > 3 else 1
        chance = get("chance", i, 0)
        if raining:
            chance = max(chance, 90 * exp(-lead))
        gust = get("gust", i)
        hum = None if dew is None else humidity_from(temp, dew)
        rows.append({
            "t": times[i], "temp": round(temp, 1), "feels": None if hum is None or wind is None else feels_like(temp, hum, wind), "raw": hourly["temp"][i],
            "dew": None if dew is None else round(dew, 1), "hum": hum,
            "wind": None if wind is None else round(wind), "gust": None if gust is None else round(max(gust * ratio, wind or 0)),
            "dir": get("dir", i), "chance": round(chance), "qpf": get("qpf", i, 0), "snow": get("snow", i, 0),
            "cape": get("cape", i, 0), "cond": condition(get("code", i, 3), get("day", i, 1)),
        })
    return rows


def rain_next(m15: dict | None, rate: float, ts: float) -> list[dict]:
    """Return 3 hours of precipitation in 15-minute steps.

    The measured rain rate leads the first half hour, then the model does.
    """
    out: list[dict] = []
    for t, x in zip((m15 or {}).get("time", []), (m15 or {}).get("precipitation", []), strict=False):
        if t <= ts or len(out) == 12:
            continue
        a = min(1, max(0, exp(-((t - ts) / 60 - 7.5) / 30)))
        q = a * rate / 4 + (1 - a) * (x or 0) if rate > 0 else (1 - a / 2) * (x or 0)
        out.append({"t": t - 900, "in_h": round(q * 4, 3)})
    return out


# ---------------------------------------------------------------- lightning


def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """Return the compass bearing from one point to another."""
    a, b, dl = radians(lat1), radians(lat2), radians(lon2 - lon1)
    return round(degrees(atan2(sin(dl) * cos(b), cos(a) * sin(b) - sin(a) * cos(b) * cos(dl)))) % 360


def summarize_strikes(strikes: list[dict], ts: float, last_close: float = 0) -> dict[str, Any]:
    """Summarize strikes ({mi, b, t}) of the last 30 minutes.

    last_close is the time of the last strike within 10 miles. It is kept apart
    because in a busy storm the list of strikes covers only a few minutes.
    """
    s = sorted((x for x in strikes if ts - x["t"] <= 1800), key=lambda x: -x["t"])
    clear_at = int(last_close) + 1800 if last_close + 1800 > ts else None
    if not s:
        return {"nearest": None, "count_10": 0, "count_30": 0, "trend": "", "clear_at": clear_at, "strikes": []}
    near = min(s, key=lambda x: x["mi"])
    late = [x["mi"] for x in s if x["t"] > ts - 600]
    early = [x["mi"] for x in s if x["t"] <= ts - 600]
    trend = ""
    if len(late) >= 3 and len(early) >= 3:
        diff = median(early) - median(late)
        trend = "getting closer" if diff > 2 else "moving away" if diff < -2 else "holding steady"
    elif len(early) >= 3 and not late:
        trend = "quieting down"
    return {
        "nearest": near["mi"], "bearing": near["b"], "nearest_time": near["t"], "latest_time": s[0]["t"],
        "compass": ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((near["b"] + 22.5) // 45) % 8],
        "count_10": len(late), "count_30": len(s), "trend": trend,
        "clear_at": clear_at, "strikes": s[:120],
    }


# ---------------------------------------------------------------- hail

_HAIL_TEXT_EVENTS = {
    "Severe Thunderstorm Warning", "Tornado Warning", "Severe Weather Statement", "Special Weather Statement",
}
_HAIL_NAMES = (
    (4, "softball"), (2.75, "baseball"), (2.5, "tennis ball"), (1.75, "golf ball"), (1.5, "ping pong ball"),
    (1, "quarter"), (0.75, "penny"), (0.25, "pea"),
)


def hail_in_alert(props: dict) -> dict[str, Any]:
    """Read the hail tags of a National Weather Service alert, or its text."""
    params = props.get("parameters") or {}
    sizes = [float(x) for x in re.findall(r"\d*\.?\d+", " ".join(params.get("maxHailSize") or []))]
    size = max(sizes, default=0)
    worded = (
        not sizes and props.get("event") in _HAIL_TEXT_EVENTS
        and re.search(r"\bhail\b", props.get("description") or "", re.IGNORECASE) is not None
    )
    return {
        "hail": size > 0 or worded, "hail_in": size,
        "hail_seen": "OBSERVED" in " ".join(params.get("hailThreat") or []).upper(),
    }


def alert_key(props: dict) -> str:
    """Name a warning so that its updates keep the name and a new one gets another."""
    for vtec in (props.get("parameters") or {}).get("VTEC") or []:
        parts = vtec.strip("/").split(".")
        if len(parts) >= 6:
            return ".".join(parts[2:6])  # office, kind, level and event number
    first = min(props.get("references") or [], key=lambda r: r.get("sent") or "", default={})
    return first.get("identifier") or props.get("id") or f"{props.get('event')} {props.get('onset')}"


def covers(alert: dict, ts: float) -> bool:
    """Return whether an alert is in force at a time."""
    start, end = alert.get("onset") or 0, alert.get("ends")
    return start <= ts < (end if end is not None else max(start, alert.get("seen") or 0) + 43200)


def alerts_due(warnings: list[dict], sent: dict[str, dict], phone: str) -> list[dict]:
    """Return the hail warnings a phone has not had yet, or not with this size."""
    return [w for w in warnings if w["hail_in"] > sent.get(w["key"], {}).get("to", {}).get(phone, -1)]


def mark_sent(warnings: list[dict], sent: dict[str, dict], phone: str, ts: float) -> None:
    """Remember what a phone was told."""
    for w in warnings:
        entry = sent.setdefault(w["key"], {"to": {}})
        entry["to"][phone] = w["hail_in"]
        entry["until"] = max(entry.get("until", 0), w["ends"] or 0, ts)


def forget_ended(sent: dict[str, dict], warnings: list[dict], ts: float) -> dict[str, dict]:
    """Drop warnings that ended over an hour ago."""
    active = {w["key"] for w in warnings}
    return {k: v for k, v in sent.items() if k in active or v["until"] + 3600 > ts}


def alert_text(warnings: list[dict], clock: Any) -> tuple[str, str]:
    """Return the title and message for one or more hail warnings."""
    tornado = next((w for w in warnings if w["event"] == "Tornado Warning"), None)
    size = max(w["hail_in"] for w in warnings)
    ends = max((w["ends"] for w in warnings if w["ends"]), default=None)
    hail = f"Up to {hail_size(size)} hail" if size else "Hail"
    hail += " has been seen" if any(w["hail_seen"] for w in warnings) else " is possible"
    until = f", until {clock(ends, True)}" if ends else ""
    if tornado:
        return "TORNADO WARNING for your location", f"Take shelter now, in a basement or an inside room without windows. {hail} too{until}."
    return "Hail warning for your location", f"{hail}{until}. Get inside. Put cars under cover only if there is time."


def hail_size(size: float) -> str:
    """Describe a hail size in words."""
    name = next((n for limit, n in _HAIL_NAMES if size >= limit), None)
    return f"{size:g} inch" + (f" ({name} size)" if name else "")


# ---------------------------------------------------------------- fire danger

FIRE_LEVELS = ("low", "moderate", "high", "very_high", "extreme")
_FIRE_STEPS = (15, 30, 45, 70)
_FIRE_WORDS = {"low": "Low", "moderate": "Moderate", "high": "High", "very_high": "Very high", "extreme": "Extreme"}


def fire_index(temp: float, humidity: float, wind: float) -> int:
    """Return the Fosberg Fire Weather Index, 0 to 100 (wind is sustained, mph)."""
    h = min(100, max(0, humidity))
    if h < 10:
        m = 0.03229 + 0.281073 * h - 0.000578 * h * temp
    elif h <= 50:
        m = 2.22749 + 0.160107 * h - 0.014784 * temp
    else:
        m = 21.0606 + 0.005565 * h * h - 0.00035 * h * temp - 0.483199 * h
    x = min(30, max(0, m)) / 30
    damping = 1 - 2 * x + 1.5 * x**2 - 0.5 * x**3
    return round(min(100, damping * sqrt(1 + wind * wind) / 0.3002))


def _fire_level(index: float, humidity: float, gust: float, wet: str | None) -> int:
    level = sum(index >= step for step in _FIRE_STEPS)
    if humidity <= 15:
        level = max(level, 1)
        if gust >= 25:  # Red Flag weather in much of the West
            level = max(level, 3)
            # That kind of weather dries grass within hours
            wet = None if wet == "damp" else wet
    if wet in ("raining", "snow"):
        return 0
    return min(level, 1) if wet in ("rain", "damp") else level


def ground_wet(rain: list[list[float]], ts: float) -> str | None:
    """Return "rain" after 0.1 inch in 12 hours, "damp" after 0.1 inch in 24."""
    for hours, name in ((12, "rain"), (24, "damp")):
        if sum(q for when, q in rain if ts - hours * 3600 < when <= ts) >= 0.1:
            return name
    return None


def track_rain(rain: dict, total: float, day: str, ts: float) -> None:
    """Add what the gauge measured since the last reading.

    The station's daily total falls back to zero at its own midnight, which may
    come a little before or after Home Assistant's.
    """
    last = rain.get("last")
    if last is None or total < last["total"] or (day != last["day"] and ts - last["t"] > 6 * 3600):
        new = total
    else:
        new = total - last["total"]
    rain.setdefault("since", ts)
    rain["last"] = {"total": total, "day": day, "t": ts}
    days, log = rain.setdefault("days", {}), rain.setdefault("log", [])
    days[day] = round(days.get(day, 0) + new, 3)
    for old in sorted(days)[:-31]:
        del days[old]
    if new > 0:
        log.append([int(ts), round(new, 3)])
    rain["log"] = [x for x in log if x[0] > ts - 86400]


def dry_days(rain_by_day: list[float | None]) -> int:
    """Count the days since 0.1 inch of rain. The list ends with today."""
    for n, amount in enumerate(reversed(rain_by_day)):
        if (amount or 0) >= 0.1:
            return n
    return len(rain_by_day)


def fire_outlook(
    hourly: dict, tuned: list[dict], obs: dict[str, float | None], gust: float | None, humidity: float | None,
    *, raining: bool, rain: list[list[float]], snow_in: float | None, warnings: list[dict], ts: float, day_of: Any,
) -> dict[str, Any]:
    """Estimate fire danger from the weather, now and for the next 7 days.

    House stations often sit out of the wind, so the stronger of the station's
    and the models' wind counts. Wet ground lowers the level.
    rain lists [time, inches] of the last 24 hours. warnings are official Red
    Flag Warnings, which count for the hours they cover. day_of(ts) names the
    local day.
    """
    def at(key: str, i: int) -> float | None:
        s = hourly.get(key) or []
        return s[i] if 0 <= i < len(s) else None

    warning = any(covers(w, ts) for w in warnings)
    better = {r["t"]: r for r in tuned}
    hours = []
    rain = [[t, q] for t, q in rain if t <= ts]
    i_now = None
    for i, t in enumerate(hourly.get("time", [])):
        if t <= ts:
            i_now = i
            continue
        temp, dew = at("temp", i), at("dew", i)
        if r := better.get(t):
            temp, hum = r["temp"], r["hum"]
        else:
            hum = None if temp is None or dew is None else humidity_from(temp, min(dew, temp))
        winds = [w for w in (at("wind", i), r and r["wind"]) if w is not None]
        if temp is None or hum is None or not winds:
            continue
        gusts = [g for g in (at("gust", i), r and r["gust"]) if g is not None]
        # Only count rain that is likely to fall
        if (at("chance", i) or 0) >= 50:
            rain.append([t, at("qpf", i) or 0])
        # Today's snow stays until the models say otherwise
        snow = at("snow_in", i)
        if (snow_in or 0 if snow is None and t - ts < 172800 else snow or 0) >= 1:
            wet = "snow"
        else:
            wet = ground_wet(rain, t)
        index = fire_index(temp, hum, max(winds))
        level = _fire_level(index, hum, max(gusts, default=0), wet)
        if any(covers(w, t) for w in warnings):
            level = max(level, 3)
        hours.append({"t": t, "index": index, "level": level, "hum": hum, "wind": round(max(winds)), "gust": round(max(gusts, default=0))})

    if snow_in is None and i_now is not None:
        snow_in = at("snow_in", i_now)
    ground = "snow" if (snow_in or 0) >= 1 else ground_wet(rain, ts)
    now = None
    if obs["temp"] is not None and humidity is not None:
        winds = [w for w in (obs["wind"], at("wind", i_now) if i_now is not None else None) if w is not None]
        gusts = [g for g in (gust, at("gust", i_now) if i_now is not None else None) if g is not None]
        if winds:
            index = fire_index(obs["temp"], humidity, max(winds))
            now = {"index": index, "level": _fire_level(index, humidity, max(gusts, default=0), "raining" if raining else ground)}
    elif hours:
        now = {"index": hours[0]["index"], "level": 0 if raining else hours[0]["level"]}
    if now is None:
        return {"level": None, "index": None, "hours": [], "days": [], "warning": warning}
    if warning:
        now["level"] = max(now["level"], 3)
    days: dict[str, dict] = {}
    for h in hours:
        day = days.setdefault(day_of(h["t"]), {"t": h["t"], "level": 0, "index": -1, "hum": 100, "gust": 0, "at": h["t"], "n": 0})
        day["n"] += 1
        day["hum"], day["gust"] = min(day["hum"], h["hum"]), max(day["gust"], h["gust"])
        if (h["level"], h["index"]) > (day["level"], day["index"]):
            day.update(level=h["level"], index=h["index"], at=h["t"])
    today = day_of(ts)
    if today in days or now["level"]:
        day = days.setdefault(today, {"t": ts, "level": 0, "index": now["index"], "hum": round(humidity or 0), "gust": round(gust or 0), "at": ts, "n": 0})
        if now["level"] > day["level"]:
            day.update(level=now["level"], at=ts)
    week = sorted(days.values(), key=lambda d: d["t"])
    # A sliver of the last day says little about it
    week = [{k: v for k, v in d.items() if k != "n"} for i, d in enumerate(week) if i == 0 or d["n"] >= 12][:7]
    peak = max(hours[:24], key=lambda h: (h["level"], h["index"]), default=None)
    return {
        "level": FIRE_LEVELS[now["level"]], "index": now["index"], "warning": warning, "ground": "rain" if ground == "damp" else ground, "snow_in": snow_in or 0,
        "peak": {**peak, "level": FIRE_LEVELS[peak["level"]]} if peak else None, "hours": hours[:48], "days": week,
    }


# ---------------------------------------------------------------- headlines


def headlines(
    hours: list[dict], rain: list[dict], raining: bool, temp: float | None, pressure_3h: float | None,
    storm: dict | None, hail: dict | None, fire: dict | None, clock: Any, *, no_alerts: bool = False, model_age: float = 0,
) -> list[dict[str, str]]:
    """Return plain-language things to know, most urgent first.

    clock(ts, minutes) formats a local time.
    """
    out: list[dict[str, str]] = []

    def add(icon: str, level: str, text: str) -> None:
        out.append({"icon": f"mdi:{icon}", "level": level, "text": text})

    next12 = hours[:12]
    if hail:
        text = "TORNADO WARNING, take shelter. Hail" if hail.get("tornado") else "Hail warning"
        if hail["size"]:
            text += f", up to {hail_size(hail['size'])}"
        if hail["ends"]:
            text += f", until {clock(hail['ends'], True)}"
        add("weather-hail", "serious", text)
    if no_alerts:
        add("alert-circle-outline", "warning", "Official warnings can't be loaded right now")
    if storm and storm["nearest"] is not None and storm["nearest"] <= 60:
        text = f"Lightning {round(storm['nearest'])} mi {storm['compass']}"
        add("flash-alert", "serious" if storm["nearest"] <= 10 else "warning", text + (f", {storm['trend']}" if storm["trend"] else ""))

    if model_age > 6 * 3600:
        add("cloud-alert", "warning", f"This forecast is {round(model_age / 3600)} hours old")
    kind = "Snow" if temp is not None and temp <= 34 else "Rain"
    wet = [q for q in rain if q["in_h"] >= 0.01]
    if raining:
        dry = next((q for q in rain if q["in_h"] < 0.01), None)
        add("weather-pouring", "info", f"{kind} now, " + (
            f"easing around {clock(dry['t'], True)}" if dry else "likely to last 3 hours or more"))
    elif wet:
        add("weather-rainy", "info", f"{kind} possible around {clock(wet[0]['t'], True)}")
    elif likely := [h for h in next12 if h["chance"] >= 40]:
        snow = likely[0]["temp"] <= 34
        add("weather-snowy" if snow else "weather-rainy", "info",
            f"{'Snow' if snow else 'Rain'} chance {max(h['chance'] for h in likely)}%, from {clock(likely[0]['t'], False)}")
    if not hail and (h := next((h for h in next12 if h["cond"] == "hail"), None)):
        add("weather-hail", "warning", f"Hail possible from {clock(h['t'], False)}")
    if h := next((h for h in next12 if h["cape"] >= 800 and h["chance"] >= 25), None):
        add("weather-lightning", "warning", f"Thunderstorms possible from {clock(h['t'], False)}")
    gusts = [h for h in next12 if h["gust"] is not None]
    if gusts and (h := max(gusts, key=lambda h: h["gust"]))["gust"] >= 30:
        add("weather-windy", "serious" if h["gust"] >= 55 else "warning", f"Gusts to {h['gust']} mph around {clock(h['t'], False)}")
    if fire and fire["level"]:
        now = FIRE_LEVELS.index(fire["level"])
        ahead = next((h for h in fire["hours"][:12] if h["level"] >= 2 and h["level"] > now), None)
        if now >= 2:
            add("fire-alert", "serious" if now >= 3 else "warning", f"{_FIRE_WORDS[fire['level']]} fire danger" + (", Red Flag Warning" if fire["warning"] else ""))
        elif ahead:
            add("fire-alert", "serious" if ahead["level"] >= 3 else "warning", f"{_FIRE_WORDS[FIRE_LEVELS[ahead['level']]]} fire danger from {clock(ahead['t'], False)}")
    if temp is not None and temp > 34 and (h := next((h for h in next12 if h["temp"] <= 32), None)):
        add("snowflake-alert", "info", f"Below freezing by {clock(h['t'], False)}")
    if temp is not None and len(hours) > 3 and temp - hours[2]["temp"] >= 12:
        add("thermometer-chevron-down", "info", f"Dropping {round(temp - hours[2]['temp'])}° in the next 3 hours")
    if pressure_3h is not None and pressure_3h <= -0.06:
        add("gauge-low", "info", "Pressure falling fast")
    return out
