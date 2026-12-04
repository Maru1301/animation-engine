"""Christmas V4's shaped canopy and foreground greeting composition."""

import math
import random
from functools import lru_cache

from ..graphics3d.math3d import Camera3D, Mat3, Vec3
from ..graphics3d.raster import Mesh
from .christmas_ascii_text import AsciiGreeting, orbit_point, stroke_mesh
from .christmas_text import GREETING
from .christmas_tree import PINE_COLORS, ProceduralTreeGenerator, Sprig
from .christmas_v3 import EYE, FOV, TARGET, ChristmasSceneV3


class SculptedPine(ProceduralTreeGenerator):
    @staticmethod
    def _tiers():
        # Unequal vertical spacing leaves recognizable boughs and shadow gaps.
        return ((0.64, 12), (0.94, 9), (1.38, 12), (1.82, 10), (2.16, 9),
                (2.63, 10), (3.03, 8), (3.46, 8), (3.82, 7), (4.22, 7),
                (4.55, 6), (4.84, 5), (5.08, 4), (5.25, 4))

    @staticmethod
    def _branch(tier, angle, y, length, droop, lift):
        drift = math.sin(angle * 2 + tier * 0.91)
        cluster = math.cos(angle * 3 - tier * 0.78)
        y += 0.126 * drift + 0.055 * cluster
        length *= 0.95 + 0.24 * cluster + 0.17 * math.sin(angle + tier * 1.22)
        if (tier + 1) % 4 == 0:
            length *= 0.77
        return y, length, droop * (0.88 + 0.28 * cluster), lift * (0.77 + 0.23 * drift)

    def _needles(self, rng: random.Random, start: Vec3, tip: Vec3, radial: Vec3,
                 across: Vec3, length: float, fraction: float) -> None:
        direction = tip - start
        orientation = direction.unit()
        for _ in range(8 + round(7 * fraction)):
            t = rng.random()
            spread = (0.060 + 0.10 * length) * (1 - t * 0.73)
            side = rng.uniform(-spread, spread)
            lift = rng.uniform(-0.42, 0.93) * spread
            along = rng.uniform(-0.45, 0.48) * spread
            point = start + direction * t + across * side + Vec3(0, lift, 0) + radial * along
            normal = (radial * (0.38 + 0.48 * fraction)
                      + across * (0.55 * side / spread)
                      + Vec3(0, 0.58 + 0.43 * lift / spread, 0)).unit()
            exposure = min(1.04, 0.46 + 0.52 * fraction + 0.10 * lift / spread)
            color_index = min(7, int(fraction * 4.9 + rng.random() * 2.6))
            radius = rng.uniform(0.046, 0.077) * (0.77 + 0.22 * length - 0.12 * fraction)
            self.sprigs.append(Sprig(point, normal, orientation, radius, PINE_COLORS[color_index], exposure))

    def _garland(self):
        # Fit the loops to actual branches so lobes can hide parts of the strand.
        beads = []
        for band, height in enumerate((0.98, 2.12, 3.25, 4.30)):
            nodes = []
            for step in range(7):
                angle = math.tau * step / 7 + band * 0.48
                center = Vec3(math.cos(angle), 0, math.sin(angle))
                closest = min(self.bulbs, key=lambda bulb: (
                    1.45 * abs(bulb.position.y - height)
                    + 2.8 * (1 - Vec3(bulb.position.x, 0, bulb.position.z).unit().dot(center))
                )).position
                nodes.append(closest + center * 0.06)
            for left, right in zip(nodes, nodes[1:] + nodes[:1]):
                for step in range(13):
                    t = step / 13
                    point = left * (1 - t) + right * t - Vec3(0, 0.14 * math.sin(math.pi * t), 0)
                    beads.append((point, 0.028 if step % 3 else 0.035))
        return beads


@lru_cache
def _foreground_mesh(glyph: str) -> Mesh:
    _, mesh = stroke_mesh(glyph)
    return Mesh(tuple(vertex * 0.91 for vertex in mesh.vertices), mesh.faces)


class ForegroundGreeting(AsciiGreeting):
    radius = 5.56

    def __init__(self) -> None:
        camera = Camera3D(EYE, TARGET, 144, 44, FOV, pixel_aspect=2)
        letters = [(glyph, _foreground_mesh(glyph)) for glyph in GREETING if glyph != " "]
        outlines = []
        for _, mesh in letters:
            axes = zip(*((v.x, v.y, v.z) for v in mesh.vertices))
            limits = [(min(values), max(values)) for values in map(tuple, axes)]
            outlines.append([Vec3(x, y, z) for x in limits[0] for y in limits[1] for z in limits[2]])

        def bounds(index, angle):
            point, orientation = self.placement(angle, 0)
            xs = [camera.project(point + orientation.apply(q))[0] for q in outlines[index]]
            return min(xs), max(xs)

        def arrange(left):
            offsets = []
            right = left
            for index, (glyph, _) in enumerate(letters):
                gap = 2.4 if glyph == "X" else 0.85 if index else 0
                lo, hi = -1.15, 1.15
                for _ in range(17):
                    mid = (lo + hi) / 2
                    if bounds(index, mid)[0] < right + gap:
                        lo = mid
                    else:
                        hi = mid
                offsets.append(hi)
                right = bounds(index, hi)[1]
            return offsets, right

        left, right = 1.0, 27.0
        for _ in range(14):
            middle = (left + right) / 2
            _, extent = arrange(middle)
            if middle + extent < camera.width:
                left = middle
            else:
                right = middle
        offsets, _ = arrange((left + right) / 2)
        self.letters = tuple((glyph, angle, mesh) for (glyph, mesh), angle in zip(letters, offsets))

    @classmethod
    def placement(cls, offset: float, orbit: float) -> tuple[Vec3, Mat3]:
        angle = orbit + offset
        # Face toward the projection axis through the reading arc, then
        # transition back to each letter's tangent on the far hemisphere.
        yaw = angle - 0.96 * math.sin(angle) * max(0, math.cos(angle))
        y = 1.82 + 0.055 * math.sin(angle)
        return orbit_point(angle, y, cls.radius), Mat3.yaw_pitch(yaw, 0.021 * math.sin(angle))


class ChristmasSceneV4(ChristmasSceneV3):
    tree_factory = SculptedPine
    greeting_factory = ForegroundGreeting

    def _draw_subjects(self, yaw: float, orbit: float) -> None:
        foreground = max(0.0, math.cos(orbit))
        self.tree.draw(self._renderer, yaw, self.quality_level + 1, garland_gain=1 - 0.64 * foreground ** 3)
        self.greeting.draw(self._renderer, orbit)
