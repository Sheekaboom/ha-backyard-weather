"""Install Home Assistant and what the tests' integrations need.

Usage: python install.py latest | 2026.11.*
"""

import json
from pathlib import Path
import subprocess
import sys

USED = ("config", "diagnostics", "ecowitt", "file_upload", "frontend", "geo_location", "history", "http", "image_upload", "logbook", "lovelace", "marketplace",
        "media_source", "mobile_app", "onboarding", "recorder", "repairs", "search", "stream", "sun", "tts", "assist_pipeline", "conversation", "camera", "ffmpeg", "cloud")


def pip(*args: str) -> None:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *args])


version = sys.argv[1] if len(sys.argv) > 1 else "latest"
pip("homeassistant" if version == "latest" else f"homeassistant=={version}", "pytest", "playwright")

import homeassistant  # noqa: E402

folder = Path(homeassistant.__file__).parent / "components"
needs = set()
for name in USED:
    manifest = folder / name / "manifest.json"
    if manifest.exists():
        needs.update(json.loads(manifest.read_text()).get("requirements", []))
pip(*sorted(needs))
