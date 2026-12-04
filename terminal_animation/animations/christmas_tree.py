"""Static procedural pine, ornaments, star and wrapped gifts."""

import math
import random
from dataclasses import dataclass
from functools import lru_cache

from ..colors import RGB
from ..graphics3d.lighting import Material
from ..graphics3d.math3d import Mat3, Vec3
from ..graphics3d.raster import Mesh, MeshBuilder, SoftwareRenderer

TREE_HEIGHT = 5.56
FOLIAGE = 1
STAR_POSITION = Vec3(0, TREE_HEIGHT + 0.20, 0.02)
GOLD = Material((255, 181, 57), 0.87)
_RED = Material((215, 24, 42), 0.9)
_BARK = Material((92, 54, 35))
_LIGHTS: tuple[RGB, ...] = (
    (255, 209, 112), (255, 217, 140), (255, 106, 55),
    (255, 65, 88), (102, 211, 255), (116, 255, 179),
)
PINE_COLORS: tuple[Material, ...] = tuple(Material(c) for c in (
    (15, 62, 43), (21, 82, 56), (31, 104, 67), (43, 123, 78), (53, 145, 91),
    (42, 129, 98), (32, 115, 86), (62, 146, 101),
))


def pine_radius(y: float) -> float:
    return 2.52 * max(0.0, 1 - y / TREE_HEIGHT) ** 0.92


@dataclass(frozen=True, slots=True)
class Sprig:
    position: Vec3
    normal: Vec3
    direction: Vec3
    radius: float
    material: Material
    exposure: float


@dataclass(frozen=True, slots=True)
class Bulb:
    position: Vec3
    color: RGB
    phase: float
    speed: float


@dataclass(frozen=True, slots=True)
class Gift:
    position: Vec3
    size: Vec3
    yaw: float
    paper: Material
    ribbon: Material


GIFTS = (
    Gift(Vec3(-1.89, 0, 0.74), Vec3(0.67, 0.57, 0.61), -0.32,
         Material((185, 24, 46)), Material((253, 203, 108), 0.48)),
    Gift(Vec3(-1.04, 0, 1.51), Vec3(0.91, 0.49, 0.65), 0.28,
         Material((31, 109, 160)), Material((222, 221, 180), 0.55)),
    Gift(Vec3(0.05, 0, 1.43), Vec3(0.54, 0.71, 0.53), -0.11,
         Material((155, 39, 106)), Material((245, 174, 73), 0.55)),
    Gift(Vec3(1.05, 0, 1.53), Vec3(0.94, 0.62, 0.70), -0.32,
         Material((187, 37, 39)), Material((248, 188, 91), 0.6)),
    Gift(Vec3(1.98, 0, 0.79), Vec3(0.70, 0.40, 0.60), 0.25,
         Material((46, 118, 100)), Material((242, 185, 103), 0.63)),
    Gift(Vec3(2.46, 0, 0.10), Vec3(0.53, 0.28, 0.48), -0.3,
         Material((88, 66, 157)), Material((251, 207, 121), 0.64)),
)


def _cylinder(builder: MeshBuilder, a: Vec3, b: Vec3, ra: float, rb: float, sides: int = 7) -> None:
    axis = (b - a).unit()
    tangent = axis.cross(Vec3(0, 0, 1)).unit()
    bitangent = axis.cross(tangent)
    ring = [tangent * math.cos(math.tau * i / sides) + bitangent * math.sin(math.tau * i / sides)
            for i in range(sides)]
    for i, first in enumerate(ring):
        second = ring[(i + 1) % sides]
        builder.quad(a + first * ra, a + second * ra, b + second * rb, b + first * rb,
                     (first + second).unit())


@lru_cache
def _box(w: float, h: float, d: float, y: float = 0) -> Mesh:
    x, z = w / 2, d / 2
    a, b, c, e = Vec3(-x,y,z), Vec3(x,y,z), Vec3(x,y,-z), Vec3(-x,y,-z)
    top = Vec3(0,h,0)
    at, bt, ct, et = a+top, b+top, c+top, e+top
    mesh = MeshBuilder()
    for p, q, r, s in ((a,b,bt,at),(b,c,ct,bt),(c,e,et,ct),(e,a,at,et),
                       (at,bt,ct,et),(e,c,b,a)):
        mesh.quad(p, q, r, s)
    return mesh.build()


def _star() -> Mesh:
    mesh = MeshBuilder()
    for side in (-1, 1):
        ring = []
        for i in range(10):
            theta = math.pi / 2 + i * math.pi / 5
            radius = 0.49 if i % 2 == 0 else 0.191
            ring.append(Vec3(radius * math.cos(theta), radius * math.sin(theta), 0.032 * side))
        tip = Vec3(0, 0, 0.15 * side)
        for i, a in enumerate(ring):
            b = ring[(i + 1) % len(ring)]
            if side < 0:
                a, b = b, a
            mesh.quad(tip, a, b, b)
    return mesh.build()


class ProceduralTreeGenerator:
    def __init__(self, seed: int) -> None:
        rng = random.Random(seed)
        wood = MeshBuilder()
        _cylinder(wood, Vec3(0, 0, 0), Vec3(0, TREE_HEIGHT, 0), 0.162, 0.027, 9)
        self.sprigs: list[Sprig] = []
        self.ornaments: list[tuple[Vec3, float, Material]] = []
        self.bulbs: list[Bulb] = []
        for tier, (center_y, count) in enumerate(self._tiers()):
            offset = rng.random() * math.tau
            for branch in range(count):
                theta = offset + branch * math.tau / count + rng.uniform(-0.12, 0.12)
                radial = Vec3(math.cos(theta), 0, math.sin(theta))
                across = Vec3(-radial.z, 0, radial.x)
                y = center_y + rng.uniform(-0.107, 0.107)
                length = pine_radius(y) * rng.uniform(0.86, 1.19)
                droop = rng.uniform(0.13, 0.32) * (0.4 + length * 0.4)
                lift = rng.uniform(0.17, 0.35)
                y, length, droop, lift = self._branch(tier, theta, y, length, droop, lift)
                origin = Vec3(0, y, 0)
                tip = origin + radial * length + Vec3(0, lift, 0)
                if tier < 14:
                    middle = origin + radial * (length * 0.57) - Vec3(0, droop * 0.65, 0)
                    _cylinder(wood, origin, middle, 0.028, 0.016, 5)
                    _cylinder(wood, middle, tip, 0.016, 0.006, 5)
                for j in range(11):
                    fraction = 0.13 + j * 0.085
                    center = origin + radial * (length * fraction) + Vec3(
                        0, lift * fraction - droop * math.sin(math.pi * fraction), 0,
                    )
                    spread = (0.13 + 0.18 * length) * (1 - 0.72 * fraction)
                    for side in (-1, 1):
                        end = center + across * (side * spread * rng.uniform(0.6, 1.25))
                        end += radial * (0.16 * length * (1 - fraction)) + Vec3(0, 0.11, 0)
                        self._needles(rng, center, end, radial, across, length, fraction)
                if (branch + tier * 3) % 4 == 0 and tier < 15:
                    position = tip + radial * 0.025 - Vec3(0, rng.uniform(0.15, 0.22), 0)
                    self.ornaments.append((position, rng.uniform(0.093, 0.142),
                                           _RED if rng.random() < 0.59 else GOLD))
                if (branch + tier) % 2 == 0:
                    where = tip + radial * rng.uniform(-0.08, 0.035) + Vec3(0, 0.045, 0)
                    self.bulbs.append(Bulb(where, rng.choice(_LIGHTS), rng.random() * math.tau,
                                           rng.uniform(0.9, 2.7)))
        self.wood = wood.build()
        self.star = _star()
        self.garland = self._garland()

    @staticmethod
    def _tiers():
        return ((0.59 + tier * 0.286, 13 - tier // 2) for tier in range(17))

    @staticmethod
    def _branch(tier, angle, y, length, droop, lift):
        return y, length, droop, lift

    def _needles(self, rng: random.Random, start: Vec3, tip: Vec3, radial: Vec3,
                 across: Vec3, length: float, fraction: float) -> None:
        direction = tip - start
        orientation = direction.unit()
        for _ in range(13):
            t = rng.random()
            spread = (0.075 + 0.055 * length) * (1 - t * 0.77)
            point = start + direction * t + across * rng.uniform(-spread, spread)
            point += Vec3(0, rng.uniform(-spread * 0.75, spread * 1.2), 0)
            point += radial * rng.uniform(-spread * 0.7, spread * 0.7)
            normal = (radial * rng.uniform(0.16, 1.0)
                      + across * rng.uniform(-0.71, 0.71)
                      + Vec3(0, rng.uniform(-0.25, 1.0), 0)).unit()
            shade = min(7, int(rng.random() * 5 + fraction * 3))
            self.sprigs.append(Sprig(
                point, normal, orientation, rng.uniform(0.025, 0.070) * (0.8 + length * 0.20),
                PINE_COLORS[shade], 0.48 + 0.52 * fraction,
            ))

    @staticmethod
    def _garland() -> list[tuple[Vec3, float]]:
        beads = []
        for i in range(770):
            t = i / 769
            theta = t * math.tau * 3.12 - 0.64
            y = 0.86 + 4.21 * t + 0.085 * math.sin(theta * 2)
            radius = pine_radius(y) + 0.055 + 0.10 * math.sin(theta * 3 + 0.7)
            beads.append((Vec3(radius * math.cos(theta), y, radius * math.sin(theta)),
                          0.037 if i % 3 == 0 else 0.024))
        return beads

    def draw(self, renderer: SoftwareRenderer) -> None:
        renderer.mesh(self.wood, _BARK)
        shade = renderer.lighting.shade
        for sprig in self.sprigs:
            color = shade(sprig.normal, sprig.position, sprig.material, sprig.exposure)
            renderer.splat(sprig.position, sprig.radius, color, FOLIAGE)
        for point, radius in self.garland:
            normal = Vec3(point.x, 0.4, point.z).unit()
            renderer.splat(point, radius, shade(normal, point, GOLD, 0.78))
        for point, radius, material in self.ornaments:
            renderer.sphere(point, radius, material)
            renderer.splat(point + Vec3(0, radius, 0), radius * 0.21, 0xB89657)
        renderer.mesh(self.star, GOLD, position=STAR_POSITION, rotation=Mat3.yaw_pitch(-0.10))
        for gift in GIFTS:
            self._draw_gift(renderer, gift)

    @staticmethod
    def _draw_gift(renderer: SoftwareRenderer, gift: Gift, *, surface: int = 0) -> None:
        w, h, d = gift.size.x, gift.size.y, gift.size.z
        transform = Mat3.yaw_pitch(gift.yaw)
        renderer.mesh(_box(w, h, d), gift.paper, position=gift.position, rotation=transform, surface=surface)
        lid_offset = gift.position + Vec3(0, h - 0.095, 0)
        renderer.mesh(_box(w + 0.035, 0.105, d + 0.035), gift.paper,
                      position=lid_offset, rotation=transform, surface=surface)
        renderer.mesh(_box(w * 0.19, h + 0.022, d + 0.041), gift.ribbon,
                      position=gift.position, rotation=transform, surface=surface)
        renderer.mesh(_box(w + 0.041, h + 0.024, d * 0.18), gift.ribbon,
                      position=gift.position, rotation=transform, surface=surface)
        for side in (-1, 1):
            for i in range(10):
                a = math.tau * i / 10
                point = Vec3(side * w * (0.10 + 0.105 * math.cos(a)),
                             h + 0.046 + 0.042 * math.sin(a), 0.035 * math.sin(a))
                renderer.sphere(gift.position + transform.apply(point), 0.024, gift.ribbon, surface=surface)
        renderer.sphere(gift.position + Vec3(0, h + 0.035, 0), 0.043, gift.ribbon, surface=surface)
