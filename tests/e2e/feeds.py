"""Stand-ins for the weather services and the phone push service."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import threading
import time
from urllib.parse import parse_qs, urlparse


class Feeds:
    """Serves made-up weather. Tests change alerts, fail and swap values."""

    def __init__(self) -> None:
        """Start serving on a free port."""
        self.alerts: list[dict] = []
        self.fail = False
        self.pushes: list[dict] = []
        self.asked: list[str] = []
        feeds = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def _send(self, body, status=200, kind="application/json") -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self) -> None:
                feeds.pushes.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self._send({"rateLimits": {"successful": 1, "errors": 0, "maximum": 150, "resetsAt": "2099-01-01T00:00:00Z"}}, 201)

            def do_GET(self) -> None:
                url = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                feeds.asked.append(self.path)
                if feeds.fail:
                    self._send({"error": True}, 500)
                elif "air-quality" in url.path:
                    self._send({"current": {"us_aqi": 62, "pm2_5": 14.2, "pm10": 20, "ozone": 80}})
                elif "/alerts/" in url.path:
                    self._send({"features": [{"properties": feeds.alert(a)} for a in feeds.alerts]}, kind="application/geo+json")
                elif "past_days" in q:
                    self._send(feeds.ground())
                elif "minutely_15" in q:
                    t = int(time.time() // 900 * 900)
                    self._send({"minutely_15": {"time": [t + 900 * i for i in range(20)], "precipitation": [0] * 20}})
                else:
                    self._send(feeds.models(q))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @staticmethod
    def alert(extra: dict) -> dict:
        """Fill in a National Weather Service alert."""
        ends = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 2400))
        return {"status": "Actual", "messageType": "Alert", "severity": "Severe", "expires": ends, "ends": None, "instruction": None, "description": "", **extra}

    @staticmethod
    def ground() -> dict:
        """Return a dry month without snow."""
        days = [time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400 * i)) for i in range(30, -1, -1)]
        return {"daily": {"time": days, "precipitation_sum": [0.0] * 31}, "current": {"snow_depth": 0.0}, "current_units": {"snow_depth": "ft"}}

    @staticmethod
    def models(q: dict) -> dict:
        """Return what Open-Meteo sends for several models."""
        now = int(time.time() // 3600 * 3600)
        times = [now + 3600 * i for i in range(-2, int(q["forecast_hours"]))]
        midnight = now // 86400 * 86400
        days = [midnight + 86400 * i for i in range(int(q["forecast_days"]))]
        hourly, daily = {"time": times}, {"time": days}
        units = {}
        values = {
            "temperature_2m": lambda t: 50 + 5 * math.sin(t / 14000), "dew_point_2m": lambda t: 20.0, "wind_speed_10m": lambda t: 10.0,
            "wind_gusts_10m": lambda t: 20.0, "wind_direction_10m": lambda t: 280, "precipitation_probability": lambda t: 5, "precipitation": lambda t: 0.0,
            "snowfall": lambda t: 0.0, "snow_depth": lambda t: 0.0, "cape": lambda t: 0.0, "weather_code": lambda t: 2, "is_day": lambda t: 1,
            "temperature_2m_max": lambda t: 55, "temperature_2m_min": lambda t: 30, "precipitation_probability_max": lambda t: 10,
            "precipitation_sum": lambda t: 0.0, "snowfall_sum": lambda t: 0.0, "wind_gusts_10m_max": lambda t: 25, "uv_index_max": lambda t: 3,
            "sunrise": lambda t: t + 25000, "sunset": lambda t: t + 60000,
        }
        for model in q["models"].split(","):
            for var in q["hourly"].split(","):
                # NOAA's blend has no dew point or weather code
                gone = model.startswith("ncep_nbm") and var in ("dew_point_2m", "weather_code", "is_day", "snow_depth")
                hourly[f"{var}_{model}"] = [None if gone else values[var](t) for t in times]
                units[f"{var}_{model}"] = "undefined" if gone else "ft" if var == "snow_depth" else ""
            for var in q["daily"].split(","):
                daily[f"{var}_{model}"] = [values[var](t) for t in days]
        return {"hourly": hourly, "daily": daily, "hourly_units": units}
