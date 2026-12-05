"""Explicit physical dimensions of a character grid."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GridMetrics:
    """Store cell dimensions independently of font and camera settings."""

    columns: int
    rows: int
    cell_width: int
    cell_height: int

    @property
    def cell_size(self) -> tuple[int, int]:
        return self.cell_width, self.cell_height

    @property
    def canvas_size(self) -> tuple[int, int]:
        return self.columns * self.cell_width, self.rows * self.cell_height
