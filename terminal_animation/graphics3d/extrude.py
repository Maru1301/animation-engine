"""Extrude round-ended 2D glyph strokes into a reusable point cloud."""

from collections.abc import Iterable
from math import ceil, isfinite, pi, tau

import numpy as np
from numpy.typing import ArrayLike

from .geometry import RGB, merge_point_clouds
from .pointcloud import PointCloud


def _distance_squared(points, starts, vectors, lengths):
    distance = np.full(len(points), np.inf)
    for a, d, length in zip(starts, vectors, lengths):
        delta = points - a
        along = np.clip(delta @ d / (length * length), 0.0, 1.0)
        offset = delta - along[:, None] * d
        distance = np.minimum(distance, np.sum(offset * offset, axis=1))
    return distance


def extrude_strokes(strokes: Iterable[ArrayLike], *, width: float, depth: float,
                    spacing: float = 0.05, color: RGB = (1, 1, 1), material_id: int = 0,
                    side_material_id: int | None = None) -> PointCloud:
    """Sample front, back and edge surfaces of the union of 2D stroke capsules.

    Each stroke is a polyline with shape (N, 2). The front is at +depth/2.
    Caps and side walls carry outward normals and may use a separate material.
    """
    if not all(isfinite(x) and x > 0 for x in (width, depth, spacing)):
        raise ValueError("Stroke width, depth and spacing must be finite and positive")
    starts, vectors = [], []
    for stroke in strokes:
        points = np.asarray(stroke, dtype=np.float64)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2 or not np.isfinite(points).all():
            raise ValueError("Each stroke must have at least two finite XY points")
        delta = np.diff(points, axis=0)
        keep = np.any(delta != 0, axis=1)
        starts.extend(points[:-1][keep])
        vectors.extend(delta[keep])
    if not vectors:
        raise ValueError("At least one nonzero stroke segment is required")

    starts, vectors = np.asarray(starts), np.asarray(vectors)
    lengths = np.linalg.norm(vectors, axis=1)
    ends = starts + vectors
    vertices = np.concatenate((starts, ends))
    radius = width / 2
    lo, hi = vertices.min(axis=0) - radius, vertices.max(axis=0) + radius
    x, y = np.meshgrid(*(np.linspace(a, b, ceil((b-a) / spacing) + 1)
                         for a, b in zip(lo, hi)), indexing="xy")
    candidates = np.column_stack((x.ravel(), y.ravel()))
    inside = candidates[_distance_squared(candidates, starts, vectors, lengths) <= radius ** 2]

    face_positions = np.column_stack((np.tile(inside, (2, 1)),
                                      np.repeat((depth/2, -depth/2), len(inside))))
    face_normals = np.column_stack((np.zeros((len(face_positions), 2)),
                                    np.repeat((1, -1), len(inside))))
    faces = PointCloud(face_positions, face_normals, np.broadcast_to(color, face_positions.shape),
                       np.full(len(face_positions), material_id))

    side_xy, side_n = [], []
    for a, d, length in zip(starts, vectors, lengths):
        perpendicular = np.array((-d[1], d[0])) / length
        base = a + np.linspace(0, 1, ceil(length/spacing) + 1)[:, None] * d
        for n in (perpendicular, -perpendicular):
            side_xy.append(base + n * radius)
            side_n.append(np.broadcast_to(n, base.shape))

    count = max(8, ceil(pi * width / spacing))
    angle = np.linspace(0, tau, count, endpoint=False)
    ring = np.column_stack((np.cos(angle), np.sin(angle)))
    for point in np.unique(vertices, axis=0):
        side_xy.append(point + ring * radius)
        side_n.append(ring)

    border = np.concatenate(side_xy)
    exposed = _distance_squared(border, starts, vectors, lengths) >= (radius * (1-1e-8)) ** 2
    border, normals = border[exposed], np.concatenate(side_n)[exposed]
    # Identical probes can occur where a straight edge meets an arc.
    _, keep = np.unique(np.round(border, 10), axis=0, return_index=True)
    border, normals = border[keep], normals[keep]
    zs = np.linspace(-depth/2, depth/2, ceil(depth/spacing) + 1)
    side_positions = np.column_stack((np.tile(border, (len(zs), 1)), np.repeat(zs, len(border))))
    side_normals = np.column_stack((np.tile(normals, (len(zs), 1)), np.zeros(len(side_positions))))
    side_id = material_id if side_material_id is None else side_material_id
    sides = PointCloud(side_positions, side_normals, np.broadcast_to(color, side_positions.shape),
                       np.full(len(side_positions), side_id))
    return merge_point_clouds(faces, sides)
