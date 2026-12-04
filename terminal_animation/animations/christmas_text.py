"""Custom beveled glyph meshes and a real three-dimensional text orbit."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, tau

from ..graphics3d.lighting import Material
from ..graphics3d.math3d import Mat3, Vec3
from ..graphics3d.raster import Mesh, MeshBuilder, SoftwareRenderer

GREETING = "Merry X'mas"
ORBIT_PERIOD = 18.0
_ORBIT_RADIUS = 4.72
TEXT_SURFACE = 2
_CELL = 0.126
_FRONT = 0.107
_BACK = -0.090
_BEVEL = 0.019
_SPACING = 1.42
_TEXT_GOLD = Material((255, 196, 79), 0.92)

# Bitmaps describe custom glyph outlines, including lowercase counters,
# ascenders, and the descending tail of y. They are meshed once per glyph.
_GLYPHS = {
    "M": ("##...##", "###.###", "#######", "##.#.##", "##...##", "##...##", "##...##"),
    "e": (".....", ".....", ".###.", "##.##", "#####", "##...", ".####"),
    "r": ("....", "....", "##.#", "###.", "##..", "##..", "##.."),
    "y": (".....", ".....", "##.##", "##.##", "##.##", ".####", "...##", "##.##", ".###."),
    "X": ("##...##", ".##.##.", "..###..", "...#...", "..###..", ".##.##.", "##...##"),
    "'": ("##", "##", ".#", "#."),
    "m": (".......", ".......", "##.#.#.", "#######", "##.#.##", "##.#.##", "##.#.##"),
    "a": (".....", ".....", ".###.", "...##", ".####", "##.##", ".####"),
    "s": (".....", ".....", ".####", "##...", ".###.", "...##", "####."),
}


def _inset_corner(cells: set[tuple[int, int]], vx: int, vy: int,
                  cell_x: int, cell_y: int) -> tuple[float, float]:
    """Return a shared bevel vertex, or split diagonal-only corner contacts."""
    neighbors = ((-1, -1), (0, -1), (-1, 0), (0, 0))
    filled = [(dx, dy) for dx, dy in neighbors if (vx + dx, vy + dy) in cells]
    if len(filled) == 2 and filled[0][0] != filled[1][0] and filled[0][1] != filled[1][1]:
        filled = [(cell_x - vx, cell_y - vy)]
    if len(filled) == 3:
        dx, dy = next(q for q in neighbors if q not in filled)
        return (_BEVEL if dx == -1 else -_BEVEL, -_BEVEL if dy == -1 else _BEVEL)
    dx = sum(1 if ix == 0 else -1 for ix, _ in filled)
    dy = sum(1 if iy == -1 else -1 for _, iy in filled)
    return _BEVEL * (1 if dx > 0 else -1 if dx < 0 else 0), _BEVEL * (1 if dy > 0 else -1 if dy < 0 else 0)


@lru_cache
def glyph_mesh(glyph: str) -> Mesh:
    rows = _GLYPHS[glyph]
    width = len(rows[0])
    cells = {(x, y) for y, row in enumerate(rows) for x, value in enumerate(row) if value == "#"}
    mesh = MeshBuilder()
    front = Vec3(0, 0, 1)
    back = Vec3(0, 0, -1)
    for y, row in enumerate(rows):
        for x in range(width):
            if row[x] != "#":
                continue
            left, right = (x - width / 2) * _CELL, (x + 1 - width / 2) * _CELL
            bottom, top = (6 - y) * _CELL, (7 - y) * _CELL
            sides = ((-1, 0), (0, -1), (1, 0), (0, 1))
            boundary = [(x + dx, y + dy) not in cells for dx, dy in sides]
            corners = ((left, bottom), (left, top), (right, top), (right, bottom))
            grid = ((x, y + 1), (x, y), (x + 1, y), (x + 1, y + 1))
            forward = []
            for (px, py), (vx, vy) in zip(corners, grid):
                dx, dy = _inset_corner(cells, vx, vy, x, y)
                forward.append(Vec3(px + dx, py + dy, _FRONT))
            rear = [Vec3(px, py, _BACK) for px, py in corners]
            edge = [Vec3(px, py, _FRONT - _BEVEL) for px, py in corners]
            mesh.quad(*forward, front)
            mesh.quad(*rear, back)
            for i, exposed in enumerate(boundary):
                if not exposed:
                    continue
                j = (i + 1) % 4
                dx, dy = sides[i]
                outward = Vec3(dx, -dy, 0)
                mesh.quad(edge[i], edge[j], rear[j], rear[i], outward)
                mesh.quad(forward[i], forward[j], edge[j], edge[i], (outward + front).unit())

    return mesh.build()


@dataclass(frozen=True, slots=True)
class Letter:
    glyph: str
    offset: float
    mesh: Mesh


class TextMeshGenerator:
    def __init__(self) -> None:
        widths = [len(_GLYPHS[c][0]) if c != " " else 3 for c in GREETING]
        cursor = -((sum(widths) + (len(widths) - 1) * _SPACING) * _CELL) / 2
        self.letters = []
        for glyph, width in zip(GREETING, widths):
            if glyph != " ":
                offset = (cursor + width * _CELL / 2) / _ORBIT_RADIUS
                self.letters.append(Letter(glyph, offset, glyph_mesh(glyph)))
            cursor += (width + _SPACING) * _CELL

    @staticmethod
    def placement(letter: Letter, seconds: float) -> tuple[Vec3, Mat3]:
        angle = (seconds % ORBIT_PERIOD) * tau / ORBIT_PERIOD + letter.offset
        y = 1.91 + 0.11 * sin(angle) + 0.09 * letter.offset
        yaw = angle - 0.57 * sin(angle) * max(0.0, cos(angle))
        return (
            Vec3(_ORBIT_RADIUS * sin(angle), y, _ORBIT_RADIUS * cos(angle)),
            Mat3.yaw_pitch(yaw, 0.04 * sin(angle + 0.7)),
        )

    def draw(self, renderer: SoftwareRenderer, seconds: float) -> None:
        for letter in self.letters:
            position, rotation = self.placement(letter, seconds)
            renderer.mesh(letter.mesh, _TEXT_GOLD, position=position, rotation=rotation, surface=TEXT_SURFACE)
