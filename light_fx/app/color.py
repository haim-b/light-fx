"""Color primitives shared by effects, palettes and backends."""
from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass

RGB = tuple[int, int, int]


def clamp8(v: float) -> int:
    return 0 if v <= 0 else 255 if v >= 255 else int(round(v))


@dataclass(frozen=True)
class Px:
    """One light's target.

    Color mode: r, g, b (brightness is carried in the RGB values, like WLED).
    White mode: ct is a color temperature in kelvin and w is the level 0-255.
    """

    r: int = 0
    g: int = 0
    b: int = 0
    ct: int = 0
    w: int = 0

    @staticmethod
    def rgb(c: RGB) -> "Px":
        return Px(clamp8(c[0]), clamp8(c[1]), clamp8(c[2]))

    @staticmethod
    def white(kelvin: float, level: float) -> "Px":
        return Px(ct=int(max(1700, min(6500, kelvin))), w=clamp8(level))

    @property
    def is_white(self) -> bool:
        return self.ct > 0

    @property
    def level(self) -> int:
        """Brightness 0-255."""
        return self.w if self.ct else max(self.r, self.g, self.b)

    def scaled(self, f: float) -> "Px":
        if self.ct:
            return Px(ct=self.ct, w=clamp8(self.w * f))
        return Px(clamp8(self.r * f), clamp8(self.g * f), clamp8(self.b * f))

    def as_rgb(self) -> RGB:
        """Approximate RGB, used for previews and blending white with color."""
        if not self.ct:
            return (self.r, self.g, self.b)
        kr, kg, kb = kelvin_to_rgb(self.ct)
        f = self.w / 255
        return (clamp8(kr * f), clamp8(kg * f), clamp8(kb * f))

    def css(self) -> str:
        r, g, b = self.as_rgb()
        return f"#{r:02x}{g:02x}{b:02x}"

    def hue_sat(self) -> tuple[float, float]:
        """Hue 0-360 and saturation 0-100 of the color part."""
        r, g, b = self.as_rgb()
        h, s, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        return h * 360, s * 100

    def full_rgb(self) -> RGB:
        """RGB normalised to full brightness (brightness is sent separately)."""
        r, g, b = self.as_rgb()
        m = max(r, g, b)
        if m == 0:
            return (0, 0, 0)
        return (clamp8(r * 255 / m), clamp8(g * 255 / m), clamp8(b * 255 / m))


BLACK = Px()


def hex_to_rgb(s: str) -> RGB:
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except (ValueError, IndexError):
        return (255, 255, 255)


def rgb_to_hex(c: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*c)


def hsv(h: float, s: float = 1.0, v: float = 1.0) -> RGB:
    """h in turns (0-1, wraps), s and v 0-1."""
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (clamp8(r * 255), clamp8(g * 255), clamp8(b * 255))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def blend(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (clamp8(lerp(a[0], b[0], t)), clamp8(lerp(a[1], b[1], t)), clamp8(lerp(a[2], b[2], t)))


def scale(c: RGB, f: float) -> RGB:
    return (clamp8(c[0] * f), clamp8(c[1] * f), clamp8(c[2] * f))


def kelvin_to_rgb(k: float) -> RGB:
    """Approximate black-body color (Tanner Helland's fit), for previews."""
    t = max(1000.0, min(40000.0, k)) / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255.0
    return (clamp8(r), clamp8(g), clamp8(b))


def delta(a: Px, b: Px) -> float:
    """Rough perceptual distance 0-~441, used to skip redundant commands."""
    if a.is_white != b.is_white:
        return 999.0
    if a.is_white:
        return abs(a.w - b.w) + abs(a.ct - b.ct) / 20.0
    return math.sqrt((a.r - b.r) ** 2 + (a.g - b.g) ** 2 + (a.b - b.b) ** 2)
