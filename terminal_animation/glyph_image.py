"""Rasterize the same character cells used by the terminal."""

import os
from collections.abc import Mapping
from itertools import groupby
from math import ceil
from pathlib import Path

from .colors import Color, RGB, palette_to_rgb
from .framebuffer import Framebuffer

_BACKGROUND = (3, 5, 8)
_FOREGROUND = (223, 229, 234)


def _rgb(color: Color, default: RGB) -> RGB:
    if color is None:
        return default
    return palette_to_rgb(color) if isinstance(color, int) else color


def _background(cell):
    return _rgb(cell[2], _BACKGROUND) if len(cell) == 3 else _BACKGROUND


class GlyphImage:
    """A fixed 2:1 cell grid with cached TrueType glyph masks."""

    def __init__(self, font_size: int = 16, *, font: Path | None = None,
                 glow: float = 0, overlays: tuple[str, ...] = ()) -> None:
        if font_size <= 0 or not 0 <= glow <= 1:
            raise ValueError("Font size must be positive and glow must be between 0 and 1")
        try:
            from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
        except ImportError as error:
            raise OSError("Graphical output requires Pillow. Install it with python -m pip install Pillow.") from error

        self._image, self._draw = Image, ImageDraw
        self._chops, self._filter = ImageChops, ImageFilter
        default_font = (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "consola.ttf"
                        if os.name == "nt" else "DejaVuSansMono.ttf")
        try:
            self._font = ImageFont.truetype(str(font or default_font), font_size)
        except OSError as error:
            raise OSError(f"Could not open monospace font {font or default_font}. Use --font PATH.") from error
        ascent, descent = self._font.getmetrics()
        advance = max(self._font.getlength(c) for c in "MWi0")
        self.cell_width = ceil(max(advance, (ascent + descent) / 2))
        self.cell_height = self.cell_width * 2
        self._baseline = (self.cell_height - ascent - descent) // 2 + ascent
        self._masks = {}
        self.glow = glow
        self.overlays = tuple(overlays)

    def grid_size(self, width: int, height: int) -> tuple[int, int]:
        return width // self.cell_width, height // self.cell_height

    def _mask(self, char: str):
        mask = self._masks.get(char)
        if mask is None:
            mask = self._image.new("L", (self.cell_width, self.cell_height))
            left, _, right, _ = self._font.getbbox(char, anchor="ls")
            x = (self.cell_width - (left + right)) // 2
            self._draw.Draw(mask).text((x, self._baseline), char, 255, font=self._font, anchor="ls")
            self._masks[char] = mask
        return mask

    def render(self, frame: Framebuffer, size: tuple[int, int], *,
               emissive: Mapping[tuple[int, int], float] | None = None, wide_glow: float = 0):
        """Rasterize cells and optionally light the space around selected (column, row) ink."""
        if not 0 <= wide_glow <= 1 or (wide_glow and emissive is None):
            raise ValueError("Wide glow requires an emissive cell selection and a gain between 0 and 1")
        width, height = size
        cw, ch = self.cell_width, self.cell_height
        left = (width - frame.width * cw) // 2
        top = (height - frame.height * ch) // 2
        if left < 0 or top < 0:
            raise ValueError("Framebuffer does not fit the pixel canvas")

        result = self._image.new("RGB", size, _BACKGROUND)
        selective = bool(emissive) and bool(self.glow or wide_glow)
        glow_layer = self._image.new("RGB", size) if selective or (emissive is None and self.glow) else None
        cores = self._image.new("L", size) if selective else None
        for row_index, row in enumerate(frame.rows()):
            y = top + row_index * ch
            cells = tuple(row)
            x = left
            for bg, run in groupby(cells, _background):
                end = x + cw * sum(1 for _ in run)
                if bg != _BACKGROUND:
                    result.paste(bg, (x, y, end, y + ch))
                x = end
            for column, cell in enumerate(cells):
                char, fg = cell[:2]
                if char == " ":
                    continue
                mask = self._mask(char)
                x = left + column * cw
                box = x, y, x + cw, y + ch
                ink = _rgb(fg, _FOREGROUND)
                result.paste(ink, box, mask)
                if selective:
                    cores.paste(mask, box)
                    strength = emissive.get((column, row_index), 0)
                    if strength > 0:
                        glow_layer.paste(tuple(round(channel * min(1., strength)) for channel in ink), box, mask)
                elif glow_layer is not None:
                    glow_layer.paste(ink, box, mask)
        if selective:
            result = self._apply_selective_glow(result, glow_layer, cores, wide_glow)
        elif glow_layer is not None:
            result = self._apply_glow(result, glow_layer)
        if self.overlays:
            draw = self._draw.Draw(result)
            for index, text in enumerate(self.overlays, start=1):
                draw.text((cw, ch * index), text, _FOREGROUND, font=self._font, anchor="ls")
        return result

    def _apply_glow(self, image, light):
        bounds = light.getbbox()
        if bounds is None:
            return image
        radius = self.cell_width * .55
        # Leave a black apron beyond the support of Pillow's three box passes.
        padding = ceil(4 * radius) + 3
        x0, y0, x1, y1 = bounds
        box = (max(0, x0 - padding), max(0, y0 - padding),
               min(image.width, x1 + padding), min(image.height, y1 + padding))
        area = (box[2] - box[0]) * (box[3] - box[1])
        if area >= image.width * image.height * .85:
            blur = light.filter(self._filter.GaussianBlur(radius))
            return self._image.blend(image, self._chops.add(image, blur), self.glow * .60)
        base = image.crop(box)
        blur = light.crop(box).filter(self._filter.GaussianBlur(radius))
        image.paste(self._image.blend(base, self._chops.add(base, blur), self.glow * .60), box)
        return image

    def _apply_selective_glow(self, image, light, cores, wide):
        bounds = light.getbbox()
        if bounds is None:
            return image
        tight_radius = self.cell_width * .34
        wide_radius = self.cell_width * 1.55
        padding = ceil(4 * (wide_radius if wide else tight_radius)) + 4
        x0, y0, x1, y1 = bounds
        box = (max(0, x0 - padding), max(0, y0 - padding),
               min(image.width, x1 + padding), min(image.height, y1 + padding))
        source = light.crop(box)
        halos = source.filter(self._filter.GaussianBlur(tight_radius)).point(
            [round(value * self.glow) for value in range(256)] * 3)
        if wide:
            # Coarser pixels suffice for the lower-frequency halo.
            small = source.reduce(4).filter(self._filter.GaussianBlur(wide_radius / 4))
            soft = small.resize(source.size, self._image.Resampling.BILINEAR)
            halos = self._chops.add(halos, soft.point([round(value * wide) for value in range(256)] * 3))
        base = image.crop(box)
        lit = self._chops.add(base, halos)
        image.paste(self._image.composite(base, lit, cores.crop(box)), box)
        return image
