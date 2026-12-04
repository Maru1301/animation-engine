"""Three isolated rose surface studies, with no dependency from the product."""

from dataclasses import dataclass
from functools import lru_cache
from math import pi

import numpy as np

from terminal_animation.animations.rose_m8_petals import DENSITY, PetalWorkspace, rose_rig
from terminal_animation.animations.rose_petal_surfaces import Layer, arrange_petals, calyx, petal_grid, surface
from terminal_animation.graphics3d.deform import PointWorkspace, Transform
from terminal_animation.graphics3d.pointcloud import PointCloud


FORMS = {
    "a": (Layer("guard", 6, .95, .54, .69, .19, .14), Layer("shoulder", 6, .79, .67, .74, .33, .13),
          Layer("wrap", 5, .56, .80, .86, .68, .11), Layer("wrap", 4, .36, .94, 1.03, .91, .09),
          Layer("hood", 2, .24, .98, .83, 1.05, .08)),
    "b": (Layer("guard", 5, 1.08, .47, .84, .12, .23), Layer("shoulder", 6, .87, .64, .75, .31, .18),
          Layer("shoulder", 6, .66, .82, .73, .40, .15), Layer("wrap", 5, .43, 1.03, .87, .60, .11),
          Layer("hood", 4, .24, 1.16, .82, .91, .09)),
    "c": (Layer("guard", 7, 1.04, .53, .68, .23, .17), Layer("guard", 7, .90, .59, .68, .30, .17),
          Layer("shoulder", 7, .75, .64, .71, .41, .14), Layer("shoulder", 6, .60, .73, .74, .51, .14),
          Layer("wrap", 5, .40, .78, .88, .68, .11), Layer("hood", 3, .24, .82, .89, .76, .08)),
}
NAMES = {"m84": "M8.4 / Single carmine rose", "a": "A / Spiral Cup", "b": "B / Hybrid Tea", "c": "C / Garden Rose"}
SAMPLE_BUDGET = 5796  # M8.4 high: 18 × (22 × 14 + 14)


@dataclass(frozen=True)
class Flower:
    cloud: PointCloud
    grids: tuple[tuple[int, int], ...]
    boundaries: tuple[int, ...]
    petal_count: int
    petal_samples: int


def arrangement(form, seed):
    return arrange_petals(FORMS[form], seed, irregular=form == "c")


def make_cloud(patches, normals, colors, ids, grids, petal_count):
    cloud = PointCloud(np.concatenate(patches), np.concatenate(normals), np.concatenate(colors), np.concatenate(ids))
    boundaries = tuple(np.r_[0, np.cumsum([len(patch) for patch in patches])].tolist())
    return Flower(cloud, tuple(grids), boundaries, petal_count, boundaries[petal_count])


@lru_cache(maxsize=48)
def flower(form, bloom, seed, *, sample_budget=SAMPLE_BUDGET):
    patches, normals, colors, ids, grids = [], [], [], [], []
    if form == "m84":
        rig = rose_rig("high", "carmine", seed)
        workspace = PointWorkspace(rig.cloud)
        age = {0.0: 0, .54: 1.52, 1.0: 4.0}[bloom]
        PetalWorkspace(len(rig.delay)).evaluate(rig, age, Transform.from_pose(), workspace, slice(None))
        grid = DENSITY["high"]
        stride = (grid[0] + 1) * grid[1]
        patches.extend(workspace.positions.reshape(-1, stride, 3))
        normals.extend(workspace.normals.reshape(-1, stride, 3))
        colors.extend(workspace.colors.reshape(-1, stride, 3))
        ids.extend(rig.cloud.material_ids.reshape(-1, stride))
        grids.extend((grid,) * len(patches))
        petals = ()
    else:
        petals = arrangement(form, seed)
        scale = sample_budget / sum(.44 + .56 * petal.layer.radius * petal.layer.span for petal in petals)
    for petal in petals:
        u, v = petal_grid(petal, scale)
        grid = u.shape
        along = surface(petal, u + .0004, v, bloom) - surface(petal, u - .0004, v, bloom)
        across = surface(petal, u, v + .0004, bloom) - surface(petal, u, v - .0004, bloom)
        normal = np.cross(across, along)
        norm = np.linalg.norm(normal, axis=-1, keepdims=True)
        if not np.isfinite(norm).all() or np.min(norm) <= 1e-11:
            raise ValueError(f"Degenerate {form} petal derivatives at bloom {bloom}")
        lamina = surface(petal, u, v, bloom)
        # Fine pigment variations follow the blade. Overlap and shape do most of
        # the work. The neutral control bypasses these colors entirely.
        lip = u > (.86 - .075 * v * v + .016 * petal.bias * v)
        shade = (.70 + .24 * np.sin(u * pi / 2)) * (1 - .11 * v ** 2 + .075 * petal.bias * u)
        pigment = np.array((.57, .044, .12)) + lip[..., None] * (.105, .032, .034)
        patches.append(lamina.reshape(-1, 3))
        normals.append((normal / norm).reshape(-1, 3))
        colors.append((shade[..., None] * pigment).reshape(-1, 3))
        ids.append(lip.ravel().astype(np.int32))
        grids.append(grid)
    petal_count = len(patches)
    for grid, positions, normal in calyx(bloom):
        patches.append(positions)
        normals.append(normal)
        colors.append(np.broadcast_to((.054, .23, .085), positions.shape))
        ids.append(np.full(len(positions), 2, dtype=np.int32))
        grids.append(grid)
    return make_cloud(patches, normals, colors, ids, grids, petal_count)
