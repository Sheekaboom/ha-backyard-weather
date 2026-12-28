"""The part that alerts phones, with a pretend Home Assistant around it."""

import asyncio
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))

pytest.importorskip("homeassistant")
from custom_components.backyard_weather import hub as module  # noqa: E402
from custom_components.backyard_weather.hub import Hub  # noqa: E402


@pytest.fixture
def hub(monkeypatch):
    calls, notes = [], []

    async def call(domain, service, data, blocking):
        calls.append((service, data["title"], data["message"]))
        if service in broken:
            raise RuntimeError("not there yet")

    async def update(*args):
        return None

    broken = set()
    monkeypatch.setattr(module, "Store", lambda *a: None)
    monkeypatch.setattr(module, "async_get_clientsession", lambda hass: None)
    monkeypatch.setattr(module.persistent_notification, "async_create", lambda hass, message, title, tag: notes.append(title))
    monkeypatch.setattr(module.persistent_notification, "async_dismiss", lambda hass, tag: notes.append("gone"))
    hass = SimpleNamespace(services=SimpleNamespace(async_call=call), config=SimpleNamespace(latitude=40.0, longitude=-100.0))
    h = Hub(hass, SimpleNamespace(options={"phones": ["one", "two"]}))
    h.calls, h.notes, h.broken = calls, notes, broken
    h._update_short = lambda: None
    return h


def poll(hub, *alerts, ok=True):
    async def get(*args):
        return {"features": [{"properties": a} for a in alerts]} if ok else None

    hub._get = get
    asyncio.run(hub.async_update_alerts())


def alert(number, size, event="Severe Thunderstorm Warning", minutes=40):
    ends = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + minutes * 60))
    return {"id": f"x{number}{size}", "status": "Actual", "messageType": "Update", "event": event, "severity": "Severe", "onset": None, "effective": None, "ends": None, "expires": ends,
            "description": "", "instruction": "", "references": [], "parameters": {"maxHailSize": [size], "VTEC": [f"/O.CON.KXYZ.SV.W.{number}.000000T0000Z-000000T0000Z/"]}}


def test_a_phone_that_was_not_ready_is_tried_again(hub):
    hub.broken.add("two")
    poll(hub, alert("0001", "1.50"))
    poll(hub, alert("0001", "1.50"))
    assert [c[0] for c in hub.calls] == ["one", "two", "two"]
    hub.broken.clear()
    poll(hub, alert("0001", "1.50"))
    poll(hub, alert("0001", "1.50"))
    assert [c[0] for c in hub.calls] == ["one", "two", "two", "two"]


def test_a_retry_works_while_the_feed_is_down(hub):
    hub.broken.add("two")
    poll(hub, alert("0001", "1.50"))
    hub.broken.clear()
    poll(hub, ok=False)
    assert hub.calls[-1][0] == "two" and len(hub.calls) == 3


def test_the_next_storm_alerts_even_with_smaller_hail(hub):
    poll(hub, alert("0001", "1.50"))
    poll(hub, alert("0002", "1.00"))
    assert len(hub.calls) == 4
    assert hub.hail["size"] == 1.0


def test_a_broken_page_does_not_hold_up_the_alert(hub):
    def fail():
        raise RuntimeError

    hub._update_short = fail
    with pytest.raises(RuntimeError):
        poll(hub, alert("0001", "1.50"))
    assert len(hub.calls) == 2


def test_silence_is_not_all_clear(hub):
    poll(hub, alert("0001", "1.50"))
    poll(hub, ok=False)
    assert not hub.no_alerts
    hub._alerts_at -= 700
    poll(hub, ok=False)
    assert hub.no_alerts and hub.hail, "a warning in force stays"
    hub.alerts[0]["ends"] = time.time() - 1
    poll(hub, ok=False)
    assert hub.hail is None and hub.alerts == [] and hub.notes[-1] == "gone"
    poll(hub)
    assert not hub.no_alerts


def test_units():
    assert Hub._to_us(25.4, "mm/h", "in/h") == pytest.approx(1)
    assert Hub._to_us(10, "°C", "°F") == 50
    assert Hub._to_us(40, "%", "in/h") is None and Hub._to_us(40, "%", "°F") is None
