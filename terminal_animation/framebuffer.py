"""A reusable, clipped grid of single-column character cells."""

from collections.abc import Iterator
from typing import TypeAlias

from .colors import Color

Cell: TypeAlias = tuple[str, Color] | tuple[str, Color, Color]
_BLANK: Cell = (" ", None)


class Framebuffer:
    def __init__(self, width: int, height: int) -> None:
        self.resize(width, height)

    def resize(self, width: int, height: int) -> None:
        """Resize and discard the previous contents."""
        if width < 1 or height < 1:
            raise ValueError("Framebuffer dimensions must be positive")
        self.width = width
        self.height = height
        self._blank_row = [_BLANK] * width
        self._rows = [self._blank_row.copy() for _ in range(height)]

    def clear(self, *, background: Color = None) -> None:
        blank = self._blank_row if background is None else [(" ", None, background)] * self.width
        for row in self._rows:
            row[:] = blank

    def put(self, x: int, y: int, glyph: str, color: Color = None, *,
            background: Color = None) -> None:
        """Draw a single-column ASCII or half-block glyph, clipping out-of-bounds cells."""
        if 0 <= x < self.width and 0 <= y < self.height:
            if glyph != "\u2580" and (len(glyph) != 1 or not " " <= glyph <= "~"):
                raise ValueError("A cell requires one printable ASCII character or upper half-block")
            cell = (glyph, color) if background is None else (glyph, color, background)
            self._rows[y][x] = cell

    def _write_visible(self, rows, columns, glyphs, colors, background: Color) -> None:
        """Write clipped cells from the validated point renderer in one call."""
        for row, column, glyph, rgb in zip(rows, columns, glyphs, colors):
            self._rows[row][column] = (glyph, tuple(rgb), background)

    def get(self, x: int, y: int) -> Cell:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError("Cell is outside the framebuffer")
        return self._rows[y][x]

    def rows(self) -> Iterator[Iterator[Cell]]:
        for row in self._rows:
            yield iter(row)
