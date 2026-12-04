"""Seeded boughs, shoots, and decorations for the M8 Christmas scene."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, tau

import numpy as np

from ..graphics3d.geometry import cylinder, merge_point_clouds, sphere
from ..graphics3d.math3d import Vec3
from ..graphics3d.pointcloud import PointCloud
from .christmas_m4_geometry import (
    BAUBLE, GARLAND, NEEDLE, PINE, WOOD, _place, cloud, linear_rgb,
)
from .christmas_tree import TREE_HEIGHT, Bulb


# Attachment heights and crown reach. The separate roots and curled tips
# leave room for the lower boughs to read through the upper layers.
TIERS = ((.86, 2.48, 8), (1.53, 2.34, 8), (2.28, 1.95, 7),
         (3.02, 1.59, 7), (3.82, 1.16, 6), (4.55, .78, 5), (5.03, .45, 4))
RESOLUTION = {"low": (14, 8), "medium": (20, 10),
              "high": (24, 12), "ultra": (34, 16)}
LIGHTS = ((255, 180, 62), (255, 218, 130), (249, 84, 62), (151, 213, 200))


@dataclass(frozen=True)
class Branch:
    root: tuple[float, float, float]
    yaw: float
    reach: float
    curl: float
    sweep: float
    width: float
    thickness: float
    birth: float
    duration: float
    tone: float

    def center(self, t):
        forward = np.array((cos(self.yaw), 0, sin(self.yaw)))
        across = np.array((-sin(self.yaw), 0, cos(self.yaw)))
        return (self.root + self.reach * t[..., None] * forward
                + self.sweep * t[..., None] ** 2 * across
                + (self.curl * t - (.21 * self.reach) * t ** 2 + .32 * t ** 5)[..., None]
                * (0, 1, 0))


def _shoot(branch, t, theta):
    sine = np.sin(np.pi * t)
    profile = sine ** .65 * (1.08 - .49 * t)
    side = np.array((-sin(branch.yaw), 0, cos(branch.yaw)))
    wave = 1 + .09 * np.cos(theta * 3 + 7 * t + branch.yaw)
    return (branch.center(t) + (branch.width * profile * wave * np.cos(theta))[..., None] * side
            + (branch.thickness * profile * np.sin(theta))[..., None] * (0, 1, 0))


def _sample(branch, counts, *, secondary=False):
    along, radial = counts
    t, theta = np.meshgrid(np.linspace(.018, .995, along),
                           np.linspace(0, tau, radial, endpoint=False), indexing="ij")
    # Differentiate the surface in its own branch frame.
    dt = _shoot(branch, t + .001, theta) - _shoot(branch, t - .001, theta)
    da = _shoot(branch, t, theta + .001) - _shoot(branch, t, theta - .001)
    normals = np.cross(dt, da)
    facing = np.sin(theta)
    crown = np.clip(.45 + .55 * facing, 0, 1) ** 1.5
    exposed = np.clip((t - .22) / .65, 0, 1)
    exposure = branch.tone * (.48 + .68 * crown + .32 * exposed)
    shadow, sunlit = np.asarray(((.021, .181, .118), (.058, .295, .142)))
    colors = (shadow + crown[..., None] * (sunlit - shadow)) * exposure[..., None]
    # Mark only exposed ends and outward-facing side shoots with stroke glyphs.
    needle = (t > (.77 if secondary else .89)) & (np.cos(theta) > .68)
    reveals = branch.birth + branch.duration * (.76 * t + .24 * t ** 2)
    return cloud(_shoot(branch, t, theta).reshape(-1, 3), normals.reshape(-1, 3),
                 colors.reshape(-1, 3), np.where(needle, NEEDLE, PINE).ravel(),
                 reveal=reveals.ravel(), tangents=dt.reshape(-1, 3))


def _timed(source, reveal):
    return PointCloud(source.positions, source.normals, source.colors, source.material_ids,
                      reveal_times=reveal, attributes=source.attributes)


def _decorations(branches, spacing, seed):
    rng = np.random.default_rng(seed + 192)
    ornaments, strands, bulbs = [], [], []
    for tier, ring in enumerate(branches):
        anchors = []
        for i, branch in enumerate(ring):
            radial = np.array((cos(branch.yaw), 0, sin(branch.yaw)))
            anchor = branch.center(np.array(.76)) + radial * .11 - (0, .115, 0)
            anchors.append(anchor)
            if tier < 5 and (tier + i) % 2 == 0:
                center = branch.center(np.array(.88)) + radial * .04 - (0, .19, 0)
                color = (187, 38, 48) if (tier + i) % 3 else (238, 177, 66)
                ball = sphere(rng.uniform(.093, .134), (12, 7), color=linear_rgb(color), material_id=BAUBLE)
                ball = _place(ball, Vec3(*center))
                ornaments.append(_timed(ball, 3.12 + tier * .22 + rng.uniform(0, .24)
                                        + (ball.positions[:, 1].max() - ball.positions[:, 1]) * .82))
            if tier < 6:
                lamp = branch.center(np.array(.73 + rng.uniform(0, .22))) + radial * .065 + (0, .084, 0)
                bulbs.append(Bulb(Vec3(*lamp), LIGHTS[(i + 2 * tier) % len(LIGHTS)],
                                  rng.uniform(0, tau), rng.uniform(.86, 1.62)))
        if tier in (0, 2, 4):
            for i, (left, right) in enumerate(zip(anchors, anchors[1:] + anchors[:1])):
                t = np.linspace(0, 1, 18 if spacing < .052 else 12, endpoint=False)
                middle = left[None, :] * (1 - t[:, None]) + right[None, :] * t[:, None]
                middle[:, 1] -= .12 * np.sin(np.pi * t)
                outward = middle.copy()
                outward[:, 1] = .60
                middle[:, (0, 2)] *= 1 + .13 * np.sin(np.pi * t)[:, None]
                color = linear_rgb((216, 159, 62)) * (.70 + .26 * np.cos(18 * t) ** 2)[:, None]
                strands.append(cloud(middle, outward, color, GARLAND,
                                     reveal=3.48 + tier * .19 + .14 * (t + i) / len(ring)))
    return merge_point_clouds(*ornaments, *strands), tuple(bulbs)


@lru_cache(maxsize=8)
def canopy_geometry(seed, quality):
    """Generate paired parent/child geometry once, in local tree coordinates."""
    rng = np.random.default_rng(seed)
    counts = RESOLUTION[quality]
    spacing = .58 / counts[0] + .025
    bark = cylinder(.125, TREE_HEIGHT, (15, 70), capped=False,
                    color=linear_rgb((121, 79, 48)), material_id=WOOD)
    bark = _place(bark, Vec3(0, TREE_HEIGHT * .5, 0))
    pieces = [_timed(bark, .10 + bark.positions[:, 1] * .43)]
    rings = []
    for tier, (height, reach, count) in enumerate(TIERS):
        start = rng.uniform(0, tau)
        # Random draws are independent of tessellation quality.
        ring = []
        for i in range(count):
            yaw = start + i * tau / count + rng.uniform(-.16, .16)
            length = reach * (.97 + .13 * cos(3 * yaw + tier) + rng.uniform(-.09, .12))
            branch = Branch((.06 * cos(yaw), height + rng.uniform(-.11, .11), .06 * sin(yaw)),
                            yaw, length, rng.uniform(.24, .48), rng.uniform(-.25, .25),
                            max(.16, reach * rng.uniform(.27, .35)), max(.095, .144 * length),
                            .52 + tier * .43 + rng.uniform(0, .19), .96 + .16 * length,
                            rng.uniform(.90, 1.14))
            ring.append(branch)
            pieces.append(_sample(branch, counts))
            for t, side in ((.35, -1), (.49, 1), (.69, -1), (.75, 1)):
                child_reach = length * rng.uniform(.26, .42) * (1 - .35 * t)
                child = Branch(tuple(branch.center(np.array(t))), yaw + side * rng.uniform(.66, 1.20),
                               child_reach, rng.uniform(.07, .24), rng.uniform(-.12, .12),
                               max(.074, child_reach * .34), max(.066, child_reach * .20),
                               branch.birth + branch.duration * t + rng.uniform(.05, .20), .69,
                               rng.uniform(.83, 1.17))
                pieces.append(_sample(child, (max(8, counts[0] // 2), max(6, counts[1] // 2)),
                                      secondary=True))
        rings.append(ring)
    return merge_point_clouds(*pieces), *_decorations(rings, spacing, seed)
