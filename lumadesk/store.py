"""Settings: defaults, validation, saving, and import from GlowSync."""
import copy
import json
import os
import re
import tomllib
import uuid
from pathlib import Path

from .paths import DATA

MODES = ("screen", "color", "effect", "music", "paint")
EFFECTS = ("aurora", "ocean", "ember", "sunset", "rainbow", "breathe", "comet", "starlight")
VISUALS = ("spectrum", "ripple", "pulse", "meter")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

DEFAULTS = {
    "on": True,
    "brightness": 70,
    "mode": "screen",
    "screen": {"feel": "balanced", "smooth": 55, "vivid": 125, "depth": 18, "floor": 4, "bars": True, "monitor": 0},
    "color": {"hex": "#FFB46B"},
    "effect": {"id": "aurora", "speed": 40, "a": "#19E3B1", "b": "#6B5BFF"},
    "music": {"id": "spectrum", "sensitivity": 50, "a": "#FF4D6D", "b": "#38BDF8"},
    "paint": {"leds": []},
    "scenes": [],
    "device": {"port": "auto", "baud": 115200, "virtual": False},
    "layout": {"top": 37, "right": 21, "bottom": 36, "left": 21, "start": "bottom-center", "clockwise": True, "shift": 0},
    "align": {f"{c}_{k}": 0 for c in ("tl", "tr", "br", "bl") for k in "xy"},
    "tune": {"order": "RGB", "gamma": 20, "red": 100, "green": 100, "blue": 100},
    "power": {"limit": True, "amps": 30},
    "schedule": {"timer": False, "on_at": "18:00", "off_at": "23:30",
                 "night": False, "night_from": "22:00", "night_to": "07:00", "night_level": 35},
    "welcomed": False,
}
RANGES = {
    "brightness": (1, 100), "screen.smooth": (0, 95), "screen.vivid": (50, 200), "screen.depth": (5, 40),
    "screen.floor": (0, 25), "screen.monitor": (0, 15), "effect.speed": (1, 100), "music.sensitivity": (1, 100),
    "device.baud": (9600, 2000000), "layout.top": (0, 120), "layout.right": (0, 120), "layout.bottom": (0, 120),
    "layout.left": (0, 120), "tune.gamma": (10, 30), "tune.red": (20, 100), "tune.green": (20, 100),
    "tune.blue": (20, 100), "layout.shift": (-480, 480),
    **{f"align.{c}_{k}": (0, 250) for c in ("tl", "tr", "br", "bl") for k in "xy"},
    "power.amps": (5, 200), "schedule.night_level": (5, 100),
}
CHOICES = {
    "mode": MODES, "effect.id": EFFECTS, "music.id": VISUALS,
    "screen.feel": ("cinema", "balanced", "game", "custom"),
    "layout.start": ("top-left", "top-right", "bottom-right", "bottom-left", "bottom-center"),
    "tune.order": ("RGB", "RBG", "GRB", "GBR", "BRG", "BGR"),
}
FEELS = {
    "cinema": {"smooth": 80, "vivid": 110, "depth": 22, "floor": 5},
    "balanced": {"smooth": 55, "vivid": 125, "depth": 18, "floor": 4},
    "game": {"smooth": 20, "vivid": 145, "depth": 12, "floor": 3},
}
STARTER_SCENES = [
    ("Movie night", {"mode": "screen", "brightness": 55, "screen": {"feel": "cinema", **FEELS["cinema"]}}),
    ("Focus", {"mode": "color", "brightness": 75, "color": {"hex": "#FFE4CE"}}),
    ("Wind down", {"mode": "color", "brightness": 35, "color": {"hex": "#FF8A3D"}}),
    ("Northern lights", {"mode": "effect", "brightness": 65,
                         "effect": {"id": "aurora", "speed": 35, "a": "#19E3B1", "b": "#6B5BFF"}}),
    ("Party", {"mode": "music", "brightness": 90,
               "music": {"id": "ripple", "sensitivity": 60, "a": "#FF4D6D", "b": "#38BDF8"}}),
]


def _clean(value, default, path):
    if isinstance(default, dict):
        value = value if isinstance(value, dict) else {}
        return {k: _clean(value.get(k, d), d, f"{path}.{k}" if path else k) for k, d in default.items()}
    if path == "paint.leds":
        return [c.upper() for c in value if isinstance(c, str) and HEX.match(c)][:480] if isinstance(value, list) else []
    if path == "scenes":
        return [s for s in value if isinstance(s, dict) and s.get("id") and s.get("name")
                and isinstance(s.get("look"), dict)][:40] if isinstance(value, list) else []
    if isinstance(default, bool):
        return value if isinstance(value, bool) else default
    if isinstance(default, int):
        try:
            number = int(round(float(value)))
        except (TypeError, ValueError, OverflowError):
            return default
        lo, hi = RANGES.get(path, (0, 10**9))
        return max(lo, min(hi, number))
    if not isinstance(value, str):
        return default
    if path in CHOICES:
        return value if value in CHOICES[path] else default
    if default.startswith("#"):
        return value.upper() if HEX.match(value) else default
    if path.startswith("schedule."):
        return value if TIME.match(value) else default
    return value[:60]


def clean(settings):
    """Return complete, in-range settings whatever was passed in."""
    s = _clean(settings, DEFAULTS, "")
    lay = s["layout"]
    if sum(lay[k] for k in ("top", "right", "bottom", "left")) == 0:
        s["layout"] = copy.deepcopy(DEFAULTS["layout"])
    return s


def merge(base, patch):
    out = copy.deepcopy(base)
    for k, v in patch.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def look_of(s):
    """The part of the settings that a scene remembers."""
    return {"mode": s["mode"], "brightness": s["brightness"], s["mode"]: copy.deepcopy(s[s["mode"]])}


def import_glowsync(folder=None):
    """Read an existing GlowSync setup. Never writes to it. Returns a settings patch or None."""
    folder = Path(folder or DATA.parent / "GlowSync")
    try:
        config = tomllib.loads((folder / "config.toml").read_text("utf-8"))
        name = config["general"].get("profile_last", "Default")
        profile = tomllib.loads((folder / "profiles" / f"{name}.toml").read_text("utf-8"))
        frame, device = profile["frame"], config["general"].get("last_device", {})
        start = re.sub(r"(?<!^)(?=[A-Z])", "-", frame["orientation"]).lower()
        patch = {"layout": {k: frame[k] for k in ("top", "right", "bottom", "left")}}
        patch["layout"].update(start=start, clockwise=frame["direction"] == "Forward")
        if device.get("kind") == "adalight":
            patch["device"] = {"port": device["port"], "baud": device["baud"]}
            patch["tune"] = {"order": device.get("color_sequence", "RGB")}
        return patch
    except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError):
        return None


class Store:
    def __init__(self, folder=None):
        self.folder = Path(folder or DATA)
        self.file = self.folder / "settings.json"
        self.imported = False

    def load(self):
        try:
            return clean(json.loads(self.file.read_text("utf-8")))
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # Keep a damaged file for inspection instead of silently overwriting it.
            try:
                self.file.replace(self.file.with_suffix(".damaged.json"))
            except OSError:
                pass
        s = copy.deepcopy(DEFAULTS)
        found = import_glowsync()
        if found:
            s, self.imported = merge(s, found), True
        s["scenes"] = [{"id": uuid.uuid4().hex[:8], "name": n, "look": look} for n, look in STARTER_SCENES]
        return clean(s)

    def save(self, s):
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, indent=1), "utf-8")
        os.replace(tmp, self.file)
