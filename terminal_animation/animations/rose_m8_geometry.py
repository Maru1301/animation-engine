"""Authored bouquet supports, wrapping and extruded lettering for Rose M8."""

from functools import lru_cache

import numpy as np

from ..graphics3d.extrude import extrude_strokes
from ..graphics3d.geometry import merge_point_clouds, sample_curve
from ..graphics3d.pointcloud import PointCloud
from .rose_geometry import (
    EDGE, GOLD, GREETING, _STROKES, _leaf, _loose_petal, _ribbon, _stem, _wrap,
)
from .rose_hybrid_tea import hybrid_tea_rig
from .rose_m8_petals import DENSITY, LEAF_RIB, TYPE_SIDE

# The highest rose and left rose frame a shallow diagonal. The two shorter
# heads sit in front and the right shoulder avoids crowding their petals.
FLOWERS = (
    ((-1.63, 3.90, -.44), .77, .82, "velvet", 1.44),
    ((-.28, 4.66, -.81), .83, 1.09, "scarlet", 1.74),
    ((1.50, 4.26, -.50), .78, .89, "coral", 1.65),
    ((-.95, 3.15, .87), .84, .94, "rose", 1.98),
    ((1.05, 3.15, 1.10), .79, 1.08, "carmine", 2.23),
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
                            spacing=spacing, color=(.86, .56, .162), material_id=GOLD,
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
        pieces.append(recolor(stem, colors=np.broadcast_to((.020, .238, .095), stem.colors.shape),
                              reveal=.16 + .33 * stem.positions[:, 1] + .055 * index))
    for i, (a, b, width) in enumerate(LEAVES):
        leaf = _leaf(a, b, width, petal_sampling)
        delta = np.asarray(b) - a
        age = .64 + .30 * a[1]
        progress = np.clip((leaf.positions - a) @ delta / np.dot(delta, delta), 0, 1)
        shade = (.84 + .11 * np.sin(progress * 4 + i))[:, None]
        pieces.append(recolor(leaf, colors=leaf.colors * (.68, 1.43, 1.11) * shade,
                              reveal=age + .55 * progress))

        def rib(t):
            return (a + t[:, None] * delta
                    + (.15 * np.sin(np.pi * t) ** .78 + .012)[:, None] * (0, 1, 0))

        vein = sample_curve(rib, (.12, .94), 19, normal=lambda t: (0, 1, 0),
                            color=(.039, .322, .144), material_id=LEAF_RIB)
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
    rigs = tuple(hybrid_tea_rig(quality, part[3], seed + i * 31) for i, part in enumerate(FLOWERS))
    wide = max(24, samples[0] * 2 + 4)
    paper = merge_point_clouds(*_wrap((wide, samples[1] + 7)))
    paper = recolor(paper, colors=paper.colors * (1.07, .88, .69),
                    reveal=3.58 + .17 * paper.positions[:, 1])
    wing_rows = samples[1] + 2
    bow = []
    for index, piece in enumerate(_ribbon((wide, wing_rows))):
        colors = np.broadcast_to((.48, .023, .138), piece.colors.shape)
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
            colors = np.asarray((.58, .071, .185)) + ridge[:, None] * (.19, .066, .084)
            offset = (0, .025, .20)
        bow.append(recolor(piece, colors=colors,
                           reveal=4.52 + .22 * np.abs(piece.positions[:, 0]), offset=offset))
    ribbon = merge_point_clouds(*bow)
    spacing = {"low": .065, "medium": .046, "high": .034, "ultra": .026}[quality]
    stages = [("greenery", _greenery(samples)), ("paper", paper), ("ribbon", ribbon),
              ("title", _title(spacing))]
    stages.extend((i, rig.cloud) for i, rig in enumerate(rigs))
    petal = _loose_petal((11, 7))
    petal = recolor(petal, colors=np.broadcast_to((.68, .112, .243), petal.colors.shape))
    return tuple(stages), rigs, tuple(head_specs), petal
