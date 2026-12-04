"""Authored bouquet supports, wrapping and extruded lettering for Rose M8."""

from functools import lru_cache

import numpy as np

from ..graphics3d.extrude import extrude_strokes
from ..graphics3d.geometry import merge_point_clouds, sample_curve
from ..graphics3d.pointcloud import PointCloud
from .rose_geometry import (
    EDGE, GOLD, GREETING, _STROKES, _leaf, _loose_petal, _ribbon, _stem, _wrap,
)
from .rose_m8_petals import DENSITY, LEAF_RIB, TYPE_SIDE, rose_rig

# The highest rose and left rose frame a shallow diagonal. The two shorter
# heads sit in front and the right shoulder avoids crowding their petals.
FLOWERS = (
    ((-1.69, 3.73, -.28), .83, .70, "velvet", 1.44),
    ((-.34, 4.69, -.63), .92, .87, "scarlet", 1.82),
    ((1.29, 4.23, -.52), .88, .65, "coral", 1.70),
    ((-.83, 3.31, .83), .91, .98, "rose", 2.04),
    ((.91, 3.25, .94), .85, .83, "carmine", 2.27),
)
LEAVES = (
    ((-.60, 2.42, .08), (-2.46, 2.96, .25), .35),
    ((-.94, 3.09, -.02), (-2.63, 3.58, -.31), .34),
    ((.60, 2.40, .14), (2.55, 2.89, .28), .38),
    ((.72, 3.15, -.18), (2.36, 3.61, -.39), .32),
    ((-.26, 2.73, .52), (-1.57, 2.84, 1.19), .30),
    ((.26, 2.71, .56), (1.66, 2.97, 1.12), .31),
    ((.21, 3.04, -.42), (.84, 4.42, -.76), .28),
    ((-.08, 3.24, -.50), (-.83, 4.51, -1.0), .28),
)


def recolor(cloud, *, colors=None, reveal=None, material_ids=None, offset=None):
    positions = cloud.positions if offset is None else cloud.positions + offset
    return PointCloud(positions, cloud.normals, cloud.colors if colors is None else colors,
                      cloud.material_ids if material_ids is None else material_ids,
                      reveal_times=cloud.reveal_times if reveal is None else reveal, attributes=cloud.attributes)


def _title(spacing):
    cursor = 0.0
    paths = []
    for letter in GREETING:
        if letter == " ":
            cursor += .40
            continue
        width, strokes = _STROKES[letter]
        paths.extend(np.asarray(stroke) + (cursor, 0) for stroke in strokes)
        cursor += width + .18
    center = (cursor - .18) / 2
    title = extrude_strokes((path - (center, .46) for path in paths), width=.112, depth=.24,
                            spacing=spacing, color=(.76, .48, .235), material_id=GOLD,
                            side_material_id=EDGE)
    # Within the existing extrusion, vertical front-edge facets and deep
    # sides use different response values. Planar front strokes get no glitter.
    direction = title.normals[:, 2]
    ids = np.where(title.material_ids == GOLD, GOLD,
                   np.where((direction > -.95) & (title.positions[:, 2] >= 0), EDGE, TYPE_SIDE))
    return recolor(title, material_ids=ids)


def _greenery(petal_sampling):
    pieces = []
    for index, (origin, *_unused) in enumerate(FLOWERS):
        stem = _stem(origin, (10, 44))
        pieces.append(recolor(stem, reveal=.16 + .33 * stem.positions[:, 1] + .055 * index))
    for i, (a, b, width) in enumerate(LEAVES):
        leaf = _leaf(a, b, width, petal_sampling)
        delta = np.asarray(b) - a
        age = .64 + .30 * a[1]
        progress = np.clip((leaf.positions - a) @ delta / np.dot(delta, delta), 0, 1)
        shade = (.84 + .11 * np.sin(progress * 4 + i))[:, None]
        pieces.append(recolor(leaf, colors=leaf.colors * shade, reveal=age + .55 * progress))

        def rib(t):
            return (a + t[:, None] * delta
                    + (.15 * np.sin(np.pi * t) ** .78 + .012)[:, None] * (0, 1, 0))

        vein = sample_curve(rib, (.12, .94), 19, normal=lambda t: (0, 1, 0),
                            color=(.037, .262, .106), material_id=LEAF_RIB)
        pieces.append(recolor(vein, reveal=np.linspace(age + .10, age + .62, len(vein.positions))))
    return merge_point_clouds(*pieces)


@lru_cache(maxsize=8)
def bouquet_parts(quality, seed):
    samples = DENSITY[quality]
    head_specs = []
    for i, (origin, scale, lean, palette, start) in enumerate(FLOWERS):
        rng = np.random.default_rng(seed + 121 + i)
        head_specs.append((origin, scale * rng.uniform(.94, 1.06), lean,
                           rng.uniform(-.16, .16), start + rng.uniform(0, .16)))
    rigs = tuple(rose_rig(quality, part[3], seed + i * 31) for i, part in enumerate(FLOWERS))
    wide = max(24, samples[0] * 2 + 4)
    paper = merge_point_clouds(*_wrap((wide, samples[1] + 7)))
    paper = recolor(paper, colors=paper.colors * (.99, 1.04, 1.11),
                    reveal=3.58 + .17 * paper.positions[:, 1])
    wing_rows = samples[1] + 2
    bow = []
    for index, piece in enumerate(_ribbon((wide, wing_rows))):
        colors = piece.colors * (.63, .70, .86)
        offset = None
        if index in (1, 3):
            u, v = np.meshgrid(np.linspace(0, 2*np.pi, wide, endpoint=False),
                               np.linspace(-1, 1, wing_rows), indexing="ij")
            rim = np.abs(v.ravel()) ** 7
            sheen = .34 + .83 * np.maximum(np.sin(u.ravel() + index * .18), 0)
            colors = colors * (sheen + .22 * rim)[:, None] + rim[:, None] * (.24, .092, .10)
            offset = ((-.085 if index == 1 else .085), .055, .10)
        elif index == 5:
            ridge = np.exp(-((piece.positions[:, 0] + .032) / .060) ** 2)
            colors = piece.colors * (1.04, 1.42, 1.23) + ridge[:, None] * (.25, .071, .092)
            offset = (0, .025, .20)
        bow.append(recolor(piece, colors=colors,
                           reveal=4.52 + .22 * np.abs(piece.positions[:, 0]), offset=offset))
    ribbon = merge_point_clouds(*bow)
    spacing = {"low": .065, "medium": .046, "high": .034, "ultra": .026}[quality]
    stages = [("greenery", _greenery(samples)), ("paper", paper), ("ribbon", ribbon),
              ("title", _title(spacing))]
    stages.extend((i, rig.cloud) for i, rig in enumerate(rigs))
    return tuple(stages), rigs, tuple(head_specs), _loose_petal((11, 7))
