"""Draws the charts for docs/how-it-works.md and docs/algorithms.md, light and dark. Run: python docs/charts/draw.py"""

from html import escape
from pathlib import Path

HERE = Path(__file__).parent
W = 680
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
THEMES = {
    "light": {"bg": "#ffffff", "ink": "#1f2328", "soft": "#59636e", "line": "#818b98", "plain": ("#f6f8fa", "#d1d9e0"), "in": ("#ddf0ff", "#54a3e8"),
              "work": ("#fff1e5", "#e8883a"), "out": ("#dafbe1", "#4ab866"), "ask": ("#fff8c5", "#c99a1b"), "stop": ("#ffebe9", "#e5645c"), "mid": ("#fff8c5", "#c99a1b")},
    "dark": {"bg": "#0d1117", "ink": "#f0f6fc", "soft": "#9198a1", "line": "#7d8590", "plain": ("#151b23", "#3d444d"), "in": ("#10243e", "#3a7fc4"),
             "work": ("#2f1d0e", "#c46f24"), "out": ("#0f2a18", "#2f9150"), "ask": ("#2c2410", "#b0861a"), "stop": ("#331513", "#c94a43"), "mid": ("#2c2410", "#b0861a")},
}


class Chart:
    """A page to put boxes and arrows on."""

    def __init__(self, name: str, height: int, about: str) -> None:
        self.name, self.height, self.about, self.items = name, height, about, []

    def box(self, x, y, w, h, title, *lines, kind="plain"):
        """Add a box with a bold title and smaller lines. Questions get round ends."""
        self.items.append(("box", x, y, w, h, title, lines, kind))
        return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y + h)}

    def text(self, x, y, words, size=14, bold=False, soft=True, anchor="start"):
        """Add loose text."""
        self.items.append(("text", x, y, words, size, bold, soft, anchor))

    def arrow(self, *points, label=None, at=None, anchor="start"):
        """Add an arrow through the points, with a label at a position."""
        self.items.append(("arrow", points, label, at, anchor))

    def save(self):
        """Write both versions."""
        for theme, c in THEMES.items():
            out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {self.height}" width="{W}" height="{self.height}" role="img" font-family="{FONT}">',
                   f"<title>{escape(self.about)}</title>",
                   f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c["line"]}"/></marker></defs>',
                   f'<rect width="{W}" height="{self.height}" rx="12" fill="{c["bg"]}"/>']
            for kind, *rest in sorted(self.items, key=lambda i: i[0] != "arrow"):
                out.append(getattr(self, f"_{kind}")(c, *rest))
            (HERE / f"{self.name}-{theme}.svg").write_text("\n".join(out) + "\n</svg>\n")

    @staticmethod
    def _box(c, x, y, w, h, title, lines, kind):
        fill, edge = c[kind]
        r = h / 2 if kind == "ask" else 10
        top = y + h / 2 - (18 + 18 * len(lines)) / 2 + 14
        s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{edge}" stroke-width="1.5"/>'
        s += f'<text x="{x + w / 2}" y="{top:g}" text-anchor="middle" font-size="15" font-weight="600" fill="{c["ink"]}">{escape(title)}</text>'
        for i, line in enumerate(lines):
            s += f'<text x="{x + w / 2}" y="{top + 18 * (i + 1):g}" text-anchor="middle" font-size="13" fill="{c["soft"]}">{escape(line)}</text>'
        return s

    @staticmethod
    def _text(c, x, y, words, size, bold, soft, anchor):
        return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" font-weight="{600 if bold else 400}" fill="{c["soft"] if soft else c["ink"]}">{escape(words)}</text>'

    @staticmethod
    def _arrow(c, points, label, at, anchor):
        path = "M" + "L".join(f"{x:g} {y:g}" for x, y in points)
        s = f'<path d="{path}" fill="none" stroke="{c["line"]}" stroke-width="1.5" stroke-linejoin="round" marker-end="url(#a)"/>'
        if label:
            s += f'<text x="{at[0]}" y="{at[1]}" font-size="13" font-weight="600" text-anchor="{anchor}" fill="{c["ink"]}">{escape(label)}</text>'
        return s


def overview():
    c = Chart("overview", 800, "Where the data comes from, what Backyard Weather makes of it, and where you see it")
    c.text(20, 34, "Where the data comes from", 16, True, False)
    y = 50
    for i, (title, *lines) in enumerate([
        ("Your Ecowitt station", "every upload,", "usually each minute"), ("Forecast models", "NOAA, ECMWF, Open-Meteo", "every 15 minutes"), ("Weather Service", "official alerts", "every minute"),
        ("Blitzortung", "lightning strikes", "as they happen"), ("Rain and snow so far", "last 30 days, snow cover", "every 3 hours"), ("Air quality", "smoke, dust, ozone", "every 30 minutes"),
    ]):
        c.box(20 + (i % 3) * 218, y + (i // 3) * 88, 204, 76, title, *lines, kind="in")
    c.arrow((340, 216), (340, 246))
    c.text(20, 274, "What Backyard Weather makes of it", 16, True, False)
    for i, (title, *lines) in enumerate([
        ("24-hour forecast", "tuned to your station,", "learns from its misses"), ("Rain, next 3 hours", "starts from your gauge,", "ends with the models"), ("10-day outlook", "average of the models,", "shows when they disagree"),
        ("Hail alerts", "from official warnings,", "sent to your phone"), ("Lightning", "nearest strike, direction,", "closer or moving away"), ("Fire danger", "now, by the hour,", "and for 7 days"),
    ]):
        c.box(20 + (i % 3) * 218, 290 + (i // 3) * 88, 204, 76, title, *lines, kind="work")
    c.box(20, 466, 640, 48, "Things to know, most urgent first", "one line each: hail, lightning, rain, wind, fire, freeze, falling pressure", kind="work")
    c.arrow((340, 514), (340, 544))
    c.text(20, 572, "Where you see it", 16, True, False)
    for i, (title, *lines) in enumerate([
        ("Weather page", "wall screen and phone,", "with full-screen radar"), ("Overview page", "replaces the Weather", "summary"), ("Your phone", "hail alerts, even with", "the page closed"),
    ]):
        c.box(20 + i * 218, 588, 204, 76, title, *lines, kind="out")
    c.box(20, 676, 640, 48, "Everything else in Home Assistant", "sensors and a weather entity for automations, history and voice", kind="out")
    c.text(340, 758, "The radar map comes from Weather Radar Card, with wind, lightning,", 13, anchor="middle")
    c.text(340, 776, "warning and wildfire layers. It loads straight into your browser.", 13, anchor="middle")
    c.save()


def forecast():
    c = Chart("forecast", 706, "How the 24-hour forecast is tuned to your station")
    a = c.box(20, 20, 300, 66, "Average of three models", "NOAA's blend counts double", kind="in")
    b = c.box(360, 20, 300, 66, "Your station right now", "temperature, dew point, wind", kind="in")
    g = c.box(170, 130, 340, 66, "How far off are the models?", "for example: your yard is 4° warmer", kind="work")
    c.arrow(a["b"], (170, 108), (270, 108), (270, 130))
    c.arrow(b["b"], (510, 108), (410, 108), (410, 130))
    s = c.box(170, 236, 340, 66, "Shift the coming hours by that gap", "full shift now, less and less later on", kind="work")
    c.arrow(g["b"], s["t"])
    f = c.box(170, 342, 340, 66, "Forecast on the page", "redone every minute", kind="out")
    c.arrow(s["b"], f["t"])
    c.text(20, 452, "Once an hour, it checks itself", 16, True, False)
    k = c.box(20, 470, 300, 84, "Compare", "what it said 1 to 12 hours ago", "with what your station measured", kind="work")
    m = c.box(360, 470, 300, 84, "Did the shift help?", "at each distance: 1 hour ahead,", "2 hours ahead, up to 12", kind="ask")
    c.arrow(k["r"], m["l"])
    y1 = c.box(20, 596, 300, 66, "It helped", "keep more of the shift for longer", kind="out")
    n1 = c.box(360, 596, 300, 66, "It didn't", "fade it sooner, trust the models", kind="stop")
    c.arrow((450, 554), (450, 575), (170, 575), y1["t"], label="yes", at=(330, 570))
    c.arrow(m["b"], n1["t"], label="no", at=(518, 580))
    c.arrow(y1["b"], (170, 682), (672, 682), (672, 269), s["r"])
    c.arrow(n1["b"], (510, 682))
    c.save()


def hail():
    c = Chart("hail", 640, "When you get a hail alert")
    a = c.box(170, 20, 340, 66, "Check for alerts every minute", "National Weather Service, for your exact spot", kind="in")
    q1 = c.box(150, 126, 380, 66, "Does a warning mention hail?", "its size tag, or the word hail in a warning's text", kind="ask")
    c.arrow(a["b"], q1["t"])
    n1 = c.box(562, 134, 100, 50, "Nothing", kind="plain")
    c.arrow(q1["r"], n1["l"], label="no", at=(546, 150), anchor="middle")
    p = c.box(170, 232, 340, 66, "Put it at the top of the page", "with the expected size and end time", kind="out")
    c.arrow(q1["b"], p["t"], label="yes", at=(350, 216))
    q2 = c.box(150, 338, 380, 66, "Is it new, or is the hail now bigger?", "the same warning never alerts twice", kind="ask")
    c.arrow(p["b"], q2["t"])
    n2 = c.box(562, 346, 100, 50, "No alert", kind="plain")
    c.arrow(q2["r"], n2["l"], label="no", at=(546, 362), anchor="middle")
    s = c.box(170, 444, 340, 66, "Send it to your phones", "and keep a copy in Home Assistant", kind="out")
    c.arrow(q2["b"], s["t"], label="yes", at=(350, 428))
    c.text(340, 556, "Your station can't tell hail from heavy rain, so alerts come only from official warnings.", 13, anchor="middle")
    c.text(340, 576, "If the forecast itself shows hail, the page says “Hail possible” without an alert.", 13, anchor="middle")
    c.text(340, 606, "Keep your phone's built-in emergency alerts on too.", 13, True, False, anchor="middle")
    c.save()


def fire():
    c = Chart("fire", 740, "How the fire danger level is worked out")
    a = c.box(20, 20, 205, 66, "Temperature", "and humidity", kind="in")
    b = c.box(238, 20, 205, 66, "Wind", "station or models,", "whichever is stronger", kind="in")
    d = c.box(456, 20, 204, 66, "Wet ground", "rain, snow cover", kind="in")
    x = c.box(80, 126, 300, 66, "Fire weather index, 0 to 100", "the Fosberg formula", kind="work")
    c.arrow(a["b"], (122, 106), (180, 106), (180, 126))
    c.arrow(b["b"], (340, 106), (280, 106), (280, 126))
    names = [("Low", "under 15"), ("Moderate", "15"), ("High", "30"), ("Very high", "45"), ("Extreme", "70 and up")]
    c.arrow(x["b"], (230, 228))
    for i, (n, v) in enumerate(names):
        c.box(20 + i * 88, 230, 80, 56, n, v, kind=("plain", "plain", "mid", "work", "stop")[i])
    q1 = c.box(20, 326, 432, 60, "Humidity 15% or less, and gusts of 25 mph?", "typical Red Flag weather in the West", kind="ask")
    c.arrow((236, 286), q1["t"])
    r1 = c.box(500, 326, 160, 60, "At least", "Very high", kind="work")
    c.arrow(q1["r"], r1["l"], label="yes", at=(476, 350), anchor="middle")
    q2 = c.box(20, 424, 432, 60, "Is it raining, or an inch of snow down?", kind="ask")
    c.arrow(q1["b"], q2["t"])
    r2 = c.box(500, 424, 160, 60, "Low", kind="out")
    c.arrow(q2["r"], r2["l"], label="yes", at=(476, 448), anchor="middle")
    q3 = c.box(20, 522, 432, 60, "A tenth of an inch of rain in the last day?", "after 12 hours, Red Flag weather outranks it", kind="ask")
    c.arrow(q2["b"], q3["t"])
    r3 = c.box(500, 522, 160, 60, "At most", "Moderate", kind="out")
    c.arrow(q3["r"], r3["l"], label="yes", at=(476, 546), anchor="middle")
    q4 = c.box(20, 620, 432, 60, "Official Red Flag Warning out?", "for the hours it covers", kind="ask")
    c.arrow(q3["b"], q4["t"])
    r4 = c.box(500, 620, 160, 60, "At least", "Very high", kind="work")
    c.arrow(q4["r"], r4["l"], label="yes", at=(476, 644), anchor="middle")
    c.arrow(d["b"], (558, 106), (672, 106), (672, 405), (400, 405), (400, 424))
    c.text(340, 716, "An estimate, not the official rating. It doesn't know your vegetation. Check local burn bans.", 13, anchor="middle")
    c.save()


def lightning():
    c = Chart("lightning", 470, "What happens when lightning is near")
    a = c.box(170, 20, 340, 66, "Strikes from Blitzortung", "the last 30 minutes, within seconds", kind="in")
    q = c.box(170, 126, 340, 60, "Any within 60 miles?", kind="ask")
    c.arrow(a["b"], q["t"])
    n = c.box(562, 131, 100, 50, "Card hidden", kind="plain")
    c.arrow(q["r"], n["l"], label="no", at=(536, 150), anchor="middle")
    xs = []
    for i, (t, *ls) in enumerate([("Nearest strike", "distance, direction,", "how long ago"), ("Where it's heading", "last 10 minutes against", "the 20 before"), ("Stay inside until", "30 minutes after the last", "strike within 10 miles")]):
        xs.append(c.box(20 + i * 218, 246, 204, 80, t, *ls, kind="work"))
    c.arrow(q["b"], xs[1]["t"], label="yes", at=(350, 214))
    c.arrow((340, 224), (122, 224), xs[0]["t"])
    c.arrow((340, 224), (558, 224), xs[2]["t"])
    o = c.box(170, 372, 340, 66, "Lightning card on the page", "and a line on the Overview", kind="out")
    c.arrow(xs[1]["b"], o["t"])
    c.arrow(xs[0]["b"], (122, 349), (250, 349), (250, 372))
    c.arrow(xs[2]["b"], (558, 349), (430, 349), (430, 372))
    c.save()


def pipeline():
    c = Chart("pipeline", 830, "Which function combines which data, from the sources to the page")
    c.text(20, 32, "Sources, in hub.py", 16, True, False)
    y = 46
    st = c.box(20, y, 204, 66, "Ecowitt station", "_read_station", "0.3 s after an upload", kind="in")
    mo = c.box(238, y, 204, 66, "Three models", "async_update_model", "every 15 minutes", kind="in")
    gr = c.box(456, y, 204, 66, "Past rain, snow cover", "async_update_ground", "every 3 hours", kind="in")
    c.text(134, 150, "Maths, in logic.py", 16, True, False)
    bl = c.box(238, 172, 204, 60, "blend_models", "one weighted average", kind="work")
    c.arrow(mo["b"], bl["t"])
    le = c.box(20, 282, 204, 66, "learn", "how long a gap lasts,", "once an hour", kind="work")
    c.arrow(st["b"], (122, 282))
    c.arrow(bl["b"], (340, 257), (175, 257), (175, 282))
    sh = c.box(238, 282, 204, 66, "short_term", "24 hours, tuned", "every minute", kind="work")
    c.arrow(bl["b"], sh["t"])
    c.arrow(le["r"], sh["l"])
    ra = c.box(20, 398, 204, 66, "rain_next", "gauge into model,", "3 hours", kind="work")
    c.arrow(st["l"], (8, 79), (8, 431), ra["l"])
    c.box(238, 398, 422, 66, "fire_outlook", "tuned hours + models + wet ground + Red Flag Warnings", "every minute", kind="work")
    c.arrow(sh["b"], (340, 398))
    c.arrow(gr["b"], (558, 398))
    al = c.box(20, 520, 204, 66, "Weather Service", "async_update_alerts", "every minute", kind="in")
    bz = c.box(456, 520, 204, 66, "Blitzortung", "_update_lightning", "1 s after a strike", kind="in")
    ha = c.box(20, 622, 204, 60, "hail_in_alert, alert_key", "size, and is it new?", kind="work")
    ss = c.box(456, 622, 204, 60, "summarize_strikes", "nearest, trend, all clear", kind="work")
    c.arrow(al["b"], ha["t"])
    c.arrow(bz["b"], ss["t"])
    he = c.box(238, 612, 204, 80, "headlines", "everything, turned into", "a few lines, worst first", kind="work")
    c.arrow((340, 464), he["t"])
    c.arrow((122, 464), (122, 492), (290, 492), (290, 612))
    c.arrow(ha["r"], he["l"])
    c.arrow(ss["l"], he["r"])
    o = c.box(20, 736, 640, 66, "Entities, then the page", "sensor.wx_short_term, wx_model, wx_fire_danger, wx_lightning, wx_alerts, weather.backyard", "drawn by frontend/wx-cards.js", kind="out")
    c.arrow(he["b"], o["t"])
    c.arrow(ha["b"], (122, 736))
    c.arrow(ss["b"], (558, 736))
    c.save()


def one_hour():
    c = Chart("one-hour", 760, "How one hour of the forecast is made, with an example")
    c.text(20, 32, "Example: the temperature 3 hours from now", 16, True, False)
    a = c.box(20, 48, 204, 66, "NOAA blend", "47°, counts twice", kind="in")
    b = c.box(238, 48, 204, 66, "ECMWF", "44°, counts once", kind="in")
    d = c.box(456, 48, 204, 66, "Best match", "42°, counts once", kind="in")
    m = c.box(170, 160, 340, 66, "Weighted average: 45°", "(2 × 47 + 44 + 42) ÷ 4", kind="work")
    c.arrow(a["b"], (122, 138), (240, 138), (240, 160))
    c.arrow(b["b"], m["t"])
    c.arrow(d["b"], (558, 138), (440, 138), (440, 160))
    g = c.box(20, 276, 300, 84, "The gap right now: +4°", "your station says 54°,", "the average says 50°", kind="in")
    k = c.box(360, 276, 300, 84, "Share left after 3 hours: 0.55", "starts at 1, fades with time,", "learned for each hour ahead", kind="work")
    s = c.box(170, 410, 340, 66, "45° + 4° × 0.55 = 47.2°", "average + gap × share", kind="out")
    c.arrow(m["b"], s["t"])
    c.arrow(g["b"], (170, 385), (250, 385), (250, 410))
    c.arrow(k["b"], (510, 385), (430, 385), (430, 410))
    c.text(20, 522, "The rest of the hour", 16, True, False)
    for i, (title, *lines) in enumerate([
        ("Dew point, wind", "same gap and share,", "each with its own"), ("Humidity", "worked out from the tuned", "temperature and dew point"), ("Feels like", "wind chill or heat index", "from the tuned numbers"),
        ("Gusts", "model's gust, scaled as", "much as the wind was"), ("Chance of rain", "models only, but at least", "90% fading if it rains now"), ("Sky, direction, amount", "models only,", "never tuned"),
    ]):
        c.box(20 + (i % 3) * 218, 538 + (i // 3) * 92, 204, 80, title, *lines, kind=("work", "plain")[i == 5])
    c.text(340, 738, "Beyond 24 hours the page shows the weighted average as it is.", 13, anchor="middle")
    c.save()


def who_wins():
    c = Chart("who-wins", 640, "When the station and the models disagree, which one counts")
    c.text(122, 34, "Your station", 16, True, False, "middle")
    c.text(340, 34, "How they are combined", 16, True, False, "middle")
    c.text(558, 34, "Online sources", 16, True, False, "middle")
    rows = [
        ("Current readings", "temperature, wind, rain", "Station only", "models if it is silent", "First forecast hour", "stands in for temperature"),
        ("Rain rate now", "from the gauge", "Hand over within an hour", "gauge leads, model takes over", "15-minute rain", "next 3 hours"),
        ("Rain by day", "days the gauge has seen", "Gauge wins", "models fill the other days", "Rain by day", "last 30 days"),
        ("Wind for fire danger", "often a sheltered yard", "The stronger one", "for wind and for gusts", "Model wind", "open country"),
        ("Hail", "can't be measured", "Warnings only", "nothing from the station", "Weather Service", "size tag or text"),
        ("Snow on the ground", "can't be measured", "Today's estimate first", "after a day, the forecast's", "Snow cover", "now, and each hour"),
    ]
    for i, (a, a2, m, m2, b, b2) in enumerate(rows):
        y = 50 + i * 94
        left = c.box(20, y, 190, 70, a, a2, kind="plain" if "can't" in a2 else "in")
        mid = c.box(236, y, 208, 70, m, m2, kind="work")
        right = c.box(470, y, 190, 70, b, b2, kind="in")
        if "can't" not in a2:
            c.arrow(left["r"], mid["l"])
        c.arrow(right["l"], mid["r"])
    c.save()


for draw in (overview, forecast, hail, fire, lightning, pipeline, one_hour, who_wins):
    draw()
