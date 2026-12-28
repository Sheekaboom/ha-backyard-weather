"""Starts a real Home Assistant with the integration and stand-in feeds."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from feeds import Feeds
import pytest

ROOT = Path(__file__).parents[2]
CONFIG = """
homeassistant:
  name: Test home
  latitude: 40.0
  longitude: -100.0
  unit_system: us_customary
  time_zone: UTC
  country: US
http:
api:
websocket_api:
config:
recorder:
history:
sun:
repairs:
diagnostics:
mobile_app:
frontend:
"""


class HomeAssistant:
    """Talks to the running Home Assistant."""

    def __init__(self, folder: Path, feeds: Feeds) -> None:
        """Prepare the configuration."""
        self.folder, self.feeds = folder, feeds
        # Another port would bring up a dialog that covers the page
        self.url = "http://127.0.0.1:8123"
        self.log = folder / "output.txt"
        self.token = self.refresh = self.hook = self.entry_id = None
        (folder / "configuration.yaml").write_text(CONFIG)
        code = folder / "custom_components/backyard_weather"
        shutil.copytree(ROOT / "custom_components/backyard_weather", code, ignore=shutil.ignore_patterns("__pycache__"))
        const = code / "const.py"
        text, n = re.subn(r"https://(api\.open-meteo\.com|air-quality-api\.open-meteo\.com|api\.weather\.gov)", feeds.url + r"/\1", const.read_text())
        assert n == 3, "the feed addresses moved, so tests would reach the real services"
        const.write_text(text)

    def start(self) -> None:
        """Start and wait until it answers."""
        out = self.log.open("a")
        self.process = subprocess.Popen([sys.executable, "-m", "homeassistant", "-c", str(self.folder)], stdout=out, stderr=out, cwd=self.folder)
        for _ in range(240):
            assert self.process.poll() is None, self.log.read_text()[-4000:]
            try:
                urllib.request.urlopen(self.url, timeout=2)
                break
            except OSError:
                time.sleep(1)
        else:
            pytest.fail("Home Assistant did not start")
        if self.refresh:
            self.login()
        self.wait(lambda: self.get("/api/config")["state"] == "RUNNING" if self.token else True, 60)

    def stop(self) -> None:
        """Stop cleanly, so that everything is saved."""
        self.process.terminate()
        self.process.wait(60)

    def call(self, method: str, path: str, body=None, form: bool = False):
        """Make a request."""
        data, headers = None, {}
        if body is not None:
            data = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        with urllib.request.urlopen(urllib.request.Request(self.url + path, data, headers, method=method), timeout=30) as r:
            text = r.read().decode()
        try:
            return json.loads(text)
        except ValueError:
            return text

    def get(self, path: str):
        """Get something."""
        return self.call("GET", path)

    def post(self, path: str, body=None, form: bool = False):
        """Post something."""
        return self.call("POST", path, {} if body is None else body, form)

    def login(self) -> None:
        """Get an access token."""
        self.token = None
        grant = {"grant_type": "refresh_token", "refresh_token": self.refresh, "client_id": self.url + "/"}
        self.token = self.post("/auth/token", grant, form=True)["access_token"]

    def onboard(self) -> None:
        """Make the first user."""
        client = self.url + "/"
        code = self.post("/api/onboarding/users", {"client_id": client, "name": "Test", "username": "test", "password": "made-up-for-tests", "language": "en"})["auth_code"]
        self.tokens = self.post("/auth/token", {"grant_type": "authorization_code", "code": code, "client_id": client}, form=True)
        self.token, self.refresh = self.tokens["access_token"], self.tokens["refresh_token"]
        self.post("/api/onboarding/core_config")
        self.post("/api/onboarding/analytics")
        self.post("/api/onboarding/integration", {"client_id": client, "redirect_uri": client})

    def state(self, entity_id: str) -> dict:
        """Return an entity's state, or an empty one."""
        try:
            return self.get(f"/api/states/{entity_id}")
        except urllib.error.HTTPError:
            return {"state": None, "attributes": {}}

    def wait(self, check, seconds: float = 15):
        """Wait until check returns something true, and return it."""
        end = time.time() + seconds
        while True:
            if value := check():
                return value
            assert time.time() < end, f"timed out; log ends with:\n{self.log.read_text()[-3000:]}"
            time.sleep(0.2)

    def press(self, name: str) -> None:
        """Press one of the integration's buttons."""
        self.post("/api/services/button/press", {"entity_id": f"button.wx_{name}"})

    def options(self, step: str, answer: dict) -> dict:
        """Go through the settings."""
        flow = self.post("/api/config/config_entries/options/flow", {"handler": self.entry_id})
        assert flow["type"] == "menu", flow
        flow = self.post(f"/api/config/config_entries/options/flow/{flow['flow_id']}", {"next_step_id": step})
        result = self.post(f"/api/config/config_entries/options/flow/{flow['flow_id']}", answer)
        assert result["type"] == "create_entry", result
        return flow

    def station(self, model: str, temp: float, **extra) -> None:
        """Send a reading the way a gateway does."""
        self.post(self.hook, {
            "PASSKEY": model, "stationtype": f"{model}_V3", "runtime": 1, "dateutc": time.strftime("%Y-%m-%d+%H:%M:%S", time.gmtime()), "freq": "915M", "model": model,
            "tempinf": 70, "humidityin": 30, "baromrelin": 29.92, "baromabsin": 29.92, "tempf": temp, "humidity": 40, "winddir": 285, "windspeedmph": 5,
            "windgustmph": 9, "maxdailygust": 38, "solarradiation": 412, "uv": 2, "rrain_piezo": 0, "erain_piezo": 0.02, "drain_piezo": 0.02,
            "mrain_piezo": 0.71, "yrain_piezo": 13.4, **extra,
        }, form=True)


@pytest.fixture(scope="session")
def ha(tmp_path_factory):
    """Return a Home Assistant with a station and the page set up."""
    feeds = Feeds()
    home = HomeAssistant(tmp_path_factory.mktemp("ha"), feeds)
    home.start()
    try:
        home.onboard()
        flow = home.post("/api/config/config_entries/flow", {"handler": "ecowitt"})
        flow = home.post(f"/api/config/config_entries/flow/{flow['flow_id']}")
        home.hook = flow["description_placeholders"]["path"]
        flow = home.post("/api/config/config_entries/flow", {"handler": "backyard_weather"})
        assert {f["name"] for f in flow["data_schema"]} == {"phones", "companions", "overview"}
        done = home.post(f"/api/config/config_entries/flow/{flow['flow_id']}", {"phones": [], "companions": False, "overview": True})
        assert done["type"] == "create_entry", done
        home.entry_id = done["result"]["entry_id"]
        home.station("GW2000A", 57.4)
        home.wait(lambda: home.state("sensor.wx_short_term")["attributes"].get("hourly"))
        yield home
    finally:
        home.stop()
        if keep := os.environ.get("KEEP_LOG"):
            shutil.copy(home.log, keep)


@pytest.fixture(autouse=True)
def calm(ha):
    """Start and end each test without alerts or failures."""
    ha.feeds.alerts, ha.feeds.fail = [], False
    yield
    ha.feeds.alerts, ha.feeds.fail = [], False
