"""Exact spatial operations extracted from the credited @dwcminh.ascii artworks."""

import numpy as np


def camera_basis(eye, target, up, epsilon: float) -> np.ndarray:
    """Build the original row basis from finite, nondegenerate input vectors."""
    def unit(vector):
        vector = np.asarray(vector, float)
        return vector / np.maximum(np.linalg.norm(vector, axis=-1, keepdims=True), epsilon)

    forward = unit(target - eye)
    right = unit(np.cross(forward, up))
    return np.stack([right, np.cross(right, forward), forward])


def transform_with_eye_offset(points: np.ndarray, basis: np.ndarray, eye_camera: np.ndarray) -> np.ndarray:
    """Rotate row points first, then subtract a precomputed camera-space eye."""
    return points @ basis.T - eye_camera


def transform_relative_to_eye(points: np.ndarray, eye: np.ndarray, basis: np.ndarray) -> np.ndarray:
    """Subtract the world-space eye before rotating row points."""
    return (points - eye) @ basis.T


def project_grid(cam: np.ndarray, cols: int, rows: int, aspect: float, zoom: float, *,
                 vertical_center: float, depth_floor: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Project continuous cells using a floored divisor and return original depth."""
    z = cam[..., 2]
    zz = np.maximum(z, depth_floor)
    return ((0.5 + cam[..., 0] / zz * zoom * 0.5) * cols,
            (vertical_center - cam[..., 1] / zz * zoom * 0.5 * aspect) * rows, z)
