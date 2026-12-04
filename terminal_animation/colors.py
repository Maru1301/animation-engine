"""ANSI foreground and background colors with xterm palette conversion."""

import os
from collections.abc import Mapping
from functools import lru_cache
from typing import Literal, TypeAlias

RGB: TypeAlias = tuple[int, int, int]
Color: TypeAlias = int | RGB | None
ColorMode: TypeAlias = Literal["256", "truecolor"]

_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)
_SYSTEM_COLORS: tuple[RGB, ...] = (
    (0, 0, 0), (128, 0, 0), (0, 128, 0), (128, 128, 0),
    (0, 0, 128), (128, 0, 128), (0, 128, 128), (192, 192, 192),
    (128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0),
    (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
)


def detect_color_mode(environment: Mapping[str, str] | None = None) -> ColorMode:
    env = os.environ if environment is None else environment
    if env.get("WT_SESSION") or env.get("COLORTERM", "").lower() in {"truecolor", "24bit"}:
        return "truecolor"
    return "256"


def _nearest_cube_level(channel: int) -> int:
    return min(range(6), key=lambda index: abs(_CUBE_LEVELS[index] - channel))


@lru_cache(maxsize=4096)
def rgb_to_256(rgb: RGB) -> int:
    """Pick the closest fixed xterm color, including the grayscale ramp."""
    r, g, b = rgb
    ri, gi, bi = map(_nearest_cube_level, rgb)
    gray_index = max(0, min(23, round(((r + g + b) / 3 - 8) / 10)))
    gray = 8 + 10 * gray_index
    gray_error = sum((channel - gray) ** 2 for channel in rgb)
    cube_error = sum(
        (channel - _CUBE_LEVELS[index]) ** 2
        for channel, index in zip(rgb, (ri, gi, bi))
    )
    if gray_error < cube_error:
        return 232 + gray_index
    return 16 + 36 * ri + 6 * gi + bi


def palette_to_rgb(index: int) -> RGB:
    if not 0 <= index <= 255:
        raise ValueError("Palette index must be between 0 and 255")
    if index < 16:
        return _SYSTEM_COLORS[index]
    if index >= 232:
        gray = 8 + 10 * (index - 232)
        return gray, gray, gray
    red, remainder = divmod(index - 16, 36)
    green, blue = divmod(remainder, 6)
    return _CUBE_LEVELS[red], _CUBE_LEVELS[green], _CUBE_LEVELS[blue]


def foreground(color: Color, mode: ColorMode) -> str:
    return _sgr_color(color, mode, 38)


def background(color: Color, mode: ColorMode) -> str:
    return _sgr_color(color, mode, 48)


@lru_cache(maxsize=8192)
def _sgr_color(color: Color, mode: ColorMode, code: int) -> str:
    if color is None:
        return f"\x1b[{code + 1}m"
    if isinstance(color, int):
        if not 0 <= color <= 255:
            raise ValueError("Palette index must be between 0 and 255")
        if mode == "256":
            return f"\x1b[{code};5;{color}m"
        color = palette_to_rgb(color)
    r, g, b = color
    if any(not isinstance(channel, int) or not 0 <= channel <= 255 for channel in color):
        raise ValueError("RGB channels must be integers between 0 and 255")
    if mode == "256":
        return f"\x1b[{code};5;{rgb_to_256(color)}m"
    return f"\x1b[{code};2;{r};{g};{b}m"
