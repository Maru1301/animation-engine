"""Stable parametric petal surfaces and local unfolding for the M8 rose bouquet."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, tau

import numpy as np

from ..graphics3d.pointcloud import PointCloud
from .rose_geometry import PETAL

PETAL_LIP, LEAF_RIB, TYPE_SIDE = range(9, 12)
DENSITY = {"low": (12, 8), "medium": (16, 10), "high": (22, 14), "ultra": (30, 18)}
# From basal guard petals to the tight center.
LAYERS = ((6, .98, .47, .23, .00), (5, .76, .40, .36, .21),
          (4, .53, .31, .53, .43), (3, .33, .22, .68, .67))
PETAL_PALETTES = {
    "velvet": ((.17, .010, .035), (.76, .137, .236)),
    "scarlet": ((.27, .017, .020), (.91, .146, .107)),
    "carmine": ((.23, .014, .049), (.82, .128, .230)),
    "rose": ((.29, .036, .071), (.91, .251, .318)),
    "coral": ((.30, .036, .035), (.92, .295, .206)),
}


def _petal(u, v, angle, reach, width, height, wave, roll, opened):
    """Cupped lamina with a stronger reverse curl at the broad outer lip."""
    rim = u ** 7
    shoulder = np.sin(np.pi * .78 * u) ** .73
    sideways = width * v * (.10 + .90 * shoulder) * (1 + .14 * wave * u)
    sway = width * .28 * wave * u ** 2
    wrinkle = (sin(angle * 2.1) * v + .44 * np.cos(7.2 * v + angle)) * rim
    if opened:
        radius = .065 + reach * (.97 * u - roll * rim + .075 * v * v * u)
        y = height * u + .40 * reach * u * (1-u) + reach * (.28 * v*v*u - .23 * rim + .19 * (u**3 - u**9))
    else:
        radius = .040 + reach * (.37 * np.sin(2.42 * u) + .105 * u - .067 * rim)
        y = (.50 + .41 * reach) * u + reach * (.14 * v*v*u - .085 * rim)
        sideways *= .62
        sway *= .70
    radius += reach * .026 * wrinkle
    y += reach * (.052 * wrinkle + .075 * roll * np.sin(np.pi * u))
    radial, across = (cos(angle), 0, sin(angle)), (-sin(angle), 0, cos(angle))
    return (radius[..., None] * radial + (sideways + sway)[..., None] * across
            + y[..., None] * (0, 1, 0))


@dataclass(frozen=True, slots=True)
class RoseRig:
    cloud: PointCloud
    initial: np.ndarray
    delta: np.ndarray
    delay: np.ndarray
    duration: np.ndarray


def _normal(du, dv):
    normals = np.cross(dv, du)
    return normals / np.linalg.norm(normals, axis=1, keepdims=True)


@lru_cache(maxsize=32)
def rose_rig(quality, palette, seed):
    rng = np.random.default_rng(seed)
    u_count, v_count = DENSITY[quality]
    u, v = np.meshgrid(np.linspace(.018, .994, u_count), np.linspace(-1, 1, v_count),
                       indexing="ij")
    shape = u.size
    u, v = u.ravel(), v.ravel()
    # A recessed edge row gives the lip a thin shaded cross-section without
    # doubling the entire surface.
    edge = np.arange(shape - v_count, shape)
    u, v = np.r_[u, u[edge]], np.r_[v, v[edge]]
    back = np.arange(len(u)) >= shape
    dark, light = map(np.asarray, PETAL_PALETTES[palette])
    closed, opened, hues, materials, delays, durations = [], [], [], [], [], []
    for layer, (count, reach, width, height, onset) in enumerate(LAYERS):
        phase = rng.uniform(0, tau)
        for i in range(count):
            angle = phase + i * tau / count + rng.uniform(-.17, .17)
            center = layer == len(LAYERS) - 1
            params = (angle, reach * rng.uniform(.87, 1.12) * (.83 if center else 1),
                      width * rng.uniform(.84, 1.08) * (1.16 if center else 1),
                      height * rng.uniform(.90, 1.15) * ((.83 + .10 * i) if center else 1),
                      rng.uniform(-.95, .95), rng.uniform(.070, .159) + .027 * (3-layer))
            for is_open, packet in ((False, closed), (True, opened)):
                def surface(along, lateral):
                    return _petal(along, lateral, *params, is_open)
                positions = surface(u, v)
                du = (surface(u + .001, v) - surface(u - .001, v)) / .002
                dv = (surface(u, v + .001) - surface(u, v - .001)) / .002
                positions[back, 1] -= .026
                packet.append(np.stack((positions, du, dv), axis=1))
            crest = .94 - .055 * v * v + .018 * np.sin(4 * v + angle)
            lip = .58 * np.exp(-((u - crest) / .093) ** 2)
            fold = np.exp(-((u - (.67 + .09 * v)) / .164) ** 2)
            wash = (.13 + .43 * u + lip) * (1 - .046 * layer)
            shade = (1 - .39 * fold) * (1 - .18 * v * v) * (.88 + .10 * cos(angle + .8 * layer))
            color = (dark + (light - dark) * np.minimum(wash, 1)[:, None]) * shade[:, None]
            color[back] *= .40
            hues.append(color)
            # Only the outside fragments of some lips use the smaller authored palette.
            materials.append(np.where((u > .87) & ~back, PETAL_LIP, PETAL))
            delays.append(np.full(len(u), onset + rng.uniform(.02, .24)))
            durations.append(np.full(len(u), rng.uniform(2.03, 2.65)))
    start = np.ascontiguousarray(np.concatenate(closed), dtype=np.float32)
    end = np.ascontiguousarray(np.concatenate(opened), dtype=np.float32)
    delta = end - start
    delay = np.concatenate(delays).astype(np.float32)
    duration = np.concatenate(durations).astype(np.float32)
    piece = PointCloud(end[:, 0], _normal(end[:, 1], end[:, 2]), np.concatenate(hues),
                       np.concatenate(materials))
    for frozen in (start, delta, delay, duration):
        frozen.setflags(write=False)
    return RoseRig(piece, start, delta, delay, duration)


class PetalWorkspace:
    """Reuse derivative and transform arrays while evaluating individual petals."""

    def __init__(self, capacity):
        self.patch = np.empty((capacity, 3, 3), dtype=np.float32)
        self.progress = np.empty(capacity, dtype=np.float32)
        self.ease = np.empty(capacity, dtype=np.float32)

    def evaluate(self, rig, age, pose, target, region):
        if age >= 4.0:
            target.evaluate(age, transform=pose, region=region)
            return
        patch = self.patch[:len(rig.delay)]
        progress = self.progress[:len(rig.delay)]
        blend = self.ease[:len(rig.delay)]
        np.subtract(age, rig.delay, out=progress)
        np.divide(progress, rig.duration, out=progress)
        np.clip(progress, 0, 1, out=progress)
        np.multiply(progress, -2, out=blend)
        blend += 3
        blend *= progress
        blend *= progress
        np.multiply(rig.delta, blend[:, None, None], out=patch)
        patch += rig.initial
        np.matmul(patch[:, 0], pose.basis.T, out=target.positions[region])
        target.positions[region] += pose.offset
        # The derivatives are interpolated before taking their cross product.
        # A folded lip can turn without linearly blending incompatible normals.
        normals = _normal(patch[:, 1], patch[:, 2])
        np.matmul(normals, pose._inverse, out=target.normals[region])
        target.normals[region] /= np.linalg.norm(target.normals[region], axis=1, keepdims=True)
