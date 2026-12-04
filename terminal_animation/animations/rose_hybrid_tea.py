"""Cached Hybrid Tea laminae and independent unfolding for the M8 bouquet."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..graphics3d.pointcloud import PointCloud
from .rose_geometry import LEAF, PETAL
from .rose_m8_petals import PETAL_LIP, _normal
from .rose_petal_surfaces import Layer, arrange_petals, calyx, petal_grid, smooth, surface


LAYERS = (
    Layer("guard", 5, 1.08, .47, .84, .12, .23),
    Layer("shoulder", 6, .87, .64, .75, .31, .18),
    Layer("shoulder", 6, .66, .82, .73, .40, .15),
    Layer("wrap", 5, .43, 1.03, .87, .60, .11),
    Layer("hood", 4, .24, 1.16, .82, .91, .09),
)
PETAL_SAMPLES = {"low": 2350, "medium": 3260, "high": 5796, "ultra": 10100}
POSE_COUNT = 17
BLOOM_DURATION = 3.12
PIGMENTS = {
    "velvet": ((.245, .017, .052), (.625, .120, .178)),
    "scarlet": ((.33, .021, .032), (.685, .139, .119)),
    "coral": ((.35, .051, .051), (.69, .268, .179)),
    "rose": ((.30, .036, .084), (.68, .192, .251)),
    "carmine": ((.29, .024, .068), (.64, .146, .197)),
}


@dataclass(frozen=True, slots=True)
class HybridTeaRig:
    cloud: PointCloud
    positions: np.ndarray
    normals: np.ndarray


def _petal_paint(petal, u, v, palette):
    root, crest = np.asarray(PIGMENTS[palette])
    inner = petal.layer.form in ("wrap", "hood")
    ridge = .85 - .067 * v ** 2 + .038 * petal.bias * v
    lip = (u > ridge) & (np.abs(v + .14 * petal.bias) < .87)
    fold = np.exp(-((u - (.63 + .07 * petal.bias + .10 * v)) / .15) ** 2)
    pigment = .16 + .64 * smooth((u - .15) / .72) + .17 * lip
    shade = (.90 + .09 * petal.bias) * (1 - (.28 if inner else .39) * fold - .17 * v * v)
    highlight = .055 * np.maximum(0, 1 - (1.27 * (v - petal.bias * .35)) ** 2) * lip
    color = (root + pigment[..., None] * (crest - root)) * shade[..., None]
    color += highlight[..., None] * (0, 1, .44)
    return color.reshape(-1, 3), np.where(lip, PETAL_LIP, PETAL).ravel()


@lru_cache(maxsize=20)
def hybrid_tea_rig(quality, palette, seed):
    petals = arrange_petals(LAYERS, seed)
    scale = PETAL_SAMPLES[quality] / sum(.44 + .56 * petal.layer.radius * petal.layer.span for petal in petals)
    progress = np.linspace(0., 1., POSE_COUNT)
    bloom = progress[:, None, None]
    positions, normals, colors, materials = [], [], [], []
    for petal in petals:
        u, v = petal_grid(petal, scale)
        lamina = surface(petal, u, v, bloom)
        along = surface(petal, u + .0004, v, bloom) - surface(petal, u - .0004, v, bloom)
        across = surface(petal, u, v + .0004, bloom) - surface(petal, u, v - .0004, bloom)
        positions.append(lamina.reshape(POSE_COUNT, -1, 3))
        normal = _normal(along.reshape(-1, 3), across.reshape(-1, 3))
        normals.append(normal.reshape(POSE_COUNT, -1, 3))
        color, ink = _petal_paint(petal, u, v, palette)
        colors.append(color)
        materials.append(ink)

    # Smaller botanical supports use the same staged calyx as the reference.
    supports = [list(calyx(p, blade_grid=(8, 4), base_grid=(8, 10))) for p in progress]
    for patch in zip(*supports):
        points = np.stack([entry[1] for entry in patch])
        positions.append(points)
        normals.append(np.stack([entry[2] for entry in patch]))
        colors.append(np.broadcast_to((.029, .27, .103), points.shape[1:]))
        materials.append(np.full(points.shape[1], LEAF, dtype=np.int32))

    points = np.ascontiguousarray(np.concatenate(positions, axis=1), dtype=np.float32)
    normals = np.ascontiguousarray(np.concatenate(normals, axis=1), dtype=np.float32)
    cloud = PointCloud(points[-1], normals[-1], np.concatenate(colors), np.concatenate(materials))
    points.setflags(write=False)
    normals.setflags(write=False)
    return HybridTeaRig(cloud, points, normals)


class HybridTeaWorkspace:
    """Interpolate neighboring poses with the same reusable arrays for every head."""

    def __init__(self, capacity):
        self.points = np.empty((capacity, 3), dtype=np.float32)
        self.normals = np.empty_like(self.points)

    def evaluate(self, rig, age, pose, target, region, eye):
        if age >= BLOOM_DURATION:
            target.evaluate(age, transform=pose, region=region)
        else:
            progress = max(0., age) * (POSE_COUNT - 1) / BLOOM_DURATION
            lower = min(POSE_COUNT - 2, int(progress))
            fraction = progress - lower
            count = len(rig.cloud.positions)
            points, normals = self.points[:count], self.normals[:count]
            for output, poses in ((points, rig.positions), (normals, rig.normals)):
                np.subtract(poses[lower + 1], poses[lower], out=output)
                output *= fraction
                output += poses[lower]
            np.matmul(points, pose.basis.T, out=target.positions[region])
            target.positions[region] += pose.offset
            np.matmul(normals, pose._inverse, out=target.normals[region])
            target.normals[region] /= np.linalg.norm(target.normals[region], axis=1, keepdims=True)

        # Thin petal blades receive light on both sides. Orient their normals as
        # in the isolated study, leaving the calyx and its outward normals alone.
        normals = target.normals[region]
        back = (np.einsum("ij,j->i", normals, eye - pose.offset) < 0) & (rig.cloud.material_ids != LEAF)
        normals[back] *= -1
