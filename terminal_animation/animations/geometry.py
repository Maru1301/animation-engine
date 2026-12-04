"""Projection and rasterization shared by the 3D animations."""

from collections.abc import Iterator
from typing import TypeAlias

Point3D: TypeAlias = tuple[float, float, float]
Point2D: TypeAlias = tuple[int, int]


def rotate(point: Point3D, sin_x: float, cos_x: float, sin_y: float, cos_y: float) -> Point3D:
    x, y, z = point
    y, z = y * cos_x - z * sin_x, y * sin_x + z * cos_x
    return x * cos_y + z * sin_y, y, -x * sin_y + z * cos_y


def project(point: Point3D, width: int, height: int, scale: float) -> Point2D:
    """Project a camera-space point with positive depth onto tall character cells."""
    x, y, depth = point
    return (
        round((width - 1) / 2 + 2 * scale * x / depth),
        round((height - 1) / 2 - scale * y / depth),
    )


def line(start: Point2D, end: Point2D) -> Iterator[Point2D]:
    """Walk a Bresenham line, including both endpoints."""
    x, y = start
    end_x, end_y = end
    dx, dy = abs(end_x - x), -abs(end_y - y)
    step_x = 1 if x < end_x else -1
    step_y = 1 if y < end_y else -1
    error = dx + dy
    while True:
        yield x, y
        if (x, y) == end:
            return
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x += step_x
        if doubled <= dx:
            error += dx
            y += step_y
