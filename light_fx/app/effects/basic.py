"""Uniform effects: every light shows the same color at the same time."""
from __future__ import annotations

import math

from ..color import Px, blend, hsv
from . import Ctx, Effect, hash01, noise1, register, smoothstep


@register
class Solid(Effect):
    id, name = "solid", "Solid"
    uniform = True
    static = True
    uses = ("colors",)

    def frame(self, c: Ctx) -> list[Px]:
        return [Px.rgb(c.c1)] * c.n


@register
class Breathe(Effect):
    id, name = "breathe", "Breathe"
    uniform = True
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Depth"}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 1.0)
        lvl = (1 - math.cos(2 * math.pi * f * c.t)) / 2
        floor = (1 - c.intensity) * 0.7
        return [Px.rgb(blend(c.c2, c.c1, floor + (1 - floor) * lvl))] * c.n


@register
class Fade(Effect):
    id, name = "fade", "Fade colors"
    uniform = True
    uses = ("speed", "colors")

    def frame(self, c: Ctx) -> list[Px]:
        cols = [col for col in c.colors if col != (0, 0, 0)] or [c.c1]
        phase = c.t * c.rate(0.02, 0.6) * len(cols)
        i = int(phase) % len(cols)
        col = blend(cols[i], cols[(i + 1) % len(cols)], smoothstep(phase % 1.0))
        return [Px.rgb(col)] * c.n


@register
class ColorCycle(Effect):
    id, name = "color_cycle", "Palette cycle"
    uniform = True
    uses = ("speed", "palette")

    def frame(self, c: Ctx) -> list[Px]:
        return [Px.rgb(c.pal(c.t * c.rate(0.01, 0.5)))] * c.n


@register
class Rainbow(Effect):
    id, name = "rainbow", "Rainbow"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"intensity": "Saturation"}

    def frame(self, c: Ctx) -> list[Px]:
        return [Px.rgb(hsv(c.t * c.rate(0.01, 0.5), 0.4 + 0.6 * c.intensity))] * c.n


@register
class Gradient(Effect):
    id, name = "gradient", "Gradient"
    static = True
    uses = ("intensity", "palette")
    labels = {"intensity": "Offset"}

    def frame(self, c: Ctx) -> list[Px]:
        return [Px.rgb(c.pal(c.intensity + i / max(1, c.n))) for i in range(c.n)]


@register
class Heartbeat(Effect):
    id, name = "heartbeat", "Heartbeat"
    uniform = True
    uses = ("speed", "colors")
    labels = {"speed": "BPM"}
    defaults = {"colors": ["#ff0020", "#000000", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        bpm = 40 + c.speed * 100
        x = (c.t * bpm / 60) % 1.0
        v = math.exp(-((x - 0.05) / 0.05) ** 2) + 0.6 * math.exp(-((x - 0.25) / 0.06) ** 2)
        return [Px.rgb(blend(c.c2, c.c1, min(1.0, v)))] * c.n


@register
class Strobe(Effect):
    id, name = "strobe", "Strobe"
    uniform = True
    sharp = True
    min_interval = 0.15
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Flash length"}
    defaults = {"colors": ["#ffffff", "#000000", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        rate = c.rate(0.5, 6.0)
        duty = 0.1 + 0.4 * c.intensity
        on = (c.t * rate) % 1.0 < duty
        return [Px.rgb(c.c1 if on else c.c2)] * c.n


@register
class Lightning(Effect):
    id, name = "lightning", "Lightning"
    uniform = True
    sharp = True
    min_interval = 0.1
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Storm strength"}
    defaults = {"colors": ["#d8e4ff", "#000008", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        bucket = int(c.t * 8)
        storm = noise1(c.t * c.rate(0.05, 0.6), 3)
        chance = (0.05 + 0.45 * c.intensity) * smoothstep((storm - 0.35) / 0.4)
        on = hash01(bucket, 99) < chance
        level = 0.4 + 0.6 * hash01(bucket, 5)
        return [Px.rgb(c.c1).scaled(level) if on else Px.rgb(c.c2)] * c.n


@register
class PaletteBreathe(Effect):
    id, name = "palette_breathe", "Palette breathe"
    uniform = True
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Depth"}
    defaults = {"palette": "party"}

    def frame(self, c: Ctx) -> list[Px]:
        phase = c.t * c.rate(0.04, 0.8)
        k = int(phase)
        lvl = math.sin(math.pi * (phase % 1.0)) ** 2
        floor = (1 - c.intensity) * 0.6
        # Golden-ratio steps visit the whole palette without repeating soon.
        col = c.pal(k * 0.618034)
        return [Px.rgb(col).scaled(floor + (1 - floor) * lvl)] * c.n


@register
class RandomFade(Effect):
    id, name = "random_fade", "Random fade"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"intensity": "Saturation"}

    def frame(self, c: Ctx) -> list[Px]:
        phase = c.t * c.rate(0.03, 0.8)
        k = int(phase)
        sat = 0.5 + 0.5 * c.intensity
        a = hsv(hash01(k, 31), sat)
        b = hsv(hash01(k + 1, 31), sat)
        return [Px.rgb(blend(a, b, smoothstep(phase % 1.0)))] * c.n


@register
class PaletteJump(Effect):
    id, name = "palette_jump", "Palette jump"
    uniform = True
    sharp = True
    min_interval = 0.3
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Steps"}
    defaults = {"palette": "neon"}

    def frame(self, c: Ctx) -> list[Px]:
        steps = 2 + int(c.intensity * 10)
        k = int(c.t * c.rate(0.2, 3.0))
        return [Px.rgb(c.pal((k % steps) / steps))] * c.n


@register
class Blink(Effect):
    id, name = "blink", "Blink"
    uniform = True
    sharp = True
    min_interval = 0.25
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "On time"}

    def frame(self, c: Ctx) -> list[Px]:
        on = (c.t * c.rate(0.2, 3.0)) % 1.0 < 0.1 + 0.8 * c.intensity
        return [Px.rgb(c.c1 if on else c.c2)] * c.n


@register
class TriFade(Effect):
    id, name = "tri_fade", "Three-color pulse"
    uniform = True
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Depth"}
    defaults = {"colors": ["#ff0040", "#00ff80", "#4060ff"]}

    def frame(self, c: Ctx) -> list[Px]:
        phase = c.t * c.rate(0.05, 1.0)
        col = c.colors[int(phase) % 3]
        if col == (0, 0, 0):
            col = c.c1
        lvl = math.sin(math.pi * (phase % 1.0))
        floor = (1 - c.intensity) * 0.7
        return [Px.rgb(col).scaled(floor + (1 - floor) * lvl)] * c.n


@register
class Glow(Effect):
    id, name = "glow", "Glow"
    uniform = True
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Wobble"}
    defaults = {"speed": 60, "intensity": 90}

    def frame(self, c: Ctx) -> list[Px]:
        """A steady color that drifts gently in brightness and hue, like a lamp."""
        f = c.rate(0.05, 0.8)
        v = 1 - c.intensity * 0.5 * noise1(c.t * f, 41)
        toward = blend(c.c1, c.c3, c.intensity * 0.4 * noise1(c.t * f * 0.6, 43))
        return [Px.rgb(toward).scaled(v)] * c.n
