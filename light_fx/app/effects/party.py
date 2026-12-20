"""Party and holiday effects."""
from __future__ import annotations

import math

from ..color import Px, blend, hsv
from . import Ctx, Effect, hash01, noise1, register, smoothstep


@register
class Disco(Effect):
    id, name = "disco", "Disco"
    category = "Party"
    sharp = True
    min_interval = 0.25
    uses = ("speed", "intensity", "palette")
    labels = {"speed": "BPM", "intensity": "Changes per beat"}
    defaults = {"palette": "party", "speed": 120}

    def frame(self, c: Ctx) -> list[Px]:
        beat = int(c.t * (60 + c.speed * 100) / 60)
        out = []
        for i in range(c.n):
            # Each beat, some lights jump to a new palette color; the rest hold.
            last = beat
            while last > 0 and hash01(i, last, 201) > 0.25 + 0.75 * c.intensity and beat - last < 8:
                last -= 1
            out.append(Px.rgb(c.pal(hash01(i, last, 202))))
        return out


@register
class Beat(Effect):
    id, name = "beat", "Beat pulse"
    category = "Party"
    uniform = True
    min_interval = 0.2
    uses = ("speed", "intensity", "palette")
    labels = {"speed": "BPM", "intensity": "Punch"}
    defaults = {"palette": "neon", "speed": 120, "intensity": 180}

    def frame(self, c: Ctx) -> list[Px]:
        pos = c.t * (60 + c.speed * 100) / 60
        beat, x = int(pos), pos % 1.0
        decay = 2 + 8 * c.intensity
        v = 0.15 + 0.85 * math.exp(-x * decay)
        return [Px.rgb(c.pal(beat * 0.618034)).scaled(v)] * c.n


@register
class Fireworks(Effect):
    id, name = "fireworks", "Fireworks"
    category = "Party"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Bursts"}
    defaults = {"palette": "party", "speed": 110}

    def frame(self, c: Ctx) -> list[Px]:
        rate = c.rate(0.2, 2.0)
        slot_len = 1.0 / rate
        out = [(0, 0, 0)] * c.n
        k = int(c.t / slot_len)
        bursts = 1 + int(c.intensity * 2)
        for back in range(3):  # bursts fade over ~3 slots
            s = k - back
            for b in range(bursts):
                if hash01(s, b, 211) > 0.55 + 0.4 * c.intensity:
                    continue
                start = (s + hash01(s, b, 212) * 0.8) * slot_len
                age = (c.t - start) / (slot_len * 2.5)
                if not 0 <= age < 1:
                    continue
                center = hash01(s, b, 213) * max(0, c.n - 1)
                col = c.pal(hash01(s, b, 214))
                flash = 1.0 if age < 0.06 else (1 - age) ** 2
                radius = 0.6 + 1.8 * smoothstep(age * 3)
                for i in range(c.n):
                    d = abs(i - center)
                    if d > radius:
                        continue
                    hot = blend(col, (255, 255, 255), max(0.0, 1 - age * 10))
                    v = flash * (1 - d / (radius + 0.5))
                    px = tuple(int(ch * v) for ch in hot)
                    out[i] = tuple(max(a, b2) for a, b2 in zip(out[i], px))
        return [Px.rgb(col) for col in out]


@register
class Confetti(Effect):
    id, name = "confetti", "Confetti"
    category = "Party"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Density"}
    defaults = {"palette": "candy", "speed": 140}

    def frame(self, c: Ctx) -> list[Px]:
        rate = c.rate(0.3, 3.0)
        out = []
        for i in range(c.n):
            ph = c.t * rate + hash01(i, 221)
            slot = int(ph)
            v, col = 0.0, (0, 0, 0)
            for back in range(3):
                s = slot - back
                if hash01(i, s, 222) < 0.2 + 0.6 * c.intensity:
                    age = ph - s
                    v = math.exp(-age * 1.4)
                    col = c.pal(hash01(i, s, 223))
                    break
            out.append(Px.rgb(col).scaled(v))
        return out


@register
class Rave(Effect):
    id, name = "rave", "Rave"
    category = "Party"
    sharp = True
    min_interval = 0.2
    uses = ("speed", "intensity")
    labels = {"intensity": "Saturation"}
    defaults = {"speed": 170}

    def frame(self, c: Ctx) -> list[Px]:
        """Hard hue jumps, opposite colors on neighbouring lights."""
        step = int(c.t * c.rate(0.8, 6.0))
        base = hash01(step, 231)
        sat = 0.6 + 0.4 * c.intensity
        return [Px.rgb(hsv(base + (0.5 if i % 2 else 0.0), sat)) for i in range(c.n)]


@register
class HueWheel(Effect):
    id, name = "hue_wheel", "Color wheel"
    category = "Party"
    uses = ("speed", "intensity")
    labels = {"intensity": "Saturation"}

    def frame(self, c: Ctx) -> list[Px]:
        """The lights are spread evenly round the color wheel, which turns."""
        base = c.t * c.rate(0.01, 0.5)
        sat = 0.5 + 0.5 * c.intensity
        return [Px.rgb(hsv(base + i / c.n, sat)) for i in range(c.n)]


# ---------------------------------------------------------------- holidays


@register
class CandyCane(Effect):
    id, name = "candy_cane", "Candy cane"
    category = "Holiday"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Stripe width"}
    defaults = {"colors": ["#ff0000", "#ffffff", "#000000"], "speed": 60}

    def frame(self, c: Ctx) -> list[Px]:
        width = 1 + 2 * c.intensity
        pos = c.t * c.rate(0.1, 2.0)
        out = []
        for i in range(c.n):
            # Square-ish wave with soft edges: color 1 stripes, then color 2.
            s = smoothstep(0.5 - 2 * math.sin(math.pi * (i + pos) / width))
            out.append(Px.rgb(blend(c.c1, c.c2, s)))
        return out


@register
class HolidayTwinkle(Effect):
    id, name = "holiday_twinkle", "Holiday lights"
    category = "Holiday"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Twinkle"}
    defaults = {"palette": "christmas_bulbs", "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        """Old-fashioned colored bulbs that slowly swap colors and twinkle."""
        f = c.rate(0.02, 0.5)
        out = []
        for i in range(c.n):
            ph = c.t * f + hash01(i, 241)
            k = int(ph)
            a = c.pal(hash01(i, k, 242))
            b = c.pal(hash01(i, k + 1, 242))
            col = blend(a, b, smoothstep((ph % 1.0 - 0.8) / 0.2))
            tw = 1 - c.intensity * 0.6 * smoothstep(noise1(c.t * f * 12 + i * 4.1, 243) * 1.6 - 0.6)
            out.append(Px.rgb(col).scaled(tw))
        return out


@register
class Hanukkah(Effect):
    id, name = "hanukkah", "Hanukkah candles"
    category = "Holiday"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Candles lit", "speed": "Flicker"}
    defaults = {"colors": ["#ffb040", "#001050", "#000000"], "intensity": 255, "speed": 130}

    def frame(self, c: Ctx) -> list[Px]:
        """Lit lights flicker like candles; the rest glow deep blue (color 2)."""
        lit = max(1, round(c.intensity * c.n))
        f = c.rate(0.5, 5.0)
        out = []
        for i in range(c.n):
            if i >= lit:
                out.append(Px.rgb(c.c2))
                continue
            n1 = noise1(c.t * f, i * 17 + 1)
            n2 = noise1(c.t * f * 2.9, i * 17 + 2)
            flick = 1 - 0.45 * (0.6 * n1 + 0.4 * n2)
            out.append(Px.rgb(c.c1).scaled(flick))
        return out


@register
class Spooky(Effect):
    id, name = "spooky", "Spooky"
    category = "Holiday"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Scares"}
    defaults = {"palette": "halloween", "speed": 90}

    def frame(self, c: Ctx) -> list[Px]:
        """Dim, uneasy flicker with sudden bright flashes now and then."""
        f = c.rate(0.1, 1.5)
        bucket = int(c.t * 4)
        scare = hash01(bucket, 251) < 0.02 + 0.12 * c.intensity
        out = []
        for i in range(c.n):
            x = noise1(c.t * f * 0.5 + i * 0.8, 252)
            v = 0.15 + 0.5 * noise1(c.t * f * 3 + i * 2.3, 253)
            if scare and hash01(bucket, i, 254) < 0.6:
                v = 1.0
            out.append(Px.rgb(c.pal(x)).scaled(v))
        return out
