"""Spatial effects that move across the lights in group order."""
from __future__ import annotations

import math

from ..color import Px, blend, hsv
from . import Ctx, Effect, hash01, register, smoothstep, tri


def _circ_dist(a: float, b: float, n: int) -> float:
    d = abs(a - b) % n
    return min(d, n - d)


@register
class RainbowSpread(Effect):
    id, name = "rainbow_spread", "Rainbow spread"
    category = "Motion"
    uses = ("speed", "intensity")
    labels = {"intensity": "Spread"}

    def frame(self, c: Ctx) -> list[Px]:
        base = c.t * c.rate(0.01, 0.5)
        spread = 0.1 + 0.9 * c.intensity
        return [Px.rgb(hsv(base + spread * i / c.n)) for i in range(c.n)]


@register
class PaletteSpread(Effect):
    id, name = "palette_spread", "Palette flow"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Spread"}
    defaults = {"palette": "party"}

    def frame(self, c: Ctx) -> list[Px]:
        base = c.t * c.rate(0.01, 0.5)
        spread = 0.1 + 0.9 * c.intensity
        return [Px.rgb(c.pal(base + spread * i / c.n)) for i in range(c.n)]


@register
class Chase(Effect):
    id, name = "chase", "Chase"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Width"}

    def frame(self, c: Ctx) -> list[Px]:
        pos = (c.t * c.rate(0.05, 2.0) * c.n) % c.n
        width = 0.6 + 2.0 * c.intensity
        out = []
        for i in range(c.n):
            v = max(0.0, 1 - _circ_dist(i, pos, c.n) / width)
            out.append(Px.rgb(blend(c.c2, c.c1, v)))
        return out


@register
class TheaterChase(Effect):
    id, name = "theater_chase", "Theater chase"
    category = "Motion"
    sharp = True
    min_interval = 0.3
    uses = ("speed", "colors")

    def frame(self, c: Ctx) -> list[Px]:
        step = int(c.t * c.rate(0.5, 6.0))
        return [Px.rgb(c.c1 if (i + step) % 3 == 0 else c.c2) for i in range(c.n)]


@register
class Wipe(Effect):
    id, name = "wipe", "Color wipe"
    category = "Motion"
    uses = ("speed", "colors")

    def frame(self, c: Ctx) -> list[Px]:
        phase = (c.t * c.rate(0.03, 1.0)) % 2.0
        pos = (phase % 1.0) * (c.n + 1)
        fg, bg = (c.c1, c.c2) if phase < 1.0 else (c.c2, c.c1)
        return [Px.rgb(blend(bg, fg, max(0.0, min(1.0, pos - i)))) for i in range(c.n)]


@register
class Scan(Effect):
    id, name = "scan", "Scanner"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Tail"}
    defaults = {"colors": ["#ff0000", "#000000", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        x = tri(c.t * c.rate(0.05, 1.0)) * max(0, c.n - 1)
        width = 0.6 + 2.0 * c.intensity
        return [Px.rgb(blend(c.c2, c.c1, max(0.0, 1 - abs(i - x) / width))) for i in range(c.n)]


@register
class Police(Effect):
    id, name = "police", "Police"
    category = "Motion"
    sharp = True
    min_interval = 0.2
    uses = ("speed",)

    def frame(self, c: Ctx) -> list[Px]:
        step = int(c.t * c.rate(0.8, 5.0))
        red, blue, off = (255, 0, 0), (0, 0, 255), (0, 0, 0)
        if c.n == 1:
            return [Px.rgb(red if step % 2 == 0 else blue)]
        half = c.n / 2
        out = []
        for i in range(c.n):
            if i < half:
                out.append(Px.rgb(red if step % 2 == 0 else off))
            else:
                out.append(Px.rgb(blue if step % 2 == 1 else off))
        return out


@register
class Meteor(Effect):
    id, name = "meteor", "Meteor"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Tail"}
    defaults = {"palette": "ice"}

    def frame(self, c: Ctx) -> list[Px]:
        tail = 0.5 + 3.0 * c.intensity
        span = c.n + tail * 3
        x = (c.t * c.rate(0.05, 1.5) * span) % span
        out = []
        for i in range(c.n):
            d = x - i
            v = math.exp(-d / tail) if d >= 0 else 0.0
            out.append(Px.rgb(c.pal(i / c.n)).scaled(v))
        return out


def _brighter(a: tuple, b: tuple) -> tuple:
    return (max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2]))


@register
class Running(Effect):
    id, name = "running", "Running lights"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Waves"}

    def frame(self, c: Ctx) -> list[Px]:
        waves = 0.5 + 2.5 * c.intensity
        ph = c.t * c.rate(0.05, 1.5)
        return [
            Px.rgb(blend(c.c2, c.c1, (1 + math.sin(2 * math.pi * (waves * i / c.n - ph))) / 2))
            for i in range(c.n)
        ]


@register
class DualScan(Effect):
    id, name = "dual_scan", "Dual scanner"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Tail"}
    defaults = {"colors": ["#ff0040", "#000000", "#0080ff"]}

    def frame(self, c: Ctx) -> list[Px]:
        span = max(0, c.n - 1)
        x = tri(c.t * c.rate(0.05, 1.0)) * span
        width = 0.6 + 2.0 * c.intensity
        out = []
        for i in range(c.n):
            a = max(0.0, 1 - abs(i - x) / width)
            b = max(0.0, 1 - abs(i - (span - x)) / width)
            col = _brighter(blend(c.c2, c.c1, a), blend(c.c2, c.c3, b))
            out.append(Px.rgb(col))
        return out


@register
class Juggle(Effect):
    id, name = "juggle", "Juggle"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Balls"}
    defaults = {"palette": "rainbow"}

    def frame(self, c: Ctx) -> list[Px]:
        balls = 2 + int(c.intensity * 4)
        f = c.rate(0.04, 0.8)
        span = max(0, c.n - 1)
        out = [(0, 0, 0)] * c.n
        for k in range(balls):
            x = (0.5 - 0.5 * math.cos(2 * math.pi * c.t * f * (1 + 0.37 * k) + k)) * span
            col = c.pal(k / balls + c.t * 0.02)
            for i in range(c.n):
                v = max(0.0, 1 - abs(i - x) / 0.9)
                if v > 0:
                    out[i] = _brighter(out[i], tuple(int(ch * v) for ch in col))
        return [Px.rgb(col) for col in out]


@register
class Sinelon(Effect):
    id, name = "sinelon", "Sinelon"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Tail"}
    defaults = {"palette": "rainbow"}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 1.0)
        span = max(0, c.n - 1)
        x = (0.5 - 0.5 * math.cos(2 * math.pi * c.t * f)) * span
        width = 0.6 + 2.5 * c.intensity
        col = c.pal(c.t * f * 0.25)
        return [Px.rgb(col).scaled(max(0.0, 1 - abs(i - x) / width)) for i in range(c.n)]


@register
class TriChase(Effect):
    id, name = "tri_chase", "Three-color chase"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Block size"}
    defaults = {"colors": ["#ff0000", "#ffffff", "#0000ff"]}

    def frame(self, c: Ctx) -> list[Px]:
        size = 1 + int(c.intensity * 3)
        pos = c.t * c.rate(0.3, 4.0)
        k, frac = int(pos), smoothstep((pos % 1.0) * 3)  # quick move, then hold
        out = []
        for i in range(c.n):
            a = c.colors[((i + k) // size) % 3]
            b = c.colors[((i + k + 1) // size) % 3]
            out.append(Px.rgb(blend(a, b, frac)))
        return out


@register
class ColorWaves(Effect):
    id, name = "color_waves", "Color waves"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Spread"}
    defaults = {"palette": "ocean"}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.02, 0.6)
        spread = 0.15 + 0.85 * c.intensity
        out = []
        for i in range(c.n):
            x = i / c.n
            hue = c.t * f + spread * x + 0.15 * math.sin(2 * math.pi * (c.t * f * 0.7 + x))
            v = 0.35 + 0.65 * (1 + math.sin(2 * math.pi * (c.t * f * 1.3 - spread * x * 1.5))) / 2
            out.append(Px.rgb(c.pal(hue)).scaled(v))
        return out


@register
class Pride(Effect):
    id, name = "pride", "Pride"
    category = "Motion"
    uses = ("speed", "intensity")
    labels = {"intensity": "Spread"}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.02, 0.5)
        spread = 0.2 + 0.8 * c.intensity
        out = []
        for i in range(c.n):
            x = i / c.n
            h = c.t * f + spread * x + 0.1 * math.sin(2 * math.pi * c.t * f * 0.3)
            s = 0.75 + 0.25 * math.sin(2 * math.pi * (c.t * f * 0.9 + x))
            v = 0.45 + 0.55 * (1 + math.sin(2 * math.pi * (c.t * f * 1.7 + x * 2))) / 2
            out.append(Px.rgb(hsv(h, s, v)))
        return out


@register
class Lighthouse(Effect):
    id, name = "lighthouse", "Lighthouse"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Beam width"}
    defaults = {"colors": ["#fff4d0", "#0a0a20", "#000000"], "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        pos = (c.t * c.rate(0.03, 0.8) * c.n) % c.n
        width = 0.4 + 1.6 * c.intensity
        out = []
        for i in range(c.n):
            d = _circ_dist(i, pos, c.n) / width
            out.append(Px.rgb(blend(c.c2, c.c1, math.exp(-d * d * 2))))
        return out


@register
class Plasma(Effect):
    id, name = "plasma", "Plasma"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Scale"}
    defaults = {"palette": "cyberpunk"}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.03, 0.8)
        k = 0.3 + 1.5 * c.intensity
        out = []
        for i in range(c.n):
            x = i * k
            v = (
                math.sin(x + c.t * f * 6.3)
                + math.sin(0.7 * x - c.t * f * 4.1)
                + math.sin(1.3 * x + c.t * f * 2.7 + math.sin(c.t * f))
            )
            out.append(Px.rgb(c.pal(v / 6 + 0.5 + c.t * f * 0.1)))
        return out


@register
class Ripple(Effect):
    id, name = "ripple", "Ripple"
    category = "Motion"
    uses = ("speed", "intensity", "palette", "colors")
    labels = {"intensity": "Ring size"}
    defaults = {"palette": "ice", "colors": ["#ffffff", "#000010", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        period = 1.0 / c.rate(0.1, 1.0)
        out = [c.c2] * c.n
        for back in range(2):  # current ripple and the one fading out
            k = int(c.t / period) - back
            age = (c.t - k * period) / period
            center = hash01(k, 51) * max(0, c.n - 1)
            col = c.pal(hash01(k, 52))
            radius = age * (1.5 + c.n * (0.4 + 0.6 * c.intensity))
            fade = (1 - age / 2) ** 2
            for i in range(c.n):
                ring = max(0.0, 1 - abs(abs(i - center) - radius) / 1.2)
                if ring > 0:
                    out[i] = _brighter(out[i], tuple(int(ch * ring * fade) for ch in col))
        return [Px.rgb(col) for col in out]


@register
class PaletteRotate(Effect):
    id, name = "palette_rotate", "Palette rotate"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Hold"}
    defaults = {"palette": "tropical"}

    def frame(self, c: Ctx) -> list[Px]:
        """Each light shows its own palette color; the colors step one light along."""
        pos = c.t * c.rate(0.1, 2.0)
        k = int(pos)
        hold = 0.2 + 0.75 * c.intensity  # share of each step spent standing still
        frac = smoothstep(max(0.0, (pos % 1.0) - hold) / (1 - hold))
        return [
            Px.rgb(blend(c.pal((i + k) / c.n), c.pal((i + k + 1) / c.n), frac)) for i in range(c.n)
        ]


@register
class Alternate(Effect):
    id, name = "alternate", "Alternate"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Sharpness"}
    defaults = {"colors": ["#ff0060", "#000000", "#00c0ff"]}

    def frame(self, c: Ctx) -> list[Px]:
        """Odd and even lights swap between colors 1 and 3."""
        s = (1 + math.sin(2 * math.pi * c.t * c.rate(0.05, 2.0))) / 2
        k = 1 + 8 * c.intensity  # steeper curve = harder switch
        s = 1 / (1 + math.exp(-k * (s - 0.5) * 2))
        a, b = blend(c.c3, c.c1, s), blend(c.c1, c.c3, s)
        return [Px.rgb(a if i % 2 == 0 else b) for i in range(c.n)]
