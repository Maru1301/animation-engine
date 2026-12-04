"""Vectorized authoring functions for sampled 3D geometry."""

from collections.abc import Callable
from math import isfinite, pi, tau
from operator import index

import numpy as np
from .pointcloud import PointCloud

Domain = tuple[float, float]
RGB = tuple[float, float, float]
_WHITE: RGB = (1.0, 1.0, 1.0)


def _domain(bounds: Domain) -> Domain:
    a, b = bounds
    if not isfinite(a) or not isfinite(b) or a >= b:
        raise ValueError("Parameter bounds must be finite and increasing")
    return a, b


def _axis(bounds: Domain, count: int, closed: bool):
    start, end = _domain(bounds)
    if index(count) < 2:
        raise ValueError("At least two samples are required along each parameter")
    return np.linspace(start, end, count, endpoint=not closed)


def _difference(function, t, bounds, periodic):
    start, end = bounds
    step = (end - start) * 1e-5
    if periodic:
        before = start + (t - start - step) % (end - start)
        after = start + (t - start + step) % (end - start)
    else:
        before = np.maximum(start, t - step)
        after = np.minimum(end, t + step)
    return np.asarray(function(after), dtype=np.float64) - np.asarray(function(before), dtype=np.float64)


def _cloud(positions, normals, color, material_id, *, attributes=None) -> PointCloud:
    return PointCloud(positions, normals, np.broadcast_to(color, positions.shape),
                      np.full(len(positions), material_id), attributes=attributes)


def sample_surface(
    position: Callable, u_range: Domain, v_range: Domain, samples: tuple[int, int], *,
    periodic: tuple[bool, bool] = (False, False), normal: Callable | None = None,
    color: RGB = _WHITE, material_id: int = 0,
) -> PointCloud:
    """Sample F(u,v). Callbacks receive ij-indexed grids and return (...,3).

    Normals default to dF/du cross dF/dv. Supply an analytic normal at a
    singularity such as a pole. Periodic axes exclude their closing endpoint.
    """
    u, v = np.meshgrid(_axis(u_range, samples[0], periodic[0]),
                       _axis(v_range, samples[1], periodic[1]), indexing="ij")
    shape = u.shape + (3,)
    positions = np.asarray(position(u, v), dtype=np.float64)
    if normal is None:
        du = _difference(lambda t: position(t, v), u, u_range, periodic[0])
        dv = _difference(lambda t: position(u, t), v, v_range, periodic[1])
        normals = np.cross(du, dv)
    else:
        normals = np.broadcast_to(normal(u, v), shape)
    if positions.shape != shape or normals.shape != shape:
        raise ValueError("Surface callbacks must return a vector for each sample")
    return _cloud(positions.reshape(-1, 3), normals.reshape(-1, 3), color, material_id)


def sample_curve(position: Callable, domain: Domain, samples: int, *, periodic: bool = False,
                 normal: Callable | None = None, color: RGB = _WHITE,
                 material_id: int = 0) -> PointCloud:
    """Sample a 3D curve, with unit world-space tangents for directional glyphs."""
    t = _axis(domain, samples, periodic)
    points = np.asarray(position(t), dtype=np.float64)
    forward = _difference(position, t, domain, periodic)
    if points.shape != (len(t), 3) or forward.shape != points.shape:
        raise ValueError("Curve callbacks must return a vector for each sample")
    lengths = np.linalg.norm(forward, axis=1)
    if np.any(lengths == 0):
        raise ValueError("Curve tangents must be nonzero")
    tangents = forward / lengths[:, None]
    if normal is None:
        ref = np.where((np.abs(tangents[:, 1]) > 0.92)[:, None], (1, 0, 0), (0, 1, 0))
        normals = ref - np.sum(ref * tangents, axis=1)[:, None] * tangents
    else:
        normals = np.broadcast_to(normal(t), points.shape)
    return _cloud(points, normals, color, material_id, attributes={"tangent": tangents})


def merge_point_clouds(*clouds: PointCloud) -> PointCloud:
    """Merge clouds in submission order using the same material table.

    Missing optional attributes have zero values. A shared attribute must
    have the same trailing shape in every cloud that defines it.
    """
    if not clouds:
        empty = np.empty((0, 3), dtype=np.float32)
        return PointCloud(empty, empty, empty, [])
    keys = dict.fromkeys(name for cloud in clouds for name in cloud.attributes)
    attributes = {}
    for name in keys:
        present = [cloud.attributes[name] for cloud in clouds if name in cloud.attributes]
        shape = present[0].shape[1:]
        if any(value.shape[1:] != shape for value in present):
            raise ValueError(f"Incompatible shapes for point attribute {name!r}")
        dtype = np.result_type(*(v.dtype for v in present))
        attributes[name] = np.concatenate([
            cloud.attributes[name] if name in cloud.attributes
            else np.zeros((len(cloud.positions), *shape), dtype=dtype) for cloud in clouds
        ])
    p, n, c, ids, reveal = (
        np.concatenate([getattr(cloud, attr) for cloud in clouds])
        for attr in ("positions", "normals", "colors", "material_ids", "reveal_times")
    )
    return PointCloud(p, n, c, ids, reveal_times=reveal, attributes=attributes)


def _positive(value, name):
    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")


def _with_poles_removed(cloud: PointCloud, angular_count: int, axis_count: int, *, base: bool):
    keep = np.ones((angular_count, axis_count), dtype=bool)
    keep[1:, -1] = False
    if base:
        keep[1:, 0] = False
    keep = keep.ravel()
    return PointCloud(cloud.positions[keep], cloud.normals[keep], cloud.colors[keep],
                      cloud.material_ids[keep])


def sphere(radius: float = 1.0, samples: tuple[int, int] = (64, 33), *,
           color: RGB = _WHITE, material_id: int = 0) -> PointCloud:
    """A Y-up sphere with one sample at each pole."""
    _positive(radius, "radius")

    def normal(u, v):
        ring = np.where(np.abs(v) == pi / 2, 0, np.cos(v))
        return np.stack((ring * np.cos(u), np.sin(v), ring * np.sin(u)), axis=-1)

    cloud = sample_surface(lambda u, v: radius * normal(u, v), (0, tau), (-pi / 2, pi / 2),
                           samples, periodic=(True, False), normal=normal, color=color, material_id=material_id)
    return _with_poles_removed(cloud, *samples, base=True)


def torus(major_radius: float = 1.5, minor_radius: float = 0.55,
          samples: tuple[int, int] = (128, 64), *, color: RGB = _WHITE, material_id: int = 0) -> PointCloud:
    """Sample a ring torus around the Y axis, with outward analytic normals."""
    _positive(minor_radius, "minor radius")
    if not isfinite(major_radius) or major_radius <= minor_radius:
        raise ValueError("The major radius must exceed the minor radius")

    def position(u, v):
        r = major_radius + minor_radius * np.cos(v)
        return np.stack((r * np.cos(u), minor_radius * np.sin(v), r * np.sin(u)), axis=-1)

    def normal(u, v):
        return np.stack((np.cos(v) * np.cos(u), np.sin(v), np.cos(v) * np.sin(u)), axis=-1)

    return sample_surface(position, (0, tau), (0, tau), samples, periodic=(True, True),
                          normal=normal, color=color, material_id=material_id)


def disk(radius: float = 1.0, samples: tuple[int, int] = (64, 24), *,
         y: float = 0, upward: bool = True, color: RGB = _WHITE, material_id: int = 0) -> PointCloud:
    """Sample an XZ disk with one center point and a signed Y normal."""
    _positive(radius, "radius")
    angle = _axis((0, tau), samples[0], True)
    r = _axis((0, radius), samples[1], False)[1:]
    u, rr = np.meshgrid(angle, r, indexing="ij")
    positions = np.column_stack((np.r_[0, (rr * np.cos(u)).ravel()],
                                 np.full(u.size + 1, y), np.r_[0, (rr * np.sin(u)).ravel()]))
    return _cloud(positions, np.broadcast_to((0, 1 if upward else -1, 0), positions.shape),
                  color, material_id)


def _revolved(radius, tip_radius, height, samples, capped, color, material_id):
    _positive(radius, "radius")
    _positive(height, "height")

    def position(u, y):
        r = radius + (tip_radius - radius) * (y / height + 0.5)
        return np.stack((r * np.cos(u), y, r * np.sin(u)), axis=-1)

    def normal(u, y):
        return np.stack((np.cos(u), np.full_like(y, (radius-tip_radius) / height), np.sin(u)), axis=-1)

    wall = sample_surface(position, (0, tau), (-height / 2, height / 2), samples,
                          periodic=(True, False), normal=normal, color=color, material_id=material_id)
    if tip_radius == 0:
        wall = _with_poles_removed(wall, *samples, base=False)
    if not capped:
        return wall
    cap_samples = samples[0], max(2, samples[1] // 2)
    bottom = disk(radius, cap_samples, y=-height/2, upward=False, color=color, material_id=material_id)
    if tip_radius == 0:
        return merge_point_clouds(wall, bottom)
    top = disk(tip_radius, cap_samples, y=height/2, color=color, material_id=material_id)
    return merge_point_clouds(wall, bottom, top)


def cylinder(radius: float = 1.0, height: float = 2.0, samples: tuple[int, int] = (64, 24), *,
             capped: bool = True, color: RGB = _WHITE, material_id: int = 0) -> PointCloud:
    """Sample a Y-up cylinder centered at the origin."""
    return _revolved(radius, radius, height, samples, capped, color, material_id)


def cone(radius: float = 1.0, height: float = 2.0, samples: tuple[int, int] = (64, 24), *,
         capped: bool = True, color: RGB = _WHITE, material_id: int = 0) -> PointCloud:
    """Sample a Y-up cone centered at the origin."""
    return _revolved(radius, 0, height, samples, capped, color, material_id)
