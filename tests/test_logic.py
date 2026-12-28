"""Tests for the forecast maths. Run with: pytest"""

import importlib.util
import math
from pathlib import Path
import random

spec = importlib.util.spec_from_file_location("logic", Path(__file__).parents[1] / "custom_components/backyard_weather/logic.py")
logic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(logic)


def run(rho, offset, hours=500):
    random.seed(1)
    err, prev, t0 = {v: 0.0 for v in logic.VARIABLES}, None, 1798400400
    base = lambda t: 45 + 12 * math.cos(t / 86400 * 2 * math.pi)
    for h in range(hours):
        err = {v: rho * x + random.gauss(0, 3 * math.sqrt(1 - rho * rho)) for v, x in err.items()}
        ts = t0 + h * 3600
        times = [ts + 3600 * i for i in range(-2, 20)]
        hourly = {"time": times, "temp": [base(t) for t in times], "dew": [20.0] * 22, "wind": [8.0] * 22}
        obs = {"temp": base(ts) + err["temp"] + offset, "dew": 20 + err["dew"], "wind": 8 + err["wind"]}
        prev = logic.learn(prev, hourly, obs, ts)
    return prev["stats"]["temp"]


def test_learning_helps_when_the_error_lasts():
    s = run(0.88, 2.0)
    assert s[0]["cor"] < 0.5 * s[0]["raw"]
    assert s[2]["cor"] < 0.7 * s[2]["raw"]


def test_learning_backs_off_when_the_error_is_noise():
    s = run(0.0, 0.0)
    assert s[2]["k"] < 0.2
    assert s[2]["cor"] < 1.03 * s[2]["raw"]


def test_short_term_fades_to_the_models():
    t = [i * 3600 for i in range(40)]
    hourly = {"time": t, "temp": [50.0] * 40, "dew": [30.0] * 40, "wind": [10.0] * 40}
    rows = logic.short_term(hourly, None, {"temp": 56, "dew": None, "wind": 10}, False, 3600 * 2 + 600)
    assert rows[0]["t"] == 3 * 3600 and len(rows) == 24
    assert 54.5 < rows[0]["temp"] < 56 and abs(rows[-1]["temp"] - 50) < 0.2
    assert all(a["temp"] >= b["temp"] for a, b in zip(rows, rows[1:], strict=False))


def test_example_in_the_docs():
    """The numbers in docs/algorithms.md and its chart."""
    models = {"nbm": 2, "ecmwf": 1, "best_match": 1}
    now, later = (54, 48, 44), (47, 44, 42)
    block = {"time": [0, 3600, 7200, 10800]}
    for i, name in enumerate(models):
        block[f"temperature_2m_{name}"] = [now[i], now[i], later[i], later[i]]
        block[f"dew_point_2m_{name}"], block[f"wind_speed_10m_{name}"] = [20] * 4, [10] * 4
    hourly = logic.blend_models({"hourly": block, "daily": {"time": []}}, models)["hourly"]
    assert hourly["temp"] == [50, 50, 45, 45]
    last = logic.short_term(hourly, None, {"temp": 54, "dew": 20, "wind": 10}, False, 0)[-1]
    assert last["raw"] == 45 and last["temp"] == 47.2
    # Wind chill from the tuned numbers
    assert last["feels"] == logic.feels_like(last["temp"], last["hum"], 10) < last["temp"]
    share = [round(min(1, math.exp(-(m - 7.5) / 30)), 2) for m in (15, 30, 60)]
    assert share == [0.78, 0.47, 0.17]


def test_blend_handles_missing_models():
    block = {"time": [0], "temperature_2m_a": [40.0], "temperature_2m_b": [None]}
    day = {"time": [0], "temperature_2m_max_a": [50], "temperature_2m_min_a": [30], "temperature_2m_max_b": [60], "temperature_2m_min_b": [None]}
    out = logic.blend_models({"hourly": block, "daily": day}, {"a": 2, "b": 1})
    assert out["hourly"]["temp"] == [40.0]
    assert out["daily"][0]["hi"] == 53 and out["daily"][0]["hi_range"] == [50, 60]


def test_hail():
    def alert(event, text="", **params):
        return logic.hail_in_alert({"event": event, "description": text, "parameters": params})

    svr = "Severe Thunderstorm Warning"
    assert alert(svr, maxHailSize=["1.75"], hailThreat=["OBSERVED"]) == {"hail": True, "hail_in": 1.75, "hail_seen": True}
    assert alert(svr, maxHailSize=["Up to .75"])["hail_in"] == 0.75
    assert not alert(svr, "hail", maxHailSize=["0.00"])["hail"]
    assert alert("Special Weather Statement", "Pea size hail.")["hail"]
    assert not alert("Severe Thunderstorm Watch", "hail possible")["hail"]
    assert logic.hail_size(1.75) == "1.75 inch (golf ball size)"


def test_lightning():
    now = 100000
    strikes = [{"mi": 20 - i, "b": 270, "t": now - 1500 + i * 140} for i in range(11)]
    s = logic.summarize_strikes(strikes, now, now - 100)
    assert s["nearest"] == 10 and s["compass"] == "W" and s["trend"] == "getting closer"
    assert s["clear_at"] == now - 100 + 1800
    assert logic.summarize_strikes(strikes, now + 4000)["nearest"] is None
    assert logic.bearing(40, -100, 41, -100) == 0 and logic.bearing(40, -100, 40, -99) in (89, 90)


def test_rain_starts_from_the_gauge():
    m15 = {"time": [900 * i for i in range(1, 15)], "precipitation": [0.0] * 14}
    q = logic.rain_next(m15, 0.4, 0)
    assert len(q) == 12 and q[0]["in_h"] > 0.3 and q[-1]["in_h"] < 0.02


def test_fire_index():
    assert 50 <= logic.fire_index(70, 12, 20) <= 58  # an ordinary Red Flag day
    assert logic.fire_index(45, 25, 50) == 100
    assert logic.fire_index(50, 95, 5) < 5
    assert logic.fire_index(70, 0, 30) == 100


def fire(**k):
    n = k.pop("n", 50)
    times = [3600 * i for i in range(n)]
    hourly = {"time": times, "temp": [70.0] * n, "dew": [15.0] * n, "wind": [20.0] * n, "gust": [35.0] * n, "qpf": [0] * n, "chance": [0] * n}
    hourly.update(k.pop("hourly", {}))
    args = {"raining": False, "rain": [], "snow_in": 0, "warnings": [], "ts": 3600.0, "day_of": lambda t: int(t // 86400)}
    return logic.fire_outlook(hourly, [], {"temp": 70, "dew": 15, "wind": 2}, 5, 12, **{**args, **k})


def test_fire_levels():
    # A sheltered station must not hide the wind
    assert fire()["level"] == "very_high"
    assert len(fire()["hours"]) == 48
    assert fire(raining=True)["level"] == "low"
    assert fire(snow_in=3)["level"] == "low"
    wet = fire(rain=[[3000, 0.3]], hourly={"gust": [20.0] * 50, "wind": [30.0] * 50})
    assert wet["level"] == "moderate" and wet["hours"][5]["level"] == 1 and wet["hours"][30]["level"] >= 3
    # Red Flag weather dries things out sooner
    wet = fire(rain=[[3000, 0.3]])
    assert wet["hours"][5]["level"] == 1 and wet["hours"][14]["level"] == 3
    assert fire(rain=[[3000, 0.3]], warnings=[{"onset": 0, "ends": 9000}])["level"] == "very_high"
    calm = {"wind": [2.0] * 50, "gust": [5.0] * 50}
    assert fire(hourly=calm)["level"] == "moderate"
    rain = fire(hourly={"qpf": [0] * 10 + [0.2] + [0] * 39, "chance": [80] * 50})["hours"]
    assert rain[5]["level"] == 3 and rain[12]["level"] == 1 and rain[40]["level"] == 3


def test_dry_days():
    assert logic.dry_days([0, 0.5, None, 0.05, 0]) == 3
    assert logic.dry_days([0.0] * 5) == 5


def test_fire_week():
    week = fire(n=182)["days"]
    assert len(week) == 7 and all(d["level"] == 3 for d in week)
    # Snow that the models melt after three days
    snow = [4.0] * 72 + [0.0] * 110
    levels = [d["level"] for d in fire(n=182, snow_in=4, hourly={"snow_in": snow})["days"]]
    assert levels[:3] == [0, 0, 0] and levels[3:] == [3] * 4
    # An official warning counts for today
    calm = {"wind": [2.0] * 182, "gust": [5.0] * 182}
    today = [{"onset": 0, "ends": 40000}]
    tomorrow = [{"onset": 86400 + 36000, "ends": 86400 + 60000}]
    assert [d["level"] for d in fire(n=182, hourly=calm, warnings=today)["days"]][:3] == [3, 1, 1]
    later = fire(n=182, hourly=calm, warnings=tomorrow)
    assert later["level"] == "moderate" and [d["level"] for d in later["days"]][:3] == [1, 3, 1]
    assert fire(hourly=calm, warnings=[{"onset": 0, "ends": 3000}])["level"] == "moderate", "an ended warning must not count"


def reply(**hourly):
    base = {"time": [0, 3600, 7200], "temperature_2m_best_match": [50.0, 51.0, 52.0]}
    return {"hourly": {**base, **hourly}, "daily": {"time": []}, "hourly_units": {"snow_depth_ncep_nbm_conus": "undefined", "snow_depth_best_match": "ft"}}


def test_snow_depth_uses_the_unit_of_its_own_model():
    models = {"ncep_nbm_conus": 2, "best_match": 1}
    out = logic.blend_models(reply(snow_depth_ncep_nbm_conus=[None] * 3, snow_depth_best_match=[0.05, 0.1, 0.5]), models)
    assert out["hourly"]["snow_in"] == [0.6, 1.2, 6.0]
    unknown = reply(snow_depth_best_match=[0.05, 0.1, 0.5])
    unknown["hourly_units"] = {}
    assert logic.blend_models(unknown, models)["hourly"]["snow_in"] == []


def test_rain_and_gusts_belong_to_the_hour_they_fall_in():
    # Open-Meteo stamps them with the end of the hour
    out = logic.blend_models(reply(precipitation_probability_best_match=[0, 80, 0], wind_gusts_10m_best_match=[5, 40, 5]), {"best_match": 1})
    assert out["hourly"]["chance"] == [80, 0, None] and out["hourly"]["gust"] == [40, 5, None]


def test_rain_tracking():
    noon, hour = 1_000_000, 3600
    rain = {}
    logic.track_rain(rain, 0.2, "mon", noon)
    logic.track_rain(rain, 0.5, "mon", noon + hour)
    assert rain["days"] == {"mon": 0.5}
    logic.track_rain(rain, 0.5, "mon", noon + 11 * hour)
    # Home Assistant's midnight comes before the station's
    logic.track_rain(rain, 0.5, "tue", noon + 12 * hour)
    assert rain["days"] == {"mon": 0.5, "tue": 0}
    logic.track_rain(rain, 0.0, "tue", noon + 12 * hour + 60)
    logic.track_rain(rain, 0.1, "tue", noon + 14 * hour)
    assert rain["days"] == {"mon": 0.5, "tue": 0.1}
    assert sum(q for _, q in rain["log"]) == 0.6
    logic.track_rain(rain, 0.1, "tue", noon + 30 * hour)
    assert sum(q for _, q in rain["log"]) == 0.1, "only the last 24 hours"
    # Away for days
    logic.track_rain(rain, 0.3, "fri", noon + 90 * hour)
    assert rain["days"]["fri"] == 0.3
    assert logic.ground_wet([[0, 0.2]], 6 * hour) == "rain" and logic.ground_wet([[0, 0.2]], 18 * hour) == "damp" and logic.ground_wet([[0, 0.2]], 25 * hour) is None


def test_stay_inside_outlives_the_list_of_strikes():
    now = 100000
    s = logic.summarize_strikes([{"mi": 30, "b": 90, "t": now - 60}], now, now - 1200)
    assert s["clear_at"] == now + 600
    assert logic.summarize_strikes([], now, now - 1200)["clear_at"] == now + 600
    assert logic.summarize_strikes([], now, now - 1801)["clear_at"] is None


def warn(key, size, event="Severe Thunderstorm Warning", ends=5000, seen=False):
    return {"key": key, "hail_in": size, "event": event, "ends": ends, "hail_seen": seen}


def test_each_warning_alerts_once_per_phone():
    sent = {}
    a, b = warn("A", 1.5), warn("B", 1.0)
    assert logic.alerts_due([a], sent, "p") == [a]
    logic.mark_sent([a], sent, "p", 0)
    assert logic.alerts_due([a], sent, "p") == []
    assert logic.alerts_due([a], sent, "other") == [a], "a phone that was missed still needs it"
    assert logic.alerts_due([a, b], sent, "p") == [b], "a second storm with smaller hail counts"
    bigger = warn("A", 1.75)
    assert logic.alerts_due([bigger], sent, "p") == [bigger]
    assert logic.forget_ended(sent, [], 6000) == sent and logic.forget_ended(sent, [], 9000) == {}
    # Without a size it still alerts once
    c = warn("C", 0)
    assert logic.alerts_due([c], sent, "p") == [c]
    logic.mark_sent([c], sent, "p", 0)
    assert logic.alerts_due([c], sent, "p") == []


def test_updates_keep_a_warnings_name():
    def key(vtec=None, **p):
        return logic.alert_key({"parameters": {"VTEC": [vtec]} if vtec else {}, **p})

    assert key("/O.NEW.KXYZ.SV.W.0042.260601T2000Z-260601T2045Z/") == key("/O.CON.KXYZ.SV.W.0042.000000T0000Z-260601T2045Z/")
    assert key("/O.NEW.KXYZ.SV.W.0043.260601T2000Z-260601T2045Z/") != key("/O.NEW.KXYZ.SV.W.0042.260601T2000Z-260601T2045Z/")
    first = key(id="one", references=[])
    chain = [{"identifier": "two", "sent": "2026-06-01T20:10:00-00:00"}, {"identifier": "one", "sent": "2026-06-01T20:00:00-00:00"}]
    assert first == key(id="three", references=chain) == "one"


def test_a_tornado_comes_first():
    clock = lambda ts, minutes: "3 PM"
    title, text = logic.alert_text([warn("A", 1.75), warn("B", 1.0, "Tornado Warning")], clock)
    assert title.startswith("TORNADO") and text.startswith("Take shelter now") and "cars" not in text
    title, text = logic.alert_text([warn("A", 1.75, seen=True)], clock)
    assert title.startswith("Hail") and "1.75 inch (golf ball size) hail has been seen, until 3 PM" in text


def test_the_page_says_when_it_does_not_know():
    clock = lambda ts, minutes: "3 PM"
    texts = [i["text"] for i in logic.headlines([], [], False, 50, None, None, None, None, clock, no_alerts=True, model_age=9 * 3600)]
    assert texts == ["Official warnings can't be loaded right now", "This forecast is 9 hours old"]
