"""Organic effects: fire, water, aurora, twinkles."""
from __future__ import annotations

import math

from ..color import Px, blend, hsv
from . import Ctx, Effect, hash01, noise1, register, smoothstep


@register
class Fire(Effect):
    id, name = "fire", "Fire"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Heat"}
    defaults = {"palette": "fire", "speed": 150}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.3, 4.0)
        out = []
        for i in range(c.n):
            heat = 0.65 * noise1(c.t * f, i * 7 + 1) + 0.35 * noise1(c.t * f * 2.7, i * 7 + 2)
            heat = max(0.0, min(1.0, heat * (0.6 + 0.6 * c.intensity)))
            # Keep palette sampling within the dark-to-bright part of the gradient.
            out.append(Px.rgb(c.pal(0.08 + 0.9 * heat)).scaled(0.25 + 0.75 * heat))
        return out


@register
class Ocean(Effect):
    id, name = "ocean", "Ocean"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Waves"}
    defaults = {"palette": "ocean", "speed": 80}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.02, 0.4)
        out = []
        for i in range(c.n):
            wave = math.sin(2 * math.pi * (c.t * f + i * 0.23))
            x = 0.5 * i / c.n + 0.12 * c.intensity * wave + c.t * f * 0.3
            v = 0.55 + 0.45 * noise1(c.t * f * 3 + i * 0.6, 4)
            out.append(Px.rgb(c.pal(x)).scaled(v))
        return out


@register
class Aurora(Effect):
    id, name = "aurora", "Aurora"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Glow"}
    defaults = {"palette": "aurora", "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.02, 0.5)
        out = []
        for i in range(c.n):
            x = noise1(c.t * f + i * 0.35, 7)
            v = 0.15 + 0.85 * smoothstep(noise1(c.t * f * 1.7 + i * 0.5, 11) * (0.7 + 0.6 * c.intensity))
            out.append(Px.rgb(c.pal(x)).scaled(v))
        return out


@register
class Twinkle(Effect):
    id, name = "twinkle", "Twinkle"
    category = "Nature"
    uses = ("speed", "intensity", "palette", "colors")
    labels = {"intensity": "Density"}
    defaults = {"palette": "party", "colors": ["#ffffff", "#000000", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 1.0)
        out = []
        for i in range(c.n):
            fi = f * (0.6 + 0.8 * hash01(i, 1))
            ph = c.t * fi + hash01(i, 2)
            cycle = int(ph)
            active = hash01(i, cycle, 3) < 0.3 + 0.7 * c.intensity
            v = math.sin(math.pi * (ph % 1.0)) ** 2 if active else 0.0
            out.append(Px.rgb(blend(c.c2, c.pal(hash01(i, cycle, 4)), v)))
        return out


@register
class Sparkle(Effect):
    id, name = "sparkle", "Sparkle"
    category = "Nature"
    sharp = True
    min_interval = 0.25
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Density"}
    defaults = {"colors": ["#ffffff", "#200a00", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        bucket = int(c.t * c.rate(1.0, 8.0))
        density = 0.1 + 0.5 * c.intensity
        return [Px.rgb(c.c1 if hash01(bucket, i, 9) < density else c.c2) for i in range(c.n)]


@register
class RandomColors(Effect):
    id, name = "random_colors", "Random colors"
    category = "Nature"
    uses = ("speed", "intensity")
    labels = {"intensity": "Saturation"}

    def frame(self, c: Ctx) -> list[Px]:
        period = 1.0 / c.rate(0.05, 1.0)
        k = int(c.t / period)
        frac = smoothstep((c.t / period - k) * 2)  # blend over the first half
        sat = 0.5 + 0.5 * c.intensity
        out = []
        for i in range(c.n):
            prev = hsv(hash01(i, k - 1, 21), sat)
            new = hsv(hash01(i, k, 21), sat)
            out.append(Px.rgb(blend(prev, new, frac)))
        return out


def _glow_events(c: Ctx, i: int, rate: float, chance: float, seed: int, length: float = 1.0):
    """Per-light random events: returns (age 0..1, event id) or None when idle.

    Time is cut into slots of 1/rate seconds with a per-light offset; in each slot
    the light fires with probability `chance` and its event lasts `length` slots.
    """
    ph = c.t * rate * (0.7 + 0.6 * hash01(i, seed)) + hash01(i, seed + 1)
    slot = int(ph)
    for back in range(int(math.ceil(length))):
        s = slot - back
        if hash01(i, s, seed + 2) < chance:
            age = (ph - s) / length
            if age < 1.0:
                return age, s
    return None


@register
class Fireflies(Effect):
    id, name = "fireflies", "Fireflies"
    category = "Nature"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Fireflies"}
    defaults = {"colors": ["#c8ff30", "#000400", "#ffd000"], "speed": 90}

    def frame(self, c: Ctx) -> list[Px]:
        rate = c.rate(0.1, 1.0)
        out = []
        for i in range(c.n):
            ev = _glow_events(c, i, rate, 0.1 + 0.5 * c.intensity, 61, length=1.5)
            if ev is None:
                out.append(Px.rgb(c.c2))
                continue
            age, s = ev
            v = math.sin(math.pi * age) ** 3
            col = blend(c.c1, c.c3, hash01(i, s, 64))
            out.append(Px.rgb(blend(c.c2, col, v)))
        return out


@register
class LavaLamp(Effect):
    id, name = "lava_lamp", "Lava lamp"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Blobs"}
    defaults = {"palette": "lava_lamp", "speed": 50}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.01, 0.25)
        scale = 0.15 + 0.6 * c.intensity
        out = []
        for i in range(c.n):
            x = noise1(c.t * f + i * scale, 71) * 0.6 + noise1(c.t * f * 0.43 + i * scale * 0.5, 72) * 0.4
            v = 0.55 + 0.45 * smoothstep(noise1(c.t * f * 1.3 + i * scale, 73) * 1.4 - 0.2)
            out.append(Px.rgb(c.pal(x * 1.4)).scaled(v))
        return out


@register
class Pacifica(Effect):
    id, name = "pacifica", "Pacifica"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Whitecaps"}
    defaults = {"palette": "deep_sea", "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.02, 0.4)
        out = []
        for i in range(c.n):
            x = i / max(1, c.n)
            # Several wave layers moving at different speeds and directions.
            w1 = math.sin(2 * math.pi * (x * 1.3 + c.t * f))
            w2 = math.sin(2 * math.pi * (x * 0.7 - c.t * f * 1.37) + 1.3)
            w3 = math.sin(2 * math.pi * (x * 2.1 + c.t * f * 0.61) + 2.1)
            s = (w1 + w2 + w3) / 3  # -1..1
            col = c.pal(0.35 + 0.3 * s + c.t * f * 0.05)
            crest = smoothstep((s - (0.75 - 0.5 * c.intensity)) / 0.25)
            col = blend(col, (200, 255, 255), crest * 0.7)
            out.append(Px.rgb(col).scaled(0.5 + 0.5 * (s + 1) / 2))
        return out


@register
class Rain(Effect):
    id, name = "rain", "Rain"
    category = "Nature"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Drops"}
    defaults = {"colors": ["#a0d0ff", "#000818", "#000000"], "speed": 140}

    def frame(self, c: Ctx) -> list[Px]:
        rate = c.rate(0.3, 3.0)
        out = []
        for i in range(c.n):
            ev = _glow_events(c, i, rate, 0.1 + 0.5 * c.intensity, 81)
            v = 0.0 if ev is None else math.exp(-ev[0] * 5)
            out.append(Px.rgb(blend(c.c2, c.c1, v)))
        return out


@register
class Breeze(Effect):
    id, name = "breeze", "Breeze"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Gusts"}
    defaults = {"palette": "forest", "speed": 90}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 0.8)
        out = []
        for i in range(c.n):
            # A gust is a noise bump that travels along the lights.
            gust = noise1(c.t * f - i * 0.35, 91)
            gust = smoothstep((gust - (0.7 - 0.4 * c.intensity)) / 0.3)
            x = 0.2 + 0.4 * noise1(c.t * f * 0.3 + i * 0.5, 92) + 0.35 * gust
            out.append(Px.rgb(c.pal(x)).scaled(0.55 + 0.45 * gust))
        return out


@register
class Storm(Effect):
    id, name = "storm", "Thunderstorm"
    category = "Nature"
    sharp = True
    min_interval = 0.15
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Storm strength"}
    defaults = {"colors": ["#e0e8ff", "#0a1030", "#000000"]}

    def frame(self, c: Ctx) -> list[Px]:
        """Dark rolling clouds; lightning strikes hit one part of the group."""
        bucket = int(c.t * 7)
        storm = noise1(c.t * c.rate(0.05, 0.5), 101)
        chance = (0.04 + 0.35 * c.intensity) * smoothstep((storm - 0.3) / 0.4)
        strike = hash01(bucket, 102) < chance
        center = hash01(bucket // 3, 103) * max(0, c.n - 1)
        reach = 0.6 + c.n * 0.4 * hash01(bucket // 3, 104)
        out = []
        for i in range(c.n):
            cloud = 0.35 + 0.65 * noise1(c.t * 0.3 + i * 0.4, 105)
            if strike and abs(i - center) <= reach:
                out.append(Px.rgb(c.c1).scaled(0.5 + 0.5 * hash01(bucket, i, 106)))
            else:
                out.append(Px.rgb(c.c2).scaled(cloud))
        return out


@register
class StarryNight(Effect):
    id, name = "starry_night", "Starry night"
    category = "Nature"
    uses = ("speed", "intensity", "colors")
    labels = {"intensity": "Stars"}
    defaults = {"colors": ["#fff6e8", "#020830", "#8090ff"], "speed": 60}

    def frame(self, c: Ctx) -> list[Px]:
        rate = c.rate(0.05, 0.6)
        out = []
        for i in range(c.n):
            ev = _glow_events(c, i, rate, 0.2 + 0.6 * c.intensity, 111, length=1.2)
            if ev is None:
                out.append(Px.rgb(c.c2))
                continue
            age, s = ev
            v = math.sin(math.pi * age) ** 2
            star = blend(c.c1, c.c3, hash01(i, s, 112) * 0.6)
            out.append(Px.rgb(blend(c.c2, star, v)))
        return out


@register
class Embers(Effect):
    id, name = "embers", "Embers"
    category = "Nature"
    uses = ("speed", "intensity", "palette")
    labels = {"intensity": "Glow"}
    defaults = {"palette": "embers", "speed": 70}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.05, 0.8)
        out = []
        for i in range(c.n):
            heat = 0.7 * noise1(c.t * f + i * 3.1, 121) + 0.3 * noise1(c.t * f * 3.3, i + 122)
            heat = max(0.0, min(1.0, heat * (0.5 + 0.7 * c.intensity)))
            out.append(Px.rgb(c.pal(0.1 + 0.6 * heat)).scaled(0.2 + 0.6 * heat))
        return out
