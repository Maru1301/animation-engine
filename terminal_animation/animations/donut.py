"""A rotating, shaded ASCII torus with per-cell depth testing."""

import math

from ..animation import Animation
from ..framebuffer import Framebuffer
from .geometry import Point3D, project, rotate

_GLYPHS = ".,-~:;=!*#$@"
_COLORS = tuple((134 + 11 * i, 62 + 16 * i, 32 + 13 * i) for i in range(len(_GLYPHS)))


def _torus_mesh() -> tuple[tuple[Point3D, Point3D], ...]:
    samples = []
    for ring in range(96):
        phi = math.tau * ring / 96
        cos_phi, sin_phi = math.cos(phi), math.sin(phi)
        for section in range(40):
            theta = math.tau * section / 40
            cos_theta, sin_theta = math.cos(theta), math.sin(theta)
            radius = 1.5 + 0.65 * cos_theta
            point = radius * cos_phi, radius * sin_phi, 0.65 * sin_theta
            normal = cos_theta * cos_phi, cos_theta * sin_phi, sin_theta
            samples.append((point, normal))
    return tuple(samples)


_MESH = _torus_mesh()


class Donut(Animation):
    def __init__(self) -> None:
        self.pitch = 0.68
        self.yaw = 0.25

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self.pitch = (self.pitch + 0.85 * elapsed) % math.tau
        self.yaw = (self.yaw + 0.57 * elapsed) % math.tau
        rotation = math.sin(self.pitch), math.cos(self.pitch), math.sin(self.yaw), math.cos(self.yaw)
        width, height = frame.width, frame.height
        scale = min(width / 2, height) * 1.02
        depths = [math.inf] * (width * height)

        for point, normal in _MESH:
            x, y, z = rotate(point, *rotation)
            depth = z + 5.5
            column, row = project((x, y, depth), width, height, scale)
            if not (0 <= column < width and 0 <= row < height):
                continue
            index = row * width + column
            if depth >= depths[index]:
                continue
            depths[index] = depth
            nx, ny, nz = rotate(normal, *rotation)
            light = max(0.0, min(1.0, -0.35 * nx + 0.55 * ny - 0.76 * nz))
            shade = round(light * (len(_GLYPHS) - 1))
            frame.put(column, row, _GLYPHS[shade], _COLORS[shade])
