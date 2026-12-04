"""Affine poses and reusable buffers for timestamp-driven point geometry."""

from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .math3d import IDENTITY, Mat3
from .pointcloud import PointCloud

Warp = Callable[[NDArray[np.float32], float], tuple[ArrayLike, ArrayLike]]


@dataclass(frozen=True, slots=True, init=False, eq=False)
class Transform:
    """A world-space affine transform. In parent @ child, child applies first."""

    basis: NDArray[np.float64]
    offset: NDArray[np.float64]
    _inverse: NDArray[np.float64] = field(repr=False)

    def __init__(self, basis: ArrayLike, offset: ArrayLike) -> None:
        linear = np.array(basis, dtype=np.float64, copy=True)
        shift = np.array(offset, dtype=np.float64, copy=True)
        if (linear.shape != (3, 3) or shift.shape != (3,)
                or not np.isfinite(linear).all() or not np.isfinite(shift).all()):
            raise ValueError("A transform requires a finite 3x3 basis and XYZ offset")
        try:
            inverse = np.linalg.inv(linear)
        except np.linalg.LinAlgError as error:
            raise ValueError("Transform basis must be invertible") from error
        if not np.isfinite(inverse).all():
            raise ValueError("Transform inverse must be finite")
        for name, array in (("basis", linear), ("offset", shift), ("_inverse", inverse)):
            array.setflags(write=False)
            object.__setattr__(self, name, array)

    @classmethod
    def from_pose(cls, *, translation: ArrayLike = (0, 0, 0), rotation: Mat3 = IDENTITY,
                  scale: ArrayLike = 1, pivot: ArrayLike = (0, 0, 0)) -> "Transform":
        """Scale then rotate about a local pivot, then translate."""
        size = np.asarray(scale, dtype=np.float64)
        center = np.asarray(pivot, dtype=np.float64)
        shift = np.asarray(translation, dtype=np.float64)
        if size.shape not in ((), (3,)) or center.shape != (3,) or shift.shape != (3,):
            raise ValueError("Scale must be scalar or XYZ, and pivot and translation must be XYZ")
        basis = np.array([(v.x, v.y, v.z) for v in (rotation.x, rotation.y, rotation.z)]).T * size
        return cls(basis, shift + center - basis @ center)

    def __matmul__(self, child: "Transform") -> "Transform":
        return Transform(self.basis @ child.basis, self.basis @ child.offset + self.offset)


def orbit_y(angle: float, radius: float, *, center: ArrayLike = (0, 0, 0)) -> Transform:
    """Place a radial pose on a Y-axis orbit using Mat3's yaw convention."""
    rotation = Mat3.yaw_pitch(angle)
    origin = np.asarray(center, dtype=np.float64)
    if origin.shape != (3,):
        raise ValueError('Orbit center must be XYZ')
    radial = rotation.x
    return Transform.from_pose(rotation=rotation, translation=origin +
                               radius * np.array((radial.x, radial.y, radial.z)))


def _unit_into(destination, vectors):
    lengths = np.einsum('ij,ij->i', vectors, vectors)
    np.sqrt(lengths, out=lengths)
    if not np.isfinite(lengths).all() or np.any(lengths == 0):
        raise ValueError("Transformed normals must be finite and nonzero")
    np.divide(vectors, lengths[:, None], out=destination)


class PointWorkspace:
    """Evaluate from an immutable source into the same arrays every frame.

    A warp takes source positions and absolute seconds, and returns new positions
    and derivatives J[out_axis, in_axis]. A single 3x3 J can be broadcast over
    all points, or the callback can supply one per point. The pose applies last.
    """

    def __init__(self, source: PointCloud) -> None:
        self.source = source
        self.positions = source.positions.copy()
        self.normals = source.normals.copy()
        self.colors = source.colors
        self.material_ids = source.material_ids
        self.reveal_times = source.reveal_times
        tangent = source.attributes.get("tangent")
        self._tangent = None if tangent is None else tangent.copy()
        attributes = dict(source.attributes)
        if self._tangent is not None:
            attributes["tangent"] = self._tangent
        self.attributes = MappingProxyType(attributes)
        self._scratch = np.empty(source.positions.shape, dtype=np.float64)

    def evaluate(self, seconds: float, *, warp: Warp | None = None,
                 transform: Transform | None = None, region: slice = slice(None)) -> "PointWorkspace":
        """Update a slice from source geometry, leaving other point groups intact."""
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("Time must be finite and nonnegative")
        if not isinstance(region, slice):
            raise TypeError("A point workspace region must be a slice")
        source = self.source
        positions, normals = source.positions[region], source.normals[region]
        tangent = source.attributes.get("tangent")
        if tangent is not None:
            tangent = tangent[region]
        if warp is not None:
            shape = positions.shape
            positions, derivative = warp(positions, seconds)
            positions = np.asarray(positions, dtype=np.float32)
            derivative = np.asarray(derivative, dtype=np.float64)
            if (positions.shape != shape or not np.isfinite(positions).all()
                    or derivative.shape not in ((3, 3), (len(positions), 3, 3))
                    or not np.isfinite(derivative).all()):
                raise ValueError("Warp must return finite (N, 3) positions and (3, 3) or (N, 3, 3) derivatives")
            try:
                normals = np.linalg.solve(derivative.swapaxes(-1, -2), normals[..., None])[..., 0]
            except np.linalg.LinAlgError as error:
                raise ValueError("Warp derivatives must be invertible") from error
            if tangent is not None:
                tangent = np.einsum("...ij,...j->...i", derivative, tangent)
        return self._store(region, positions, normals, tangent, transform, bent=warp is not None)

    def evaluate_radial_bend(self, radial: float, vertical: float, bend: float, *,
                             transform: Transform | None = None, region: slice = slice(None)) -> "PointWorkspace":
        """Apply a radial bend using its closed-form normal and tangent transforms."""
        if not all(isfinite(value) for value in (radial, vertical, bend)) or radial == 0 or vertical == 0:
            raise ValueError("Radial bend requires finite values and nonzero scales")
        if not isinstance(region, slice):
            raise TypeError("A point workspace region must be a slice")
        source = self.source
        positions = source.positions[region]
        x, _, z = positions.T
        dx = 2 * bend * x
        dz = 2 * bend * z
        nx, ny, nz = source.normals[region].T
        ny = ny / vertical
        normals = np.stack(((nx - dx * ny) / radial, ny, (nz - dz * ny) / radial), axis=-1)
        tangent = source.attributes.get("tangent")
        if tangent is not None:
            tx, ty, tz = tangent[region].T
            tangent = np.stack((radial * tx, dx * tx + vertical * ty + dz * tz, radial * tz), axis=-1)
        moved = _radial_positions(positions, radial, vertical, bend)
        return self._store(region, moved, normals, tangent, transform, bent=True)

    def _store(self, region, positions, normals, tangent, transform, *, bent):
        output_positions, output_normals = self.positions[region], self.normals[region]
        scratch = self._scratch[region]
        output_tangent = None if tangent is None else self._tangent[region]
        if transform is None:
            np.copyto(output_positions, positions)
            if bent:
                _unit_into(output_normals, normals)
            else:
                np.copyto(output_normals, normals)
            if tangent is not None:
                np.copyto(output_tangent, tangent)
        else:
            np.matmul(positions, transform.basis.T, out=scratch)
            np.add(scratch, transform.offset, out=output_positions)
            np.matmul(normals, transform._inverse, out=scratch)
            _unit_into(output_normals, scratch)
            if tangent is not None:
                np.matmul(tangent, transform.basis.T, out=output_tangent)
        return self


def assemble_point_groups(groups):
    """Pack named point clouds into one workspace and return their regions."""
    from .geometry import merge_point_clouds

    regions = {}
    clouds = []
    cursor = 0
    for name, cloud in groups:
        if name in regions:
            raise ValueError(f"Duplicate point group {name!r}")
        end = cursor + len(cloud.positions)
        regions[name] = slice(cursor, end)
        clouds.append(cloud)
        cursor = end
    return PointWorkspace(merge_point_clouds(*clouds)), regions


def radial_bend(positions, radial: float, vertical: float, bend: float):
    """Scale about the Y axis and lift each point by its squared radius."""
    x, _, z = positions.T
    moved = _radial_positions(positions, radial, vertical, bend)
    jacobian = np.broadcast_to(np.diag([radial, vertical, radial]), (len(x), 3, 3)).copy()
    jacobian[:, 1, 0] = 2 * bend * x
    jacobian[:, 1, 2] = 2 * bend * z
    return moved, jacobian


def _radial_positions(positions, radial, vertical, bend):
    x, y, z = positions.T
    return np.stack((radial * x, vertical * y + bend * (x*x + z*z), radial * z), axis=-1)
