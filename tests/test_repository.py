"""Keeps private details and mismatched files out of the repository."""

import ast
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).parents[1]
CODE = ROOT / "custom_components/backyard_weather"


def files():
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    for name in names:
        path = ROOT / name
        if name and path.is_file() and path.suffix != ".png" and path != Path(__file__):
            yield name, path.read_text()


def test_no_private_details():
    patterns = {
        "email address": r"[\w.+-]+@(?!v\d)[\w-]+\.(?:com|net|org|io|gov|edu)\b",
        # 40.0 and -100.0 are the made-up test home
        "coordinates": r"(?i)\b(?:lat|latitude|lon|longitude)\w*\W{1,4}-?(?!40\.0\b|100\.0\b|100\.2\b)\d{1,3}\.\d+",
        "private network address": r"\b(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b",
        "webhook": r"/api/webhook/\w{16,}",
        "token": r"\b(?:gh[pousr]_\w{20,}|github_pat_\w{20,}|eyJ[\w-]{20,}\.[\w-]{20,})",
        "home folder": r"/(?:home|Users)/(?!runner)\w+/",
        "gateway key": r"(?i)passkey\W{1,4}[0-9a-f]{32}",
    }
    found = [f"{what} in {name}: {m.group(0)}" for name, text in files() for what, p in patterns.items() for m in re.finditer(p, text)]
    assert not found, found


def test_texts_and_entities_match():
    strings = json.loads((CODE / "strings.json").read_text())
    assert strings == json.loads((CODE / "translations/en.json").read_text())
    named = {f"{platform}.wx_{key}" for platform, keys in strings["entity"].items() for key in keys} | {"weather.backyard"}
    for name in ("wx-cards.js", "dashboard.yaml"):
        text = (CODE / "frontend" / name).read_text()
        used = set(re.findall(r"\b(?:sensor|binary_sensor|switch|button|weather)\.(?:wx_\w+|backyard)\b", text))
        assert used and used <= named, used - named


def test_cards_exist():
    cards = (CODE / "frontend/wx-cards.js").read_text()
    for card in re.findall(r"custom:([\w-]+)", (CODE / "frontend/dashboard.yaml").read_text()):
        assert f'["{card}"' in cards, card


def test_charts_and_links():
    for page in ("README.md", "docs/how-it-works.md", "docs/algorithms.md"):
        folder = (ROOT / page).parent
        text = (ROOT / page).read_text()
        for link in re.findall(r'(?:src|srcset)="([^"]+)"|\]\((?!http)([^)#]+)', text):
            target = link[0] or link[1]
            assert (folder / target).exists(), f"{page} points to {target}"
    before = {p.name: p.read_text() for p in (ROOT / "docs/charts").glob("*.svg")}
    subprocess.run([sys.executable, ROOT / "docs/charts/draw.py"], check=True)
    assert before == {p.name: p.read_text() for p in (ROOT / "docs/charts").glob("*.svg")}, "run docs/charts/draw.py"


def test_algorithm_docs_match_the_code():
    text = (ROOT / "docs/algorithms.md").read_text()
    code = {name: ast.parse((CODE / f"{name}.py").read_text()) for name in ("logic", "hub", "const")}
    functions = {name: {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))} for name, tree in code.items()}
    named = re.findall(r"`(logic|Hub)\.(\w+)`", text)
    assert len(named) > 10
    for where, function in (n for n in named if n[1] != "py"):
        assert function in functions[where.lower()], f"{where}.{function} is gone"
    values = {t.id: n.value for name in ("logic", "const") for n in code[name].body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    rows = re.findall(r"^\| `(\w+)` \| [\w.]+ \| `(.+?)` \|", text, re.MULTILINE)
    assert len(rows) == 5
    for name, value in rows:
        assert ast.literal_eval(value) == ast.literal_eval(values[name]), f"{name} changed"
    # Every link in the list of contents leads somewhere
    headings = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.MULTILINE)}
    assert set(re.findall(r"\]\(#([\w-]+)\)", text)) <= headings


def test_radar_on_both_tabs():
    text = (CODE / "frontend/dashboard.yaml").read_text()
    assert text.count("type: custom:wx-radar-card") == 2
    quick, full = text.split("  - title: Radar\n")
    # The Weather tab only gets the latest picture, so it stays quick
    assert "past_minutes: 10\n" in quick and "start_paused: true" in quick and "wait: true" in quick and "dwd_wind_flow" not in quick and "show_alerts" not in quick
    assert "animated_transitions: false" in full, "fading made the map flash"
    assert "dwd_wind_flow: true" in full and "dwd_wind_flow_color_dark:" in full
    assert "dwd_wind:" not in text, "arrows were too distracting"
    # MapTiles alone stays bright in dark mode
    assert "map_style: MapTiles\n" not in text
