"""World-space vectors, rotation matrices and a perspective camera."""

from dataclasses import dataclass, field
from math import cos, radians, sin, sqrt, tan
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import ArrayLike


@dataclass(frozen=True, slots=True)
class Vec3:
    x: float
    y: float
    z: float

    def __add__(self, other: "Vec3") -> "Vec3":
        return Vec3(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other: "Vec3") -> "Vec3":
        return Vec3(self.x - other.x, self.y - other.y, self.z - other.z)

    def __mul__(self, scalar: float) -> "Vec3":
        return Vec3(self.x * scalar, self.y * scalar, self.z * scalar)

    def dot(self, other: "Vec3") -> float:
        return self.x * other.x + self.y * other.y + self.z * other.z

    def cross(self, other: "Vec3") -> "Vec3":
        return Vec3(self.y * other.z - self.z * other.y,
                    self.z * other.x - self.x * other.z,
                    self.x * other.y - self.y * other.x)

    def unit(self) -> "Vec3":
        length = sqrt(self.dot(self))
        return self * (1 / length) if length else self


UP = Vec3(0, 1, 0)


@dataclass(frozen=True, slots=True)
class Mat3:
    x: Vec3
    y: Vec3
    z: Vec3

    @classmethod
    def yaw_pitch(cls, yaw: float = 0, pitch: float = 0) -> "Mat3":
        c, s, cp, sp = cos(yaw), sin(yaw), cos(pitch), sin(pitch)
        return cls(Vec3(c, 0, -s), Vec3(s * sp, cp, c * sp), Vec3(s * cp, -sp, c * cp))

    def apply(self, v: Vec3) -> Vec3:
        a, b, c = self.x, self.y, self.z
        return Vec3(a.x * v.x + b.x * v.y + c.x * v.z,
                    a.y * v.x + b.y * v.y + c.y * v.z,
                    a.z * v.x + b.z * v.y + c.z * v.z)


IDENTITY = Mat3.yaw_pitch()
ORIGIN = Vec3(0, 0, 0)
ScreenPoint = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Camera3D:
    eye: Vec3
    target: Vec3
    width: int
    height: int
    fov: float = 34
    pixel_aspect: float = 1.0
    forward: Vec3 = field(init=False)
    right: Vec3 = field(init=False)
    up: Vec3 = field(init=False)
    focal: float = field(init=False)

    def __post_init__(self) -> None:
        forward = (self.target - self.eye).unit()
        right = forward.cross(UP).unit()
        object.__setattr__(self, "forward", forward)
        object.__setattr__(self, "right", right)
        object.__setattr__(self, "up", right.cross(forward))
        # The software framebuffer samples twice per cell vertically. Halves
        # are approximately square in a terminal with a 2:1 cell aspect ratio.
        focal = min(self.height, self.width / (1.38 * self.pixel_aspect)) * 0.5 / tan(radians(self.fov / 2))
        object.__setattr__(self, "focal", focal)

    def project(self, point: Vec3) -> ScreenPoint | None:
        delta = point - self.eye
        depth = delta.dot(self.forward)
        if depth <= 0.05:
            return None
        scale = self.focal / depth
        return (
            self.width / 2 + delta.dot(self.right) * scale * self.pixel_aspect,
            self.height / 2 - delta.dot(self.up) * scale,
            depth,
        )

    def project_points(self, positions: "ArrayLike") -> "np.ndarray":
        """Project an (N, 3) array. Near-clipped rows have NaN screen coordinates."""
        import numpy as np

        points = np.asarray(positions, dtype=np.float32)
        if points.ndim != 2 or points.shape[1] != 3:
            raise ValueError("positions must have shape (N, 3)")
        axes = (self.right, self.up, self.forward)
        basis = np.asarray([(v.x, v.y, v.z) for v in axes], dtype=np.float32)
        eye = np.asarray((self.eye.x, self.eye.y, self.eye.z), dtype=np.float32)
        projected = (points - eye) @ basis.T
        x, y, depth = projected.T
        scale = np.full_like(depth, np.nan)
        np.divide(self.focal, depth, out=scale, where=depth > 0.05)
        x *= scale
        x *= self.pixel_aspect
        x += self.width / 2
        y *= scale
        np.subtract(self.height / 2, y, out=y)
        return projected

    def ray(self, x: float, y: float) -> Vec3:
        """Direction with unit forward component, so t is camera-space depth."""
        return (self.forward + self.right * ((x - self.width / 2) / (self.focal * self.pixel_aspect))
                + self.up * ((self.height / 2 - y) / self.focal))
