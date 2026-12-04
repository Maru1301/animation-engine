"""A rotating perspective wireframe cube."""

import math
from itertools import combinations, product

from ..animation import Animation
from ..framebuffer import Framebuffer
from .geometry import line, project, rotate

_VERTICES = tuple(product((-1, 1), repeat=3))
_EDGES = tuple(
    (i, j)
    for i, j in combinations(range(len(_VERTICES)), 2)
    if sum(a != b for a, b in zip(_VERTICES[i], _VERTICES[j])) == 1
)
_SHADES = (
    (".", (43, 104, 150)),
    (":", (63, 149, 191)),
    ("+", (90, 199, 227)),
    ("#", (161, 240, 251)),
)


class Cube(Animation):
    def __init__(self) -> None:
        self.angle = 0.55

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self.angle = (self.angle + elapsed * 0.8) % (math.tau * 7)
        tilt = self.angle * 5 / 7
        rotation = math.sin(tilt), math.cos(tilt), math.sin(self.angle), math.cos(self.angle)
        scale = min(frame.width / 2, frame.height) * 1.02
        vertices = []
        for vertex in _VERTICES:
            x, y, z = rotate(vertex, *rotation)
            depth = 4.8 + z
            vertices.append((project((x, y, depth), frame.width, frame.height, scale), depth))

        # Draw distant edges first so nearer edges win at crossings.
        for i, j in sorted(_EDGES, key=lambda edge: -(vertices[edge[0]][1] + vertices[edge[1]][1])):
            start, near = vertices[i]
            end, far = vertices[j]
            shade = round((6.2 - (near + far) / 2) * 1.1)
            glyph, color = _SHADES[max(0, min(len(_SHADES) - 1, shade))]
            for x, y in line(start, end):
                frame.put(x, y, glyph, color)

        for (x, y), depth in sorted(vertices, key=lambda vertex: -vertex[1]):
            frame.put(x, y, "o", (213, 253, 255) if depth < 4.8 else (78, 162, 201))
