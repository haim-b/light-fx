"""Palette library: gradients sampled at 0..1 (wrapping).

Built-in palettes are defined here as (position 0-255, "#rrggbb") stops.
Palettes whose id starts with "colors" are built from the group's three colors.
Custom palettes are stored in /data/palettes.json.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Callable

from .color import RGB, blend, hex_to_rgb, hsv

log = logging.getLogger(__name__)

Stops = list[tuple[float, RGB]]

_BUILTIN: dict[str, tuple[str, list[tuple[int, str]]]] = {
    "rainbow": ("Rainbow", [(0, "#ff0000"), (42, "#ffff00"), (85, "#00ff00"), (128, "#00ffff"), (170, "#0000ff"), (212, "#ff00ff"), (255, "#ff0000")]),
    "party": ("Party", [(0, "#5500ab"), (40, "#ff0055"), (80, "#ff7700"), (120, "#ffdd00"), (160, "#ff0055"), (200, "#aa00ff"), (255, "#5500ab")]),
    "ocean": ("Ocean", [(0, "#001133"), (60, "#0044aa"), (120, "#00a0c8"), (170, "#40e0d0"), (210, "#0066cc"), (255, "#001133")]),
    "forest": ("Forest", [(0, "#003300"), (60, "#226b22"), (120, "#6b8e23"), (170, "#2e8b57"), (210, "#9acd32"), (255, "#003300")]),
    "lava": ("Lava", [(0, "#000000"), (50, "#5a0000"), (100, "#c81400"), (150, "#ff5a00"), (200, "#ffc800"), (230, "#ffffff"), (255, "#000000")]),
    "fire": ("Fire", [(0, "#000000"), (70, "#801000"), (140, "#ff3c00"), (200, "#ff9a00"), (255, "#fff0a0")]),
    "sunset": ("Sunset", [(0, "#3a0b5c"), (60, "#a3206e"), (120, "#ff4d4d"), (180, "#ff9933"), (230, "#ffd966"), (255, "#3a0b5c")]),
    "sunrise": ("Sunrise", [(0, "#200030"), (80, "#b03060"), (150, "#ff8040"), (210, "#ffd890"), (255, "#fff6e0")]),
    "pastel": ("Pastel", [(0, "#ffb3ba"), (51, "#ffdfba"), (102, "#ffffba"), (153, "#baffc9"), (204, "#bae1ff"), (255, "#ffb3ba")]),
    "ice": ("Ice", [(0, "#000033"), (80, "#003c8f"), (160, "#64b4ff"), (220, "#d0f0ff"), (255, "#000033")]),
    "autumn": ("Autumn", [(0, "#5a1e00"), (60, "#b4460a"), (120, "#e0a020"), (180, "#8b2500"), (255, "#5a1e00")]),
    "christmas": ("Christmas", [(0, "#ff0000"), (64, "#ff0000"), (100, "#00b000"), (160, "#00b000"), (196, "#ffd080"), (230, "#ff0000"), (255, "#ff0000")]),
    "halloween": ("Halloween", [(0, "#ff5000"), (80, "#ff8000"), (130, "#6000a0"), (200, "#20ff00"), (255, "#ff5000")]),
    "aurora": ("Aurora", [(0, "#001020"), (50, "#00c864"), (110, "#00ffb4"), (160, "#2850ff"), (210, "#a000c8"), (255, "#001020")]),
    "tropical": ("Tropical", [(0, "#00c8a0"), (60, "#ffe000"), (120, "#ff6040"), (180, "#ff2090"), (255, "#00c8a0")]),
    "cyberpunk": ("Cyberpunk", [(0, "#ff00a0"), (85, "#2000ff"), (170, "#00f0ff"), (255, "#ff00a0")]),
    "candy": ("Candy", [(0, "#ff4fa0"), (64, "#ffffff"), (128, "#7fdcff"), (192, "#ffffff"), (255, "#ff4fa0")]),
    "deep_sea": ("Deep sea", [(0, "#000010"), (90, "#000a50"), (170, "#004070"), (220, "#00a0a0"), (255, "#000010")]),
    "magenta_dream": ("Magenta dream", [(0, "#300030"), (80, "#c000c0"), (160, "#ff60ff"), (255, "#300030")]),
    "lime_fizz": ("Lime fizz", [(0, "#004000"), (100, "#80ff00"), (180, "#ffff60"), (255, "#004000")]),
    "blue_hour": ("Blue hour", [(0, "#0a0a40"), (90, "#3040a0"), (170, "#8070c0"), (220, "#ffa070"), (255, "#0a0a40")]),
    "desert": ("Desert", [(0, "#7a3b10"), (80, "#d08040"), (150, "#f0c080"), (210, "#c06030"), (255, "#7a3b10")]),
    "rose_gold": ("Rose gold", [(0, "#b76e79"), (100, "#f4c2c2"), (180, "#e0a060"), (255, "#b76e79")]),
    "heat": ("Heat", [(0, "#000000"), (90, "#ff0000"), (170, "#ffff00"), (255, "#ffffff")]),
    "emerald": ("Emerald", [(0, "#002010"), (100, "#00a060"), (180, "#60ffb0"), (255, "#002010")]),
    "neon": ("Neon", [(0, "#ff0080"), (64, "#ffee00"), (128, "#00ff80"), (192, "#00c0ff"), (255, "#ff0080")]),
    "warm_glow": ("Warm glow", [(0, "#ff6a00"), (128, "#ffb060"), (255, "#ff6a00")]),
    "red_blue": ("Red & blue", [(0, "#ff0000"), (127, "#ff0000"), (128, "#0000ff"), (255, "#0000ff")]),
    "flag_il": ("Blue & white", [(0, "#0038b8"), (100, "#0038b8"), (128, "#ffffff"), (228, "#ffffff"), (255, "#0038b8")]),
    "grayscale": ("Grayscale", [(0, "#101010"), (128, "#ffffff"), (255, "#101010")]),
    # Nature
    "jungle": ("Jungle", [(0, "#002a00"), (60, "#1a7a1a"), (110, "#7ac000"), (160, "#ffd800"), (210, "#00804a"), (255, "#002a00")]),
    "lagoon": ("Lagoon", [(0, "#003c50"), (70, "#00a8a8"), (130, "#7ff0e0"), (190, "#00c0ff"), (255, "#003c50")]),
    "coral_reef": ("Coral reef", [(0, "#ff5a5a"), (60, "#ff9a70"), (110, "#ffd0a0"), (160, "#00b4c8"), (210, "#0060a0"), (255, "#ff5a5a")]),
    "glacier": ("Glacier", [(0, "#e8fbff"), (80, "#9ee4ff"), (150, "#3ca0e0"), (210, "#1050a0"), (255, "#e8fbff")]),
    "volcano": ("Volcano", [(0, "#100000"), (60, "#600000"), (120, "#ff2000"), (170, "#ff8000"), (210, "#300808"), (255, "#100000")]),
    "sakura": ("Sakura", [(0, "#ffd0e0"), (80, "#ff8ab0"), (140, "#ffffff"), (200, "#ffb0c8"), (255, "#ffd0e0")]),
    "lavender": ("Lavender field", [(0, "#4a2a80"), (80, "#9a70d0"), (150, "#d0b0ff"), (210, "#6a8040"), (255, "#4a2a80")]),
    "meadow": ("Meadow", [(0, "#40a020"), (70, "#c0e040"), (120, "#ffe040"), (170, "#ff80c0"), (220, "#80c0ff"), (255, "#40a020")]),
    "sky": ("Clear sky", [(0, "#0050c0"), (100, "#40a0ff"), (180, "#c0e8ff"), (255, "#0050c0")]),
    "twilight": ("Twilight", [(0, "#100830"), (70, "#402080"), (130, "#c04080"), (180, "#ff8060"), (220, "#201050"), (255, "#100830")]),
    "moonlight": ("Moonlight", [(0, "#000818"), (90, "#203060"), (170, "#a0b8e0"), (220, "#e0e8ff"), (255, "#000818")]),
    "beach": ("Beach", [(0, "#00a0d0"), (70, "#60e0e0"), (130, "#f8f0c0"), (190, "#f0c070"), (255, "#00a0d0")]),
    "spring": ("Spring", [(0, "#a0ff80"), (64, "#ffff90"), (128, "#ffb0d0"), (192, "#b0e0ff"), (255, "#a0ff80")]),
    "summer": ("Summer", [(0, "#ffd000"), (70, "#ff7000"), (130, "#ff2060"), (190, "#00c0ff"), (255, "#ffd000")]),
    "winter": ("Winter", [(0, "#ffffff"), (80, "#a0d8ff"), (150, "#2060d0"), (210, "#c0c0ff"), (255, "#ffffff")]),
    # Mood
    "romance": ("Romance", [(0, "#600010"), (80, "#d00030"), (150, "#ff5080"), (210, "#ff9070"), (255, "#600010")]),
    "relax": ("Relax", [(0, "#203070"), (90, "#5060c0"), (160, "#8070c0"), (220, "#40a0c0"), (255, "#203070")]),
    "cozy": ("Cozy", [(0, "#ff5000"), (90, "#ff9020"), (170, "#ffc070"), (255, "#ff5000")]),
    "embers": ("Embers", [(0, "#100000"), (80, "#600400"), (150, "#c02000"), (210, "#ff6000"), (255, "#ffa030")]),
    "candlelight": ("Candlelight", [(0, "#ff6000"), (100, "#ff9a30"), (180, "#ffc880"), (255, "#ff6000")]),
    "lava_lamp": ("Lava lamp", [(0, "#ff2060"), (70, "#ff6000"), (130, "#ffb000"), (190, "#c000a0"), (255, "#ff2060")]),
    "galaxy": ("Galaxy", [(0, "#05001a"), (60, "#3a0080"), (120, "#c040ff"), (160, "#ff80c0"), (210, "#2040c0"), (255, "#05001a")]),
    "nebula": ("Nebula", [(0, "#200040"), (70, "#ff2090"), (130, "#ff9050"), (190, "#20a0ff"), (255, "#200040")]),
    "vaporwave": ("Vaporwave", [(0, "#ff71ce"), (64, "#01cdfe"), (128, "#05ffa1"), (192, "#b967ff"), (255, "#ff71ce")]),
    "synthwave": ("Synthwave", [(0, "#2b0050"), (70, "#ff2a6d"), (130, "#ff9e00"), (190, "#05d9e8"), (255, "#2b0050")]),
    "retro": ("Retro 70s", [(0, "#c05000"), (64, "#e0a000"), (128, "#808000"), (192, "#a03000"), (255, "#c05000")]),
    "unicorn": ("Unicorn", [(0, "#ffb0f0"), (64, "#b0a0ff"), (128, "#80f0ff"), (192, "#fff0a0"), (255, "#ffb0f0")]),
    "bubblegum": ("Bubblegum", [(0, "#ff60b0"), (90, "#ffa0d8"), (170, "#a0e0ff"), (255, "#ff60b0")]),
    "sorbet": ("Sorbet", [(0, "#ff8080"), (64, "#ffc070"), (128, "#ffff90"), (192, "#90ffb0"), (255, "#ff8080")]),
    "peacock": ("Peacock", [(0, "#003050"), (70, "#00807a"), (130, "#20c060"), (190, "#3050c0"), (255, "#003050")]),
    "toxic": ("Toxic", [(0, "#002000"), (90, "#40ff00"), (160, "#c0ff00"), (210, "#00ff80"), (255, "#002000")]),
    "fairy": ("Fairy", [(0, "#ffe0a0"), (64, "#ffb0e0"), (128, "#c0b0ff"), (192, "#a0ffe0"), (255, "#ffe0a0")]),
    # Holidays
    "christmas_bulbs": ("Christmas bulbs", [(0, "#ff1000"), (50, "#ff1000"), (64, "#00b000"), (114, "#00b000"), (128, "#0030ff"), (178, "#0030ff"), (192, "#ffa000"), (242, "#ffa000"), (255, "#ff1000")]),
    "hanukkah": ("Hanukkah", [(0, "#0030c0"), (80, "#4080ff"), (130, "#ffffff"), (190, "#ffc040"), (255, "#0030c0")]),
    "valentine": ("Valentine", [(0, "#ff0040"), (90, "#ff60a0"), (170, "#ffffff"), (255, "#ff0040")]),
    "easter": ("Easter", [(0, "#ffd0f0"), (64, "#d0ffd0"), (128, "#fff0b0"), (192, "#c0e0ff"), (255, "#ffd0f0")]),
    "st_patrick": ("Shamrock", [(0, "#006020"), (90, "#00c040"), (160, "#a0ff60"), (210, "#ffd000"), (255, "#006020")]),
    "new_year": ("New Year", [(0, "#ffc040"), (80, "#ffffff"), (150, "#c0c0d0"), (210, "#ffe080"), (255, "#ffc040")]),
    "purim": ("Purim", [(0, "#ff2080"), (51, "#ffd000"), (102, "#00d0ff"), (153, "#80ff00"), (204, "#a040ff"), (255, "#ff2080")]),
    "usa": ("Red, white & blue", [(0, "#ff0000"), (85, "#ffffff"), (170, "#0030c0"), (255, "#ff0000")]),
    # Two-tone
    "orange_teal": ("Orange & teal", [(0, "#ff7000"), (127, "#ff7000"), (128, "#00a0a0"), (255, "#00a0a0")]),
    "pink_cyan": ("Pink & cyan", [(0, "#ff2090"), (127, "#ff2090"), (128, "#00e0ff"), (255, "#00e0ff")]),
    "red_green": ("Red & green", [(0, "#ff0000"), (127, "#ff0000"), (128, "#00c000"), (255, "#00c000")]),
    "gold_white": ("Gold & white", [(0, "#ffb000"), (127, "#ffb000"), (128, "#fff8e8"), (255, "#fff8e8")]),
    "purple_gold": ("Purple & gold", [(0, "#6000c0"), (127, "#6000c0"), (128, "#ffc000"), (255, "#ffc000")]),
    "temperature": ("Temperature", [(0, "#0020ff"), (60, "#00c0ff"), (120, "#00ff60"), (170, "#ffff00"), (220, "#ff4000"), (255, "#0020ff")]),
    # 0.4.0 — Classic
    "rgb": ("RGB", [(0, "#ff0000"), (85, "#00ff00"), (170, "#0000ff"), (255, "#ff0000")]),
    "cmy": ("CMY", [(0, "#00ffff"), (85, "#ff00ff"), (170, "#ffff00"), (255, "#00ffff")]),
    "vu_meter": ("VU meter", [(0, "#00c000"), (130, "#a0ff00"), (190, "#ffd000"), (235, "#ff2000"), (255, "#ff0000")]),
    "pastel_rainbow": ("Pastel rainbow", [(0, "#ff9090"), (42, "#ffd090"), (85, "#ffff90"), (128, "#90ff90"), (170, "#90c0ff"), (212, "#d090ff"), (255, "#ff9090")]),
    "deep_rainbow": ("Deep rainbow", [(0, "#c00000"), (51, "#c06000"), (102, "#008000"), (153, "#0000a0"), (204, "#600080"), (255, "#c00000")]),
    # 0.4.0 — Nature
    "rainforest": ("Rainforest", [(0, "#003010"), (70, "#008040"), (130, "#40c080"), (180, "#c0ff60"), (220, "#006050"), (255, "#003010")]),
    "sahara": ("Sahara", [(0, "#c06020"), (90, "#ffb050"), (160, "#ffe0a0"), (220, "#e08030"), (255, "#c06020")]),
    "tundra": ("Tundra", [(0, "#304050"), (80, "#7090a0"), (150, "#d0e0e8"), (210, "#80a090"), (255, "#304050")]),
    "sunflower": ("Sunflower", [(0, "#ffc000"), (100, "#ffe040"), (160, "#804000"), (210, "#40a020"), (255, "#ffc000")]),
    "ocean_sunset": ("Ocean sunset", [(0, "#ff6020"), (70, "#ff3070"), (130, "#8030a0"), (190, "#0050a0"), (255, "#ff6020")]),
    "moss": ("Moss", [(0, "#203000"), (90, "#507020"), (170, "#90b040"), (255, "#203000")]),
    "thunder": ("Thunder clouds", [(0, "#101020"), (100, "#303050"), (170, "#6060a0"), (215, "#e0e0ff"), (255, "#101020")]),
    "poppy": ("Poppy field", [(0, "#ff1000"), (80, "#ff4000"), (140, "#208010"), (200, "#ff0020"), (255, "#ff1000")]),
    "citrus": ("Citrus", [(0, "#ff8000"), (64, "#ffd000"), (128, "#a0ff00"), (192, "#ffb000"), (255, "#ff8000")]),
    "berries": ("Berries", [(0, "#600030"), (80, "#c00050"), (150, "#4020a0"), (210, "#ff4080"), (255, "#600030")]),
    "northern_sky": ("Northern sky", [(0, "#000820"), (70, "#003060"), (130, "#00e0a0"), (180, "#80ff60"), (230, "#4000a0"), (255, "#000820")]),
    # 0.4.0 — Mood
    "midnight": ("Midnight", [(0, "#000010"), (90, "#100040"), (170, "#300070"), (255, "#000010")]),
    "electric": ("Electric", [(0, "#0010ff"), (90, "#00e0ff"), (150, "#ffffff"), (200, "#8000ff"), (255, "#0010ff")]),
    "pop_art": ("Pop art", [(0, "#ff0080"), (64, "#ffe000"), (128, "#00c0ff"), (192, "#ff4000"), (255, "#ff0080")]),
    "champagne": ("Champagne", [(0, "#f0d090"), (100, "#fff0d0"), (180, "#e0b060"), (255, "#f0d090")]),
    "copper": ("Copper", [(0, "#502000"), (90, "#b05020"), (170, "#ff9050"), (255, "#502000")]),
    "jewels": ("Jewels", [(0, "#c00020"), (64, "#0040c0"), (128, "#00a050"), (192, "#8000c0"), (255, "#c00020")]),
    "peach": ("Peach", [(0, "#ff9070"), (100, "#ffc0a0"), (180, "#ffe0c0"), (255, "#ff9070")]),
    "mint": ("Mint", [(0, "#00c090"), (100, "#80ffd0"), (180, "#e0fff0"), (255, "#00c090")]),
    "fire_ice": ("Fire & ice", [(0, "#ff2000"), (64, "#ffa000"), (128, "#ffffff"), (192, "#00a0ff"), (255, "#ff2000")]),
    "dreamy": ("Dreamy", [(0, "#8060ff"), (80, "#ff80d0"), (160, "#80d0ff"), (255, "#8060ff")]),
    "club": ("Club", [(0, "#ff0040"), (60, "#000000"), (128, "#0040ff"), (190, "#000000"), (255, "#ff0040")]),
    # 0.4.0 — Holiday
    "diwali": ("Diwali", [(0, "#ff8000"), (64, "#ffd000"), (128, "#ff0060"), (192, "#c000ff"), (255, "#ff8000")]),
    "mardi_gras": ("Mardi Gras", [(0, "#6000a0"), (85, "#ffc000"), (170, "#00a040"), (255, "#6000a0")]),
    "pride_flag": ("Pride", [(0, "#e40303"), (42, "#ff8c00"), (85, "#ffed00"), (128, "#008026"), (170, "#004dff"), (212, "#750787"), (255, "#e40303")]),
    "lunar_new_year": ("Lunar New Year", [(0, "#d00000"), (100, "#ff2000"), (170, "#ffc000"), (255, "#d00000")]),
    "winter_wonderland": ("Winter wonderland", [(0, "#ffffff"), (64, "#c0e0ff"), (128, "#4080ff"), (192, "#e0f0ff"), (255, "#ffffff")]),
    "harvest": ("Harvest", [(0, "#c04000"), (80, "#ff9000"), (150, "#a06000"), (210, "#806000"), (255, "#c04000")]),
    "independence_day": ("Independence Day", [(0, "#0038b8"), (64, "#ffffff"), (128, "#0038b8"), (192, "#ffffff"), (255, "#0038b8")]),
    # 0.4.0 — Two-tone
    "black_white": ("Black & white", [(0, "#000000"), (127, "#000000"), (128, "#ffffff"), (255, "#ffffff")]),
    "red_white": ("Red & white", [(0, "#ff0000"), (127, "#ff0000"), (128, "#ffffff"), (255, "#ffffff")]),
    "green_white": ("Green & white", [(0, "#00c000"), (127, "#00c000"), (128, "#ffffff"), (255, "#ffffff")]),
    "magenta_lime": ("Magenta & lime", [(0, "#ff00c0"), (127, "#ff00c0"), (128, "#a0ff00"), (255, "#a0ff00")]),
    "blue_yellow": ("Blue & yellow", [(0, "#0040ff"), (127, "#0040ff"), (128, "#ffd000"), (255, "#ffd000")]),
    "warm_cool": ("Warm & cool white", [(0, "#ffb060"), (127, "#ffb060"), (128, "#e0f0ff"), (255, "#e0f0ff")]),
}

_NATURE = {"ocean", "forest", "lava", "fire", "sunset", "sunrise", "ice", "autumn", "aurora", "tropical",
           "deep_sea", "desert", "emerald", "jungle", "lagoon", "coral_reef", "glacier", "volcano", "sakura",
           "lavender", "meadow", "sky", "twilight", "moonlight", "beach", "spring", "summer", "winter", "blue_hour",
           "heat", "rainforest", "sahara", "tundra", "sunflower", "ocean_sunset", "moss", "thunder", "poppy",
           "citrus", "berries", "northern_sky"}
_MOOD = {"pastel", "cyberpunk", "candy", "magenta_dream", "lime_fizz", "rose_gold", "neon", "warm_glow",
         "romance", "relax", "cozy", "embers", "candlelight", "lava_lamp", "galaxy", "nebula", "vaporwave",
         "synthwave", "retro", "unicorn", "bubblegum", "sorbet", "peacock", "toxic", "fairy", "midnight",
         "electric", "pop_art", "champagne", "copper", "jewels", "peach", "mint", "fire_ice", "dreamy", "club"}
_HOLIDAY = {"christmas", "halloween", "christmas_bulbs", "hanukkah", "valentine", "easter", "st_patrick",
            "new_year", "purim", "usa", "flag_il", "diwali", "mardi_gras", "pride_flag", "lunar_new_year",
            "winter_wonderland", "harvest", "independence_day"}
_TWO_TONE = {"red_blue", "orange_teal", "pink_cyan", "red_green", "gold_white", "purple_gold", "grayscale",
             "temperature", "black_white", "red_white", "green_white", "magenta_lime", "blue_yellow", "warm_cool"}


def _category(pid: str) -> str:
    for name, ids in (("Nature", _NATURE), ("Mood", _MOOD), ("Holiday", _HOLIDAY), ("Two-tone", _TWO_TONE)):
        if pid in ids:
            return name
    return "Classic"

# Palettes built from the group's colors (like WLED's "* Color" palettes).
_COLOR_PALETTES = {
    "colors_1": "Color 1",
    "colors_12": "Colors 1 & 2",
    "colors_123": "Colors 1, 2, 3",
    "colors_gradient": "Color gradient",
    "colors_12_fade": "Colors 1 → 2 fade",
}

Sampler = Callable[[float], RGB]


def _stops_from(raw: list) -> Stops:
    stops: Stops = []
    for pos, col in raw:
        stops.append((max(0.0, min(255.0, float(pos))) / 255.0, hex_to_rgb(col)))
    stops.sort(key=lambda s: s[0])
    if not stops:
        stops = [(0.0, (255, 255, 255))]
    return stops


def sample_stops(stops: Stops, x: float) -> RGB:
    x %= 1.0
    if x <= stops[0][0]:
        return stops[0][1]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if x <= p1:
            span = p1 - p0
            return c0 if span <= 0 else blend(c0, c1, (x - p0) / span)
    # Wrap from the last stop back to the first.
    last_p, last_c = stops[-1]
    span = 1.0 - last_p + stops[0][0]
    return last_c if span <= 0 else blend(last_c, stops[0][1], (x - last_p) / span)


def _color_stops(pid: str, colors: list[RGB]) -> Stops:
    c1, c2, c3 = (colors + [(255, 255, 255)] * 3)[:3]
    if pid == "colors_1":
        return [(0.0, c1)]
    if pid == "colors_12":
        return [(0.0, c1), (0.49, c1), (0.5, c2), (0.99, c2), (1.0, c1)]
    if pid == "colors_123":
        return [(0.0, c1), (0.33, c1), (0.34, c2), (0.66, c2), (0.67, c3), (0.99, c3), (1.0, c1)]
    if pid == "colors_12_fade":
        return [(0.0, c1), (0.5, c2), (1.0, c1)]
    return [(0.0, c1), (0.33, c2), (0.66, c3), (1.0, c1)]


class PaletteLibrary:
    def __init__(self, data_dir: Path | None = None):
        self._file = data_dir / "palettes.json" if data_dir else None
        self._builtin = {pid: (name, _stops_from(stops)) for pid, (name, stops) in _BUILTIN.items()}
        self._custom: dict[str, tuple[str, Stops, list]] = {}
        self._load()

    def _load(self) -> None:
        if not self._file or not self._file.exists():
            return
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            for pid, item in data.items():
                self._custom[pid] = (item["name"], _stops_from(item["stops"]), item["stops"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.error("Could not load custom palettes: %s", exc)

    def _save(self) -> None:
        if not self._file:
            return
        data = {pid: {"name": n, "stops": raw} for pid, (n, _s, raw) in self._custom.items()}
        self._file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list(self) -> list[dict]:
        out = []
        for pid, name in _COLOR_PALETTES.items():
            out.append({"id": pid, "name": name, "kind": "colors", "category": "Your colors"})
        order = ["Classic", "Nature", "Mood", "Holiday", "Two-tone"]
        builtin = sorted(self._builtin.items(), key=lambda kv: order.index(_category(kv[0])))
        for pid, (name, stops) in builtin:
            out.append({"id": pid, "name": name, "kind": "builtin", "category": _category(pid),
                        "stops": _stops_json(stops)})
        for pid, (name, stops, _raw) in self._custom.items():
            out.append({"id": pid, "name": name, "kind": "custom", "category": "Custom",
                        "stops": _stops_json(stops)})
        return out

    def exists(self, pid: str) -> bool:
        return pid in _COLOR_PALETTES or pid in self._builtin or pid in self._custom

    def sampler(self, pid: str, colors: list[RGB]) -> Sampler:
        if pid == "rainbow_hsv":
            return lambda x: hsv(x)
        if pid in _COLOR_PALETTES:
            stops = _color_stops(pid, colors)
        elif pid in self._custom:
            stops = self._custom[pid][1]
        else:
            stops = self._builtin.get(pid, self._builtin["rainbow"])[1]
        return lambda x: sample_stops(stops, x)

    def save_custom(self, name: str, stops: list) -> str:
        pid = "custom_" + (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "palette")
        parsed = _stops_from(stops)  # validates
        if len(parsed) < 2:
            raise ValueError("A palette needs at least 2 stops")
        self._custom[pid] = (name, parsed, [[p, c] for p, c in stops])
        self._save()
        return pid

    def delete_custom(self, pid: str) -> bool:
        if pid in self._custom:
            del self._custom[pid]
            self._save()
            return True
        return False


def _stops_json(stops: Stops) -> list:
    return [[round(p * 255), "#{:02x}{:02x}{:02x}".format(*c)] for p, c in stops]
