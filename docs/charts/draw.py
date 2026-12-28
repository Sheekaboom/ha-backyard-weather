"""Draws the charts for docs/how-it-works.md, light and dark. Run: python docs/charts/draw.py"""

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


for draw in (overview, forecast, hail, fire, lightning):
    draw()
