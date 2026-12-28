"""The pages in a real browser, on a wall screen and a phone."""

import json
import os
import re

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

CARDS = {"wx-now-card", "wx-hourly-card", "wx-daily-card", "wx-fire-card", "wx-radar-card"}
WALK = """(want) => {
  const out = [];
  const walk = (root) => root.querySelectorAll('*').forEach((e) => {
    const tag = e.tagName.toLowerCase();
    if (e.offsetWidth && (want === 'cards' ? tag.startsWith('wx-') : tag === 'hui-tile-card')) {
      const b = e.getBoundingClientRect(), card = e.shadowRoot?.querySelector('ha-card');
      out.push({tag, config: e._config, text: (e.shadowRoot || e).textContent, x: b.x, y: b.y, w: b.width, h: b.height, over: card ? card.scrollWidth - card.clientWidth : 0});
    }
    if (e.shadowRoot) walk(e.shadowRoot);
  });
  walk(document);
  return out;
}"""

STACKS = """() => {
  let page;
  const walk = (root) => root.querySelectorAll('*').forEach((e) => { if (e.localName === 'wx-page') page = e; if (e.shadowRoot) walk(e.shadowRoot); });
  walk(document);
  return [...page.shadowRoot.querySelectorAll('.cols .col')].map((col) => [...col.children].filter((b) => !b.hidden).map((b) => {
    const r = b.getBoundingClientRect(), drawn = b.firstChild.shadowRoot?.querySelector('ha-card') || b.firstChild;
    return {what: b.firstChild.localName, top: r.top, bottom: r.bottom, card: drawn.getBoundingClientRect().height};
  })).filter((col) => col.length);
}"""

# Only the page sees this. The real sensor stays on for 30 minutes after a strike in another test
PRETEND = """async (state) => {
  await customElements.whenDefined('wx-page');
  const proto = customElements.get('wx-page').prototype, set = Object.getOwnPropertyDescriptor(proto, 'hass').set, id = 'binary_sensor.wx_thunderstorm_near';
  Object.defineProperty(proto, 'hass', {set(h) { set.call(this, {...h, states: {...h.states, [id]: {...h.states[id], state}}}); }});
}"""


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox", "--disable-features=LocalNetworkAccessChecks"])
        yield b
        b.close()


@pytest.fixture(params=[(1500, 1000), (390, 844)], ids=["wall", "phone"])
def page(ha, browser, request):
    context = browser.new_context(viewport={"width": request.param[0], "height": request.param[1]})
    ha.login()
    tokens = {**ha.tokens, "access_token": ha.token, "hassUrl": ha.url, "clientId": ha.url + "/", "expires": 9999999999999}
    context.add_init_script(f"try {{ localStorage.setItem('hassTokens', {json.dumps(json.dumps(tokens))}) }} catch (e) {{}}")
    page = context.new_page()
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    yield page
    context.close()


def find(ha, page, want, check):
    return ha.wait(lambda: (found := page.evaluate(WALK, want)) and check(found) and found, 40)


def test_weather_page(ha, page):
    for gateway in ("GW2000A", "GW3000A"):
        ha.station(gateway, 46.0)
    ha.wait(lambda: ha.state("sensor.wx_temperature")["state"] == "46.0")
    page.goto(ha.url + "/backyard-weather/home")
    cards = find(ha, page, "cards", lambda c: CARDS <= {x["tag"] for x in c})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for card in cards:
        assert card["over"] <= 1, f"{card['tag']} is wider than its space"
        # Values that never made it into the page
        for word in ("undefined", "NaN", "[object"):
            assert word not in card["text"].split("}")[-1], f"{word} in {card['tag']}"
    text = {c["tag"]: c["text"] for c in cards}
    assert "46" in text["wx-now-card"]
    assert "Feels like" in text["wx-now-card"] and "Feels like –" not in text["wx-now-card"]
    assert "Feels like" in text["wx-hourly-card"]  # the line in the chart, as the test wind makes a chill
    assert "Next 7 days" in text["wx-fire-card"]
    ours = [p for p in page.problems if "wx" in p.lower()]
    assert not ours, ours


def test_page_stays_put_when_the_radar_arrives(ha, page):
    page.goto(ha.url + "/backyard-weather/home")

    def cards():
        return {c["tag"]: c for c in find(ha, page, "cards", lambda c: CARDS <= {x["tag"] for x in c})}

    page.wait_for_timeout(5000)
    before = cards()
    assert before["wx-radar-card"]["h"] >= 380 and "Repairs" in before["wx-radar-card"]["text"]
    page.evaluate("""() => customElements.define('weather-radar-card', class extends HTMLElement {
        setConfig(c) { this.innerHTML = `<ha-card style="display:block;height:${c.height}">map</ha-card>`; }
    })""")
    page.wait_for_timeout(4000)
    after = cards()
    assert "map" in after["wx-radar-card"]["text"]
    for tag in CARDS:
        assert abs(after[tag]["y"] - before[tag]["y"]) <= 1, tag


def radar(ha, on):
    ha.post(f"/api/services/switch/turn_{'on' if on else 'off'}", {"entity_id": "switch.wx_radar_on_page"})
    ha.wait(lambda: ha.state("switch.wx_radar_on_page")["state"] == ("on" if on else "off"))


@pytest.fixture
def no_radar(ha):
    radar(ha, False)
    yield
    radar(ha, True)


def test_page_without_the_radar(ha, page, no_radar):
    page.goto(ha.url + "/backyard-weather/home")
    cards = find(ha, page, "cards", lambda c: CARDS - {"wx-radar-card"} | {"wx-radar-link"} <= {x["tag"] for x in c})
    page.evaluate("""() => customElements.define('weather-radar-card', class extends HTMLElement {
        setConfig() { window.maps = (window.maps || 0) + 1; this.innerHTML = '<ha-card style="display:block;height:100%">map</ha-card>'; }
    })""")
    page.wait_for_timeout(4000)
    assert "wx-radar-card" not in {c["tag"] for c in cards} and not page.evaluate("window.maps"), "a hidden map must not load"
    # The switch works on an open page
    radar(ha, True)
    find(ha, page, "cards", lambda c: any(x["tag"] == "wx-radar-card" and "map" in x["text"] and "Loading" not in x["text"] for x in c))
    assert page.evaluate("window.maps") == 1
    # A tap on the small map opens the full one
    page.get_by_label("Open the full radar").click()
    ha.wait(lambda: page.url.endswith("/backyard-weather/radar") and page.evaluate("window.maps") == 2)


@pytest.mark.parametrize("map_on", [True, False], ids=["map", "no-map"])
@pytest.mark.parametrize("storm", [False, True], ids=["calm", "storm"])
def test_no_holes_between_cards(ha, page, storm, map_on, request):
    if not map_on:
        request.getfixturevalue("no_radar")
    phone = page.viewport_size["width"] < 600
    page.goto(ha.url + "/backyard-weather/home")
    page.evaluate(PRETEND, "on" if storm else "off")
    want = (CARDS - {"wx-radar-card"}) | ({"wx-radar-card"} if map_on else {"wx-radar-link"}) | ({"wx-lightning-card"} if storm else set())
    find(ha, page, "cards", lambda c: want == {x["tag"] for x in c} - {"wx-page", "wx-alerts-card"})
    for width, columns in ((390, 1),) if phone else ((1024, 2), (1280, 2), (1440, 2), (1536, 3), (1920, 3), (2560, 3)):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(700)
        stacks = page.evaluate(STACKS)
        assert len(stacks) == columns, width
        for boxes in stacks:
            for above, below in zip(boxes, boxes[1:], strict=False):
                assert 0 <= below["top"] - above["bottom"] <= 17, (width, above, below)
            # What is drawn fills its place, so no hole hides inside one
            assert all(b["card"] >= b["bottom"] - b["top"] - 1 for b in boxes), (width, boxes)
        ends = [boxes[-1]["bottom"] for boxes in stacks]
        assert max(ends) - min(ends) <= 1, (width, ends)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width


def test_lost_connection_leaves_the_page_alone(ha, page):
    page.goto(ha.url + "/backyard-weather/home")
    find(ha, page, "cards", lambda c: CARDS <= {x["tag"] for x in c})
    page.wait_for_timeout(2000)
    parts = """() => {
        const out = [];
        const walk = (r) => r.querySelectorAll('*').forEach((e) => { if (e.localName.startsWith('wx-')) out.push(e); if (e.shadowRoot) walk(e.shadowRoot); });
        walk(document);
        return out;
    }"""
    page.evaluate(f"() => {{ window.before = ({parts})(); scrollTo(0, 700); }}")
    page.evaluate("""() => new Promise((done) => {
        const { connection } = document.querySelector('home-assistant').hass;
        connection.addEventListener('ready', done);
        connection.reconnect(true);
    })""")
    page.wait_for_timeout(3000)
    assert page.evaluate(f"() => {{ const now = ({parts})(); return now.length > 5 && now.length === before.length && now.every((e, i) => e === before[i]); }}"), "the cards were made anew"
    assert page.evaluate("scrollY") == 700
    # And the page still follows the station
    ha.station("GW2000A", 51.0)
    find(ha, page, "cards", lambda c: any(x["tag"] == "wx-now-card" and "51" in x["text"] for x in c))


@pytest.mark.parametrize("first", ["radar", "home"], ids=["opened", "switched-to"])
def test_full_radar(ha, page, first):
    page.goto(f"{ha.url}/backyard-weather/{first}")
    find(ha, page, "cards", lambda c: any(x["tag"] == "wx-radar-card" for x in c))
    # Like the real one: 400px high unless it gets a plain size or a parent with a height, and gray while empty
    page.evaluate("""() => customElements.define('weather-radar-card', class extends HTMLElement {
        setConfig(c) { this.c = c; }
        connectedCallback() {
            if (this.shadowRoot) return;
            const c = this.c, size = /^[0-9]+px$/.test(c.height) ? c.height : '400px';
            this.attachShadow({mode: 'open'}).innerHTML = `<style>:host { display:block; height:100%; }
                .leaflet-container { background:#ddd; height:100%; min-height:${size}; }</style><div class="leaflet-container">map</div>`;
        }
    })""")
    if first == "home":
        page.wait_for_timeout(3000)
        page.evaluate("() => { history.pushState(null, '', '/backyard-weather/radar'); window.dispatchEvent(new CustomEvent('location-changed')) }")
    page.wait_for_timeout(1500)
    card = find(ha, page, "cards", lambda c: [x["tag"] for x in c] == ["wx-radar-card"])[0]
    window = page.viewport_size["height"]
    assert window - 12 <= card["y"] + card["h"] <= window, "the map fills the screen, without scrolling"
    drawn, color = page.evaluate("""() => {
        let map; const walk = (r) => r.querySelectorAll('*').forEach((e) => { if (e.className === 'leaflet-container') map = e; if (e.shadowRoot) walk(e.shadowRoot); });
        walk(document); return [map.offsetHeight, getComputedStyle(map).backgroundColor];
    }""")
    assert abs(drawn - card["h"]) <= 1 and color == "rgba(0, 0, 0, 0)", "an empty map must not glare in dark mode"


def test_page_that_was_open_during_setup(ha, page):
    # Such a page was made before the integration could add its cards to it
    def before_setup(route):
        reply = route.fetch()
        html = reply.text()
        assert "wx-cards.js" in html
        route.fulfill(response=reply, body=re.sub(r"/backyard_weather_files/wx-cards\.js[^\"]*", "/static/none.js", html))

    page.route(ha.url + "/home", before_setup)
    page.goto(ha.url + "/home")
    ha.wait(lambda: page.evaluate("!!document.querySelector('home-assistant')?.hass?.panels?.['backyard-weather']"), 40)
    assert not page.evaluate("!!customElements.get('wx-now-card')")
    page.evaluate("() => { history.pushState(null, '', '/backyard-weather/home'); window.dispatchEvent(new CustomEvent('location-changed')) }")
    find(ha, page, "cards", lambda c: CARDS <= {x["tag"] for x in c})


def test_overview_summary(ha, page):
    ha.post("/api/states/weather.a_different_service", {"state": "sunny", "attributes": {"temperature": 99}})
    page.goto(ha.url + "/home")

    def tap():
        tile = next((x for x in page.evaluate(WALK, "tiles") if (x["config"] or {}).get("entity") == "weather.backyard"), None)
        if tile:
            page.mouse.click(tile["x"] + tile["w"] * 0.7, tile["y"] + tile["h"] / 2)
            page.wait_for_timeout(1000)
        # The page moves while it loads, so a tap can miss at first
        return page.url.endswith("/backyard-weather/home")

    ha.wait(tap, 60)
