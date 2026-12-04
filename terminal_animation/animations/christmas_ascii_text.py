"""Continuous stroke meshes for a gold greeting carried around a 3D orbit."""

import math
from functools import lru_cache

from ..graphics3d.ascii import TEXT_BEVEL, TEXT_FACE, TEXT_SIDE
from ..graphics3d.lighting import Material
from ..graphics3d.math3d import Mat3, Vec3
from ..graphics3d.raster import MeshBuilder, SoftwareRenderer
from .christmas_text import GREETING

_RADIUS = 4.85
_GOLD = Material((255, 200, 79), 0.92)
_FRONT = 0.125
_BACK = -0.10
_LIP = 0.028


def rotation_angle(seconds: float, speed: float, direction: str) -> float:
    """Positive speed defaults to screen-right-to-left on the near hemisphere."""
    if speed == 0:
        return 0.0
    radians = math.radians(speed)
    angle = (seconds % (math.tau / radians)) * radians
    return -angle if direction == "left" else angle


def orbit_point(angle: float, height: float = 0, radius: float = _RADIUS) -> Vec3:
    return Vec3(radius * math.sin(angle), height, radius * math.cos(angle))


def _curve(start, first, second, end, steps=7):
    return [
        tuple(a * (1-t)**3 + 3*b*t*(1-t)**2 + 3*c*t*t*(1-t) + d*t**3
              for a, b, c, d in zip(start, first, second, end))
        for t in (i / steps for i in range(steps + 1))
    ]


def _design(glyph: str):
    # Coordinates describe smooth monoline letterforms, with distinct x-height
    # and open counters. The widths include side bearings.
    if glyph == "M":
        return 0.92, [[(0.08,0),(0.08,1.16),(0.46,0.59),(0.84,1.16),(0.84,0)]]
    if glyph == "e":
        outer = _curve((0.54,0.13),(0.16,-0.19),(-0.02,0.18),(0.08,0.48))
        upper = _curve(outer[-1],(0.15,0.84),(0.56,0.94),(0.57,0.45))
        return 0.69, [outer + upper[1:] + [(0.08,0.43)]]
    if glyph == "r":
        return 0.52, [[(0.08,0),(0.08,0.77)],
                      _curve((0.10,0.54),(0.15,0.79),(0.34,0.89),(0.45,0.74))]
    if glyph == "y":
        arm = _curve((0.07,0.77),(0.12,0.43),(0.19,0.17),(0.42,0.18))
        tail = _curve((0.56,0.77),(0.46,0.26),(0.46,-0.27),(0.15,-0.29))
        return 0.66, [arm, tail]
    if glyph == "X":
        return 0.87, [[(0.08,1.14),(0.78,0.02)],[(0.78,1.14),(0.08,0.02)]]
    if glyph == "'":
        return 0.23, [_curve((0.14,1.19),(0.17,1.06),(0.10,1.00),(0.07,0.94),4)]
    if glyph == "m":
        return 1.04, [[(0.08,0),(0.08,0.77)], [(0.50,0.52),(0.50,0)],
                      [(0.94,0.52),(0.94,0)],
                      _curve((0.08,0.51),(0.11,0.86),(0.49,0.96),(0.50,0.52)),
                      _curve((0.50,0.51),(0.55,0.88),(0.93,0.95),(0.94,0.52))]
    if glyph == "a":
        part1 = _curve((0.55,0.64),(0.33,0.98),(0.07,0.78),(0.08,0.40))
        part2 = _curve(part1[-1],(0.07,-0.01),(0.32,-0.12),(0.56,0.22))
        return 0.66, [part1 + part2[1:], [(0.57,0),(0.57,0.77)]]
    if glyph == "s":
        part1 = _curve((0.57,0.67),(0.22,0.94),(-0.14,0.63),(0.22,0.46))
        part2 = _curve(part1[-1],(0.93,0.31),(0.47,-0.15),(0.06,0.10))
        return 0.65, [part1 + part2[1:]]
    raise ValueError(glyph)


def _stroke(mesh, points, width, half_width):
    front = Vec3(0, 0, 1)
    back = Vec3(0, 0, -1)
    sections = []
    for i, (x, y) in enumerate(points):
        a, b = points[max(0, i-1)], points[min(len(points)-1, i+1)]
        direction = Vec3(b[0]-a[0], b[1]-a[1], 0).unit()
        normal = Vec3(-direction.y, direction.x, 0)
        p = Vec3(x-width/2, y, 0)
        sections.append((p, direction, normal))
    for (a, _, na), (b, _, nb) in zip(sections, sections[1:]):
        def ring(p, n, radius, depth):
            at = p + front * depth
            return at + n * radius, at - n * radius
        af, ar = ring(a, na, half_width - _LIP, _FRONT)
        bf, br = ring(b, nb, half_width - _LIP, _FRONT)
        ao, ap = ring(a, na, half_width, _FRONT - _LIP)
        bo, bp = ring(b, nb, half_width, _FRONT - _LIP)
        ab, ac = ring(a, na, half_width, _BACK)
        bb, bc = ring(b, nb, half_width, _BACK)
        side = (na + nb).unit()
        mesh.quad(af, bf, br, ar, front)
        mesh.quad(ab, bb, bc, ac, back)
        mesh.quad(af, bf, bo, ao, (side + front).unit())
        mesh.quad(ar, br, bp, ap, (front - side).unit())
        mesh.quad(ao, bo, bb, ab, side)
        mesh.quad(ap, bp, bc, ac, side * -1)
    for boundary, mult in ((sections[0], -1), (sections[-1], 1)):
        p, direction, normal = boundary
        extent = normal * half_width
        a, b = p + extent, p - extent
        mesh.quad(a + front * (_FRONT-_LIP), b + front * (_FRONT-_LIP),
                  b + front * _BACK, a + front * _BACK, direction * mult)
        face_a = p + normal * (half_width-_LIP) + front * _FRONT
        face_b = p - normal * (half_width-_LIP) + front * _FRONT
        mesh.quad(face_a, face_b, b + front * (_FRONT-_LIP), a + front * (_FRONT-_LIP),
                  (direction * mult + front).unit())


@lru_cache
def stroke_mesh(glyph: str):
    width, paths = _design(glyph)
    builder = MeshBuilder()
    for points in paths:
        _stroke(builder, points, width, 0.108 if glyph != "'" else 0.072)
    return width, builder.build()


def _surface(normal: Vec3) -> int:
    return TEXT_FACE if normal.z > 0.96 else TEXT_BEVEL if normal.z > 0.1 else TEXT_SIDE


class AsciiGreeting:
    def __init__(self) -> None:
        shapes = [(char, *stroke_mesh(char)) if char != " " else (char, 0.39, None) for char in GREETING]
        tracking = 0.170
        cursor = -(sum(width + tracking for _, width, _ in shapes) - tracking) / 2
        letters = []
        for char, width, mesh in shapes:
            if mesh is not None:
                letters.append((char, (cursor + width / 2) / _RADIUS, mesh))
            cursor += width + tracking
        self.letters = tuple(letters)

    @staticmethod
    def placement(offset: float, orbit: float) -> tuple[Vec3, Mat3]:
        angle = orbit + offset
        y = 1.97 + 0.09 * math.sin(angle) + 0.035 * offset
        # The normal follows the tangent frame. A slight turn toward the camera
        # on the near arc reduces edge foreshortening without flipping letters.
        yaw = angle - 0.71 * math.sin(angle) * max(0.0, math.cos(angle))
        return orbit_point(angle, y), Mat3.yaw_pitch(yaw, 0.045 * math.sin(angle + 0.5))

    def draw(self, renderer: SoftwareRenderer, orbit: float) -> None:
        for _, offset, mesh in self.letters:
            position, orientation = self.placement(offset, orbit)
            renderer.mesh(mesh, _GOLD, position=position, rotation=orientation, face_surface=_surface)
