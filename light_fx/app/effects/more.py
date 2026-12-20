"""More effects across every category (added in 0.4.0)."""
from __future__ import annotations

import math

from ..color import RGB, Px, blend, scale
from . import Ctx, Effect, hash01, noise1, register, smoothstep, tri


def _max(a: RGB, b: RGB) -> RGB:
    return (max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2]))


def _spot(i: int, pos: float, width: float) -> float:
    """Brightness 0..1 of light i for a soft spot centred at pos."""
    return max(0.0, 1.0 - abs(i - pos) / width)


# ---------------------------------------------------------------- basic (uniform)


@register
class PaletteDrift(Effect):
    id, name = "palette_drift", "Palette drift"
    uniform = True
    uses = ("speed", "palette")
    defaults = {"palette": "sunset", "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        """Wanders back and forth through the palette instead of looping it."""
        x = noise1(c.t * c.rate(0.02, 0.5), 301) * 1.5 + c.t * c.rate(0.002, 0.03)
        return [Px.rgb(c.pal(x))] * c.n


@register
class Flicker(Effect):
    id, name = "flicker", "Faulty bulb"
    uniform = True
    sharp = True
    min_interval = 0.2
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Faults"}
    defaults = {"colors": ["#ffc070", "#000000", "#000000"], "speed": 150, "intensity": 70}

    def frame(self, c: Ctx) -> list[Px]:
        bucket = int(c.t * c.rate(2.0, 12.0))
        fault = hash01(bucket, 302) < 0.05 + 0.5 * c.intensity
        v = 0.05 + 0.3 * hash01(bucket, 303) if fault else 1.0
        return [Px.rgb(c.c1).scaled(v)] * c.n


@register
class ColorSteps(Effect):
    id, name = "color_steps", "Color steps"
    uniform = True
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Fade time"}
    defaults = {"colors": ["#ff0000", "#00ff40", "#2040ff"], "speed": 80, "intensity": 60}

    def frame(self, c: Ctx) -> list[Px]:
        """Holds each of the three colors, then fades to the next."""
        ph = c.t * c.rate(0.05, 1.0)
        k, x = int(ph), ph % 1.0
        fade = 0.05 + 0.9 * c.intensity
        s = smoothstep((x - (1 - fade)) / fade)
        cols = c.colors
        return [Px.rgb(blend(cols[k % 3], cols[(k + 1) % 3], s))] * c.n


# ---------------------------------------------------------------- motion


@register
class BouncingBalls(Effect):
    id, name = "bouncing_balls", "Bouncing balls"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Balls"}
    defaults = {"palette": "rainbow", "speed": 120, "intensity": 90}

    def frame(self, c: Ctx) -> list[Px]:
        balls = 1 + int(c.intensity * 3)
        out: list[RGB] = [(0, 0, 0)] * c.n
        for b in range(balls):
            period = (1.2 + hash01(b, 311)) / c.rate(0.3, 3.0)
            ph = (c.t / period + hash01(b, 312)) % 1.0
            height = 1 - (2 * ph - 1) ** 2  # gravity: a parabola between bounces
            pos = height * (c.n - 1)
            col = c.pal(b / balls)
            for i in range(c.n):
                v = _spot(i, pos, 1.0)
                if v > 0:
                    out[i] = _max(out[i], scale(col, v))
        return [Px.rgb(x) for x in out]


@register
class PingPong(Effect):
    id, name = "ping_pong", "Ping-pong"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Dot size"}
    defaults = {"colors": ["#ff0040", "#00a0ff", "#000000"], "speed": 110}

    def frame(self, c: Ctx) -> list[Px]:
        """Two dots in colors 1 and 2 bounce end to end and cross in the middle."""
        pos = tri(c.t * c.rate(0.05, 1.0)) * (c.n - 1)
        width = 0.6 + 1.5 * c.intensity
        return [Px.rgb(_max(scale(c.c1, _spot(i, pos, width)),
                            scale(c.c2, _spot(i, c.n - 1 - pos, width)))) for i in range(c.n)]


@register
class FillDrain(Effect):
    id, name = "fill_drain", "Fill & drain"
    category = "Motion"
    uses = ("speed", "colors")
    defaults = {"colors": ["#00ff80", "#000000", "#000000"], "speed": 90}

    def frame(self, c: Ctx) -> list[Px]:
        """Lights fill up one by one in color 1, hold, then empty the same way."""
        total = 2 * c.n + 2
        s = (c.t * c.rate(0.3, 5.0)) % total
        out = []
        for i in range(c.n):
            if s < c.n + 1:
                v = max(0.0, min(1.0, s - i))
            else:
                v = 1 - max(0.0, min(1.0, s - (c.n + 1) - i))
            out.append(Px.rgb(blend(c.c2, c.c1, v)))
        return out


@register
class TwoColorWave(Effect):
    id, name = "two_color_wave", "Two-color wave"
    category = "Motion"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Waves"}
    defaults = {"colors": ["#ff3000", "#0040ff", "#000000"], "speed": 90}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 1.0)
        k = 0.08 + 0.4 * c.intensity
        return [Px.rgb(blend(c.c1, c.c2, 0.5 + 0.5 * math.sin(2 * math.pi * (c.t * f - i * k))))
                for i in range(c.n)]


@register
class Wanderer(Effect):
    id, name = "wanderer", "Wanderer"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Size"}
    defaults = {"palette": "aurora", "speed": 100}

    def frame(self, c: Ctx) -> list[Px]:
        """A glowing spot drifts back and forth at random, slowly changing color."""
        x = max(0.0, min(1.0, noise1(c.t * c.rate(0.05, 1.0), 321) * 1.4 - 0.2))
        pos = x * (c.n - 1)
        col = c.pal(c.t * 0.02)
        width = 0.6 + 1.5 * c.intensity
        return [Px.rgb(scale(col, 0.05 + 0.95 * _spot(i, pos, width))) for i in range(c.n)]


@register
class StrobeChase(Effect):
    id, name = "strobe_chase", "Strobe chase"
    category = "Motion"
    sharp = True
    min_interval = 0.25
    uses = ("speed", "colors")
    defaults = {"colors": ["#ffffff", "#000000", "#000000"], "speed": 150}

    def frame(self, c: Ctx) -> list[Px]:
        lit = int(c.t * c.rate(1.0, 12.0)) % c.n
        return [Px.rgb(c.c1 if i == lit else c.c2) for i in range(c.n)]


@register
class BreathingWave(Effect):
    id, name = "breathing_wave", "Breathing wave"
    category = "Motion"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Offset"}
    defaults = {"palette": "ocean", "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        """Each light breathes a little after the one before it."""
        f = c.rate(0.03, 0.6)
        out = []
        for i in range(c.n):
            ph = c.t * f - i * (0.05 + 0.3 * c.intensity)
            v = 0.08 + 0.92 * (1 - math.cos(2 * math.pi * ph)) / 2
            out.append(Px.rgb(c.pal(i / c.n)).scaled(v))
        return out


# ---------------------------------------------------------------- nature


@register
class Sunbeams(Effect):
    id, name = "sunbeams", "Sun through leaves"
    category = "Nature"
    uses = ("speed", "intensity")
    labels = {"intensity": "Sun"}
    defaults = {"speed": 60}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 1.0)
        out = []
        for i in range(c.n):
            n1 = noise1(c.t * f + i * 3.7, 331)
            n2 = noise1(c.t * f * 2.3 + i * 1.3, 332)
            s = smoothstep(n1 * 1.6 - 0.8 + c.intensity * 0.8)
            out.append(Px.rgb(blend((20, 90, 10), (255, 220, 140), s)).scaled(0.4 + 0.6 * n2))
        return out


@register
class Waterfall(Effect):
    id, name = "waterfall", "Waterfall"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Foam"}
    defaults = {"palette": "lagoon", "speed": 120}

    def frame(self, c: Ctx) -> list[Px]:
        """Water colors with white foam streaks running down the lights."""
        f = c.rate(0.2, 3.0)
        out = []
        for i in range(c.n):
            foam = smoothstep(noise1(c.t * f - i * 0.8, 341) * 2.2 - 1.2)
            base = c.pal(noise1(c.t * 0.3 + i * 0.9, 342))
            out.append(Px.rgb(blend(base, (255, 255, 255), foam * (0.3 + 0.7 * c.intensity))))
        return out


@register
class Frost(Effect):
    id, name = "frost", "Frost"
    category = "Nature"
    uses = ("speed", "intensity")
    labels = {"intensity": "Glints"}
    defaults = {"speed": 80}

    def frame(self, c: Ctx) -> list[Px]:
        """Slow icy shimmer with bright glints now and then."""
        f = c.rate(0.1, 2.0)
        out = []
        for i in range(c.n):
            col = blend((0, 40, 120), (160, 220, 255), noise1(c.t * f * 0.3 + i * 2.1, 351))
            ph = c.t * f * 2 + hash01(i, 352) * 10
            slot = int(ph)
            if hash01(i, slot, 353) < 0.05 + 0.3 * c.intensity:
                col = blend(col, (255, 255, 255), math.exp(-(ph - slot) * 4))
            out.append(Px.rgb(col))
        return out


@register
class Jellyfish(Effect):
    id, name = "jellyfish", "Jellyfish"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Glow"}
    defaults = {"palette": "fairy", "speed": 60, "intensity": 180}

    def frame(self, c: Ctx) -> list[Px]:
        """Soft pastel glows that pulse slowly in deep blue water."""
        f = c.rate(0.03, 0.6)
        out = []
        for i in range(c.n):
            pulse = smoothstep(tri(c.t * f + hash01(i, 361)))
            col = c.pal(noise1(c.t * f * 0.2 + i * 0.7, 362))
            out.append(Px.rgb(blend((0, 5, 30), col, pulse * (0.4 + 0.6 * c.intensity))))
        return out


@register
class Tide(Effect):
    id, name = "tide", "Tide"
    category = "Nature"
    uses = ("speed", "palette")
    defaults = {"palette": "ocean", "speed": 60}

    def frame(self, c: Ctx) -> list[Px]:
        """Water washes in over the lights from the first one, then ebbs."""
        level = tri(c.t * c.rate(0.02, 0.4)) * (c.n + 1)
        dry = scale(c.pal(0.05), 0.08)
        out = []
        for i in range(c.n):
            wet = smoothstep(level - i)
            water = c.pal(0.45 + 0.1 * math.sin(c.t + i))
            foam = max(0.0, 1 - abs(level - i - 0.5) * 2)
            col = blend(blend(dry, water, wet), (255, 255, 255), foam * 0.7)
            out.append(Px.rgb(col))
        return out


# ---------------------------------------------------------------- party


@register
class ColorBomb(Effect):
    id, name = "color_bomb", "Color bomb"
    category = "Party"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Flash"}
    defaults = {"palette": "party", "speed": 110, "intensity": 160}

    def frame(self, c: Ctx) -> list[Px]:
        """Each beat a new color bursts out from the middle lights."""
        pos = c.t * c.rate(0.2, 2.0)
        k, x = int(pos), pos % 1.0
        center = (c.n - 1) / 2
        radius = x * (c.n / 2 + 1) * 1.5
        new, old = c.pal(hash01(k, 371)), c.pal(hash01(k - 1, 371))
        out = []
        for i in range(c.n):
            d = abs(i - center)
            col = blend(old, new, smoothstep((radius - d) * 1.5))
            front = max(0.0, 1 - abs(radius - d)) * c.intensity
            out.append(Px.rgb(blend(col, (255, 255, 255), front * 0.8)))
        return out


@register
class Equalizer(Effect):
    id, name = "equalizer", "Equalizer"
    category = "Party"
    uses = ("speed", "intensity", "palette")
    labels = {"speed": "BPM", "intensity": "Bass"}
    defaults = {"palette": "vu_meter", "speed": 120, "intensity": 150}

    def frame(self, c: Ctx) -> list[Px]:
        """Each light jumps like a music level meter, with a beat on top."""
        bpm = 60 + c.speed * 100
        beat = math.exp(-((c.t * bpm / 60) % 1.0) * 4) * c.intensity
        f = c.rate(0.5, 4.0)
        out = []
        for i in range(c.n):
            v = max(0.05, min(0.95, 0.1 + 0.7 * noise1(c.t * f + i * 5.3, 381) + 0.4 * beat))
            out.append(Px.rgb(c.pal(v * 0.95)).scaled(v))
        return out


@register
class Kaleidoscope(Effect):
    id, name = "kaleidoscope", "Kaleidoscope"
    category = "Party"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Detail"}
    defaults = {"palette": "vaporwave", "speed": 90}

    def frame(self, c: Ctx) -> list[Px]:
        """A palette pattern mirrored around the middle light, always morphing."""
        f = c.rate(0.05, 1.0)
        center = (c.n - 1) / 2
        drift = noise1(c.t * f * 0.5, 391) * 2 + c.t * f * 0.1
        out = []
        for i in range(c.n):
            d = abs(i - center) / max(1.0, center)
            out.append(Px.rgb(c.pal(drift + d * (0.3 + c.intensity))))
        return out


# ---------------------------------------------------------------- holiday


@register
class FlagWave(Effect):
    id, name = "flag_wave", "Flag wave"
    category = "Holiday"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Ripple"}
    defaults = {"colors": ["#0038b8", "#ffffff", "#0038b8"], "speed": 80}

    def frame(self, c: Ctx) -> list[Px]:
        """Colors 1, 2, 3 in three bands across the lights, rippling like a flag."""
        f = c.rate(0.1, 1.0)
        out = []
        for i in range(c.n):
            band = c.colors[min(2, i * 3 // c.n)]
            wave = 1 - (0.1 + 0.5 * c.intensity) * (0.5 + 0.5 * math.sin(2 * math.pi * (c.t * f - i * 0.15)))
            out.append(Px.rgb(band).scaled(wave))
        return out


@register
class Hearts(Effect):
    id, name = "hearts", "Hearts"
    category = "Holiday"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Out of step"}
    defaults = {"colors": ["#ff0030", "#ff70b0", "#000000"], "speed": 70, "intensity": 120}

    def frame(self, c: Ctx) -> list[Px]:
        """Every light beats like a heart, in red and pink, a little out of step."""
        f = c.rate(0.5, 2.0)
        out = []
        for i in range(c.n):
            x = (c.t * f + hash01(i, 401) * c.intensity) % 1.0
            v = 0.2 + 0.8 * max(math.exp(-(x / 0.06) ** 2), 0.7 * math.exp(-((x - 0.22) / 0.06) ** 2))
            out.append(Px.rgb(blend(c.c1, c.c2, hash01(i, 402))).scaled(v))
        return out


@register
class ChristmasChase(Effect):
    id, name = "christmas_chase", "Christmas chase"
    category = "Holiday"
    sharp = True
    min_interval = 0.3
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Sparkle"}
    defaults = {"colors": ["#ff0000", "#00b000", "#ffffff"], "speed": 80, "intensity": 100}

    def frame(self, c: Ctx) -> list[Px]:
        """Colors 1 and 2 swap places step by step, with color 3 sparkles."""
        step = int(c.t * c.rate(0.3, 4.0))
        bucket = int(c.t * 6)
        out = []
        for i in range(c.n):
            col = c.c1 if (i + step) % 2 == 0 else c.c2
            if hash01(i, bucket, 411) < 0.1 * c.intensity:
                col = c.c3
            out.append(Px.rgb(col))
        return out


# ---------------------------------------------------------------- white


@register
class WhiteChase(Effect):
    id, name = "white_chase", "White chase"
    category = "White"
    uses = ("speed", "intensity")
    labels = {"intensity": "Size"}
    defaults = {"speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        """A bright warm spot travels over dim cool white."""
        pos = (c.t * c.rate(0.05, 1.5)) % c.n
        width = 0.7 + 1.5 * c.intensity
        out = []
        for i in range(c.n):
            d = min(abs(i - pos), c.n - abs(i - pos))
            v = max(0.0, 1 - d / width)
            out.append(Px.white(6000 - 3800 * v, 40 + 215 * v))
        return out


@register
class OldBulb(Effect):
    id, name = "old_bulb", "Old bulb"
    category = "White"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"intensity": "Brownouts"}
    defaults = {"speed": 100, "intensity": 120}

    def frame(self, c: Ctx) -> list[Px]:
        """Warm tungsten glow that sags and recovers now and then."""
        n = noise1(c.t * c.rate(0.1, 2.0), 421)
        dip = smoothstep((n - 0.65) / 0.35) * c.intensity
        return [Px.white(2000 + 500 * (1 - dip), 255 * (1 - 0.6 * dip))] * c.n


@register
class WhiteBreatheWave(Effect):
    id, name = "white_breathe_wave", "White breathing wave"
    category = "White"
    uses = ("speed", "intensity")
    labels = {"intensity": "Temperature (warm → cool)"}
    defaults = {"speed": 60, "intensity": 40}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.03, 0.6)
        kelvin = 2200 + 4300 * c.intensity
        out = []
        for i in range(c.n):
            v = (1 - math.cos(2 * math.pi * (c.t * f - i * 0.15))) / 2
            out.append(Px.white(kelvin, 255 * (0.2 + 0.8 * v)))
        return out
