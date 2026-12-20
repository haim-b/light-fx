"""White-channel effects that use color temperature (CCT) instead of RGB."""
from __future__ import annotations

import math

from ..color import Px
from . import Ctx, Effect, noise1, register, smoothstep


def _kelvin(intensity: float) -> float:
    return 2200 + 4300 * intensity


@register
class White(Effect):
    id, name = "white", "White"
    category = "White"
    uniform = True
    static = True
    uses = ("intensity",)
    labels = {"intensity": "Temperature (warm → cool)"}
    defaults = {"intensity": 60}

    def frame(self, c: Ctx) -> list[Px]:
        return [Px.white(_kelvin(c.intensity), 255)] * c.n


@register
class WarmPulse(Effect):
    id, name = "warm_pulse", "White pulse"
    category = "White"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"intensity": "Temperature (warm → cool)"}
    defaults = {"intensity": 30, "speed": 60}

    def frame(self, c: Ctx) -> list[Px]:
        lvl = (1 - math.cos(2 * math.pi * c.rate(0.03, 0.6) * c.t)) / 2
        return [Px.white(_kelvin(c.intensity), 255 * (0.3 + 0.7 * lvl))] * c.n


@register
class Candle(Effect):
    id, name = "candle", "Candle"
    category = "White"
    uses = ("speed", "intensity")
    labels = {"intensity": "Flicker"}
    defaults = {"speed": 140, "intensity": 120}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.5, 5.0)
        out = []
        for i in range(c.n):
            n1 = noise1(c.t * f, i * 13 + 1)
            n2 = noise1(c.t * f * 3.1, i * 13 + 2)
            flick = 1 - c.intensity * 0.6 * (0.6 * n1 + 0.4 * n2)
            kelvin = 1800 + 400 * noise1(c.t * f * 0.3, i * 13 + 3)
            out.append(Px.white(kelvin, 255 * flick))
        return out


def _sun_curve(p: float, end_kelvin: float) -> Px:
    """p 0..1 from darkness to full daylight."""
    if p <= 0:
        return Px()
    if p < 0.25:
        # Deep red to orange, using the RGB channels at low level.
        q = p / 0.25
        r = 255
        g = int(25 + 80 * q)
        level = 0.03 + 0.25 * smoothstep(q)
        return Px.rgb((r, g, 0)).scaled(level)
    q = (p - 0.25) / 0.75
    kelvin = 1800 + (end_kelvin - 1800) * smoothstep(q)
    return Px.white(kelvin, 255 * (0.28 + 0.72 * smoothstep(q)))


@register
class Sunrise(Effect):
    id, name = "sunrise", "Sunrise"
    category = "White"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"speed": "Duration (slow → fast)", "intensity": "End temperature"}
    defaults = {"speed": 40, "intensity": 120}

    def frame(self, c: Ctx) -> list[Px]:
        minutes = 60 - 59 * c.speed
        p = min(1.0, c.t / (minutes * 60))
        return [_sun_curve(p, 3000 + 3500 * c.intensity)] * c.n


@register
class Sunset(Effect):
    id, name = "sunset", "Sunset"
    category = "White"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"speed": "Duration (slow → fast)", "intensity": "Start temperature"}
    defaults = {"speed": 40, "intensity": 60}

    def frame(self, c: Ctx) -> list[Px]:
        minutes = 60 - 59 * c.speed
        p = 1.0 - min(1.0, c.t / (minutes * 60))
        return [_sun_curve(p, 3000 + 3500 * c.intensity)] * c.n


@register
class WhiteDrift(Effect):
    id, name = "white_drift", "Warm ↔ cool drift"
    category = "White"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"intensity": "Range"}
    defaults = {"speed": 40, "intensity": 160}

    def frame(self, c: Ctx) -> list[Px]:
        s = (1 - math.cos(2 * math.pi * c.rate(0.005, 0.3) * c.t)) / 2
        mid, half = 3800, 1900 * c.intensity
        return [Px.white(mid - half + 2 * half * s, 255)] * c.n


@register
class WhiteWave(Effect):
    id, name = "white_wave", "White wave"
    category = "White"
    uses = ("speed", "intensity")
    labels = {"intensity": "Temperature (warm → cool)"}
    defaults = {"speed": 70, "intensity": 50}

    def frame(self, c: Ctx) -> list[Px]:
        ph = c.t * c.rate(0.03, 0.8)
        k = _kelvin(c.intensity)
        return [
            Px.white(k, 255 * (0.25 + 0.75 * (1 + math.sin(2 * math.pi * (i / c.n - ph))) / 2))
            for i in range(c.n)
        ]


@register
class WhiteTwinkle(Effect):
    id, name = "white_twinkle", "White twinkle"
    category = "White"
    uses = ("speed", "intensity")
    labels = {"intensity": "Sparkle"}
    defaults = {"speed": 80, "intensity": 140}

    def frame(self, c: Ctx) -> list[Px]:
        f = c.rate(0.1, 1.5)
        out = []
        for i in range(c.n):
            n1 = noise1(c.t * f + i * 5.7, 131)
            lvl = 1 - c.intensity * 0.75 * smoothstep(n1 * 1.3 - 0.15)
            kelvin = 2400 + 2600 * noise1(c.t * f * 0.4 + i * 3.3, 132)
            out.append(Px.white(kelvin, 255 * lvl))
        return out


@register
class Fireplace(Effect):
    id, name = "fireplace", "Fireplace glow"
    category = "White"
    uniform = True
    uses = ("speed", "intensity")
    labels = {"intensity": "Flicker"}
    defaults = {"speed": 110, "intensity": 90}

    def frame(self, c: Ctx) -> list[Px]:
        """A whole room lit by a fire: one shared, slow warm flicker."""
        f = c.rate(0.2, 2.5)
        n1 = noise1(c.t * f, 141)
        n2 = noise1(c.t * f * 2.3, 142)
        lvl = 1 - c.intensity * 0.55 * (0.65 * n1 + 0.35 * n2)
        return [Px.white(1800 + 500 * n1, 255 * lvl)] * c.n
