"""Effect engine core: parameters, base class, registry and rendering.

An effect is a pure function of time: frame(ctx) -> one Px per light. Being pure
means the scheduler can render any moment (it renders slightly ahead to make up
for transition time and radio latency), and tests are deterministic.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Callable

from ..color import RGB, Px, hex_to_rgb
from ..palettes import PaletteLibrary, Sampler

# ---------------------------------------------------------------- parameters


@dataclass
class Params:
    effect: str = "solid"
    palette: str = "rainbow"
    colors: list[str] = field(default_factory=lambda: ["#ff7a1a", "#000000", "#0050ff"])
    speed: int = 128
    intensity: int = 128
    brightness: int = 255
    reverse: bool = False
    mirror: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict | None, base: "Params | None" = None) -> "Params":
        p = Params(**asdict(base)) if base else Params()
        if not d:
            return p
        if "effect" in d and str(d["effect"]) in REGISTRY:
            p.effect = str(d["effect"])
        if "palette" in d:
            p.palette = str(d["palette"])
        if "colors" in d and isinstance(d["colors"], list):
            cols = [str(c) for c in d["colors"]][:3]
            p.colors = (cols + p.colors)[:3]
        for key in ("speed", "intensity", "brightness"):
            if key in d:
                try:
                    setattr(p, key, max(0, min(255, int(d[key]))))
                except (TypeError, ValueError):
                    pass
        for key in ("reverse", "mirror"):
            if key in d:
                setattr(p, key, bool(d[key]))
        return p


# ---------------------------------------------------------------- context


@dataclass
class Ctx:
    t: float  # seconds since the effect started
    n: int  # number of lights
    speed: float  # 0..1
    intensity: float  # 0..1
    colors: list[RGB]
    pal: Sampler

    @property
    def c1(self) -> RGB:
        return self.colors[0]

    @property
    def c2(self) -> RGB:
        return self.colors[1]

    @property
    def c3(self) -> RGB:
        return self.colors[2]

    def rate(self, lo: float, hi: float) -> float:
        """Map speed 0..1 exponentially to lo..hi (Hz, laps/s, ...)."""
        return lo * (hi / lo) ** self.speed


# ---------------------------------------------------------------- noise helpers


def _mix(h: int) -> int:
    h &= 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x7FEB352D) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 0x846CA68B) & 0xFFFFFFFF
    h ^= h >> 16
    return h


def hash01(a: int, b: int = 0, c: int = 0) -> float:
    """Deterministic pseudo-random number in [0, 1)."""
    return _mix((a * 73856093) ^ (b * 19349663) ^ (c * 83492791)) / 4294967296.0


def noise1(x: float, seed: int = 0) -> float:
    """Smooth 1-D value noise in [0, 1]."""
    i = math.floor(x)
    f = x - i
    a = hash01(i, seed, 17)
    b = hash01(i + 1, seed, 17)
    u = f * f * (3 - 2 * f)
    return a + (b - a) * u


def smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def tri(x: float) -> float:
    """Triangle wave 0..1..0 with period 1."""
    x %= 1.0
    return 2 * x if x < 0.5 else 2 * (1 - x)


# ---------------------------------------------------------------- base & registry


class Effect:
    id: str = ""
    name: str = ""
    category: str = "Basic"
    #: Every light always shows the same color (lets Zigbee use one group command).
    uniform: bool = False
    #: Hard on/off changes: send with no transition instead of smoothing.
    sharp: bool = False
    #: Does not change over time (only needs re-sending when params change).
    static: bool = False
    #: Shortest sensible keyframe interval on Zigbee, in seconds.
    min_interval: float = 0.0
    #: Which controls the effect uses; the UI hides the rest.
    uses: tuple[str, ...] = ("speed", "intensity", "colors")
    #: Slider labels, when they mean something specific.
    labels: dict[str, str] = {}
    #: Suggested parameters applied when the effect is picked in the UI.
    defaults: dict = {}

    def frame(self, c: Ctx) -> list[Px]:  # pragma: no cover - abstract
        raise NotImplementedError

    def meta(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "uniform": self.uniform,
            "sharp": self.sharp,
            "static": self.static,
            "uses": list(self.uses),
            "labels": self.labels,
            "defaults": self.defaults,
        }


REGISTRY: dict[str, Effect] = {}


def register(cls: type[Effect]) -> type[Effect]:
    inst = cls()
    REGISTRY[inst.id] = inst
    return cls


def get_effect(effect_id: str) -> Effect:
    return REGISTRY.get(effect_id) or REGISTRY["solid"]


def render(
    effect: Effect,
    t: float,
    n: int,
    params: Params,
    palettes: PaletteLibrary,
    master: float = 1.0,
) -> list[Px]:
    if n <= 0:
        return []
    colors = [hex_to_rgb(c) for c in params.colors]
    ctx = Ctx(
        t=max(0.0, t),
        n=n,
        speed=params.speed / 255,
        intensity=params.intensity / 255,
        colors=colors,
        pal=palettes.sampler(params.palette, colors),
    )
    if params.mirror and n > 1:
        half = (n + 1) // 2
        ctx.n = half
        part = effect.frame(ctx)
        out = part + list(reversed(part[: n - half]))
    else:
        out = effect.frame(ctx)
    if len(out) != n:  # defensive: effects must return n pixels
        out = (out + [out[-1] if out else Px()] * n)[:n]
    if params.reverse:
        out.reverse()
    f = (params.brightness / 255) * master
    if f < 0.999:
        out = [p.scaled(f) for p in out]
    return out


def list_effects() -> list[dict]:
    return [e.meta() for e in REGISTRY.values()]


# Import effect modules so they register themselves.
from . import basic, motion, nature, party, white  # noqa: E402,F401
from . import more  # noqa: E402,F401  (after the others so they keep their order)
