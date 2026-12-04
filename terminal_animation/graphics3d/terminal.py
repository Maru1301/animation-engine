"""Map pairs of square software samples to full-color terminal cells."""

from functools import lru_cache

from ..framebuffer import Framebuffer
from .frame import ColorFramebuffer, channels


@lru_cache(maxsize=8192)
def _colors(top: int, bottom: int):
    if top == bottom:
        return " ", None, channels(bottom)
    return "\u2580", channels(top), channels(bottom)


class TerminalPresenter:
    @staticmethod
    def present(source: ColorFramebuffer, target: Framebuffer) -> None:
        if (source.width, source.height) != (target.width, target.height * 2):
            raise ValueError("The color framebuffer requires two sample rows per terminal row")
        pixels, width = source.pixels, target.width
        put = target.put
        for y in range(target.height):
            top = 2 * y * width
            bottom = top + width
            for x in range(width):
                glyph, fg, bg = _colors(pixels[top + x], pixels[bottom + x])
                put(x, y, glyph, fg, background=bg)
