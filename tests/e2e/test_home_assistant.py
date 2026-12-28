"""The integration in a real Home Assistant."""

import datetime
import time


def warning(size, basis="RADAR INDICATED", event="Severe Thunderstorm Warning"):
    return {"event": event, "description": "Hail.", "parameters": {"maxHailSize": [size], "hailThreat": [basis]}}


def show(ha, *alerts):
    ha.feeds.alerts = list(alerts)
    ha.press("refresh")


def hail(ha, state, size=None):
    def check():
        s = ha.state("binary_sensor.wx_hail_warning")
        return s["state"] == state and (size is None or s["attributes"]["size"] == size)

    ha.wait(check)


def test_station_and_forecast(ha):
    assert ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "57.4")
    for key in ("humidity", "pressure", "wind_speed", "wind_gust", "max_gust", "wind_dir", "rain_rate", "rain_today", "rain_month", "rain_year", "solar", "uv", "dew_point", "feels_like"):
        assert ha.state(f"sensor.wx_{key}")["state"] not in (None, "unavailable", "unknown"), key
    # The daily top gust must not be mistaken for the gust
    assert ha.state("sensor.wx_wind_gust")["state"] == "9.0"
    assert len(ha.state("sensor.wx_short_term")["attributes"]["hourly"]) == 24
    assert len(ha.state("sensor.wx_model")["attributes"]["daily"]) == 10
    assert ha.wait(lambda: ha.state("sensor.wx_air_quality")["state"] == "62")
    for kind, least in (("hourly", 24), ("daily", 10)):
        reply = ha.post("/api/services/weather/get_forecasts?return_response", {"entity_id": "weather.backyard", "type": kind})
        assert len(reply["service_response"]["weather.backyard"]["forecast"]) == least


def test_fire_danger_covers_a_week(ha):
    a = ha.wait(lambda: (x := ha.state("sensor.wx_fire_danger")["attributes"]).get("days") and x)
    assert len(a["days"]) == 7 and len(a["hours"]) == 48
    assert ha.state("sensor.wx_fire_danger")["state"] in ("low", "moderate")
    show(ha, {"event": "Red Flag Warning"})
    ha.wait(lambda: ha.state("sensor.wx_fire_danger")["state"] == "very_high")


def test_new_gateway_takes_over(ha):
    ha.stop()
    ha.start()
    # Readings, learning and the forecast survive a restart
    assert ha.wait(lambda: ha.state("sensor.wx_short_term")["attributes"].get("hourly"))
    ha.station("GW3000A", 44.0)
    ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "44.0")
    start = time.time()
    ha.station("GW3000A", 46.0)
    ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "46.0", 5)
    assert time.time() - start < 5


def test_hail_alerts_reach_the_phone(ha):
    ha.post("/api/mobile_app/registrations", {
        "device_id": "d", "app_id": "a", "app_name": "a", "app_version": "1", "device_name": "Test Phone", "manufacturer": "m", "model": "m", "os_name": "o",
        "os_version": "1", "supports_encryption": False, "app_data": {"push_token": "made-up", "push_url": ha.feeds.url + "/push"},
    })
    ha.wait(lambda: any("mobile_app_test_phone" in d["services"] for d in ha.get("/api/services") if d["domain"] == "notify"))
    ha.options("phones", {"phones": ["mobile_app_test_phone"]})
    ha.wait(lambda: ha.state("button.wx_test_alert")["state"] not in (None, "unavailable"))
    pushes = ha.feeds.pushes
    ha.press("test_alert")
    ha.wait(lambda: len(pushes) == 1)

    show(ha, warning("1.00"))
    hail(ha, "on", 1.0)
    ha.wait(lambda: len(pushes) == 2)
    assert "1 inch (quarter size)" in pushes[1]["message"]
    show(ha, warning("1.00"))
    time.sleep(2)
    assert len(pushes) == 2, "the same warning must alert once"
    show(ha, warning("1.75", "OBSERVED"))
    ha.wait(lambda: len(pushes) == 3)
    assert "golf ball" in pushes[2]["message"] and "seen" in pushes[2]["message"]

    ha.feeds.fail = True
    ha.press("refresh")
    time.sleep(2)
    hail(ha, "on", 1.75)
    ha.feeds.fail = False
    show(ha)
    hail(ha, "off")

    show(ha, {**warning("1.00", event="Tornado Warning"), "id": "next"})
    ha.wait(lambda: len(pushes) == 4)
    assert pushes[3]["title"].startswith("TORNADO WARNING")
    show(ha)
    hail(ha, "off")

    show(ha, {"event": "Severe Thunderstorm Watch", "description": "Hail possible."})
    time.sleep(2)
    hail(ha, "off")
    ha.post("/api/services/switch/turn_off", {"entity_id": "switch.wx_hail_alerts"})
    show(ha, {**warning("2.75"), "id": "last"})
    hail(ha, "on", 2.75)
    time.sleep(1)
    assert len(pushes) == 4, "the switch must stop alerts"
    ha.post("/api/services/switch/turn_on", {"entity_id": "switch.wx_hail_alerts"})
    show(ha)
    hail(ha, "off")


def test_lightning(ha):
    now = datetime.datetime.now(datetime.UTC)
    for i in range(5):
        ha.post(f"/api/states/geo_location.strike_{i}", {"state": str(12 - i), "attributes": {
            "source": "blitzortung", "latitude": 40.0, "longitude": -100.2, "unit_of_measurement": "mi",
            "publication_date": (now - datetime.timedelta(seconds=30 * i)).isoformat(),
        }})
    ha.wait(lambda: ha.state("sensor.wx_lightning")["state"] == "8.0")
    assert ha.state("sensor.wx_lightning")["attributes"]["compass"] == "W"
    assert ha.state("sensor.wx_lightning")["attributes"]["clear_at"]
    assert ha.state("binary_sensor.wx_thunderstorm_near")["state"] == "on"
    ha.wait(lambda: ha.state("weather.backyard")["attributes"]["summary"].startswith("Lightning 8 mi W"))
    for i in range(5):
        ha.call("DELETE", f"/api/states/geo_location.strike_{i}")


def test_location_stays_out_of_log_and_diagnostics(ha):
    ha.feeds.fail = True
    ha.press("refresh")
    time.sleep(2)
    lines = [x for x in ha.log.read_text().splitlines() if "backyard_weather" in x]
    assert any("Could not download" in x for x in lines)
    assert not [x for x in lines if "latitude" in x or "point=" in x]
    text = str(ha.get(f"/api/diagnostics/config_entry/{ha.entry_id}")["data"])
    assert "-100.0" not in text and "test_phone" not in text


def test_saves_while_readings_keep_coming(ha):
    path = ha.folder / ".storage/backyard_weather"
    before = path.stat().st_mtime if path.exists() else 0
    end = time.time() + 80
    while time.time() < end and (not path.exists() or path.stat().st_mtime == before):
        ha.station("GW3000A", 46.0, uv=int(time.time()) % 9)
        time.sleep(3)
    assert path.stat().st_mtime > before


def test_an_unsuitable_sensor_does_no_harm(ha):
    ha.options("sensors", {"rain_rate": "sensor.gw3000a_outdoor_humidity"})
    ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "46.0")
    assert ha.state("sensor.wx_rain_rate")["state"] == "unavailable"
    ha.options("sensors", {})
    ha.wait(lambda: ha.state("sensor.wx_rain_rate")["state"] == "0.0")


def test_settings_reload_and_no_errors(ha):
    ha.options("overview", {"overview": True})
    ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "46.0")
    ha.post(f"/api/config/config_entries/entry/{ha.entry_id}/reload")
    ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "46.0")
    bad = [x for x in ha.log.read_text().splitlines() if " ERROR " in x and "backyard_weather" in x]
    assert not bad, bad
