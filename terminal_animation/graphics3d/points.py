"""Vectorized point visibility, lighting and material-driven ASCII output."""

from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING, Sequence

import numpy as np

from ..colors import RGB
from ..framebuffer import Framebuffer
from .math3d import IDENTITY, Camera3D, Mat3
from .pointcloud import PointCloud

if TYPE_CHECKING:
    from .deform import PointWorkspace

LinearRGB = tuple[float, float, float]


def _triplet(value: LinearRGB, label: str) -> LinearRGB:
    result = tuple(float(channel) for channel in value)
    if len(result) != 3 or any(not isfinite(channel) or not 0 <= channel <= 1 for channel in result):
        raise ValueError(f"{label} must contain three finite values in [0, 1]")
    return result[0], result[1], result[2]


def _unit(v):
    length = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(length > 0, length, 1)


@dataclass(frozen=True, slots=True)
class PointMaterial:
    """A linear tint, lighting response, and printable ASCII palettes.

    Directional glyphs are ordered horizontal, down-right, vertical, up-right.
    M1 supports opaque and fully invisible materials.
    """

    glyphs: str = " .:-=+*#%@"
    directions: str | None = None
    tint: LinearRGB = (1.0, 1.0, 1.0)
    ambient: float = 1.0
    diffuse: float = 1.0
    specular: float = 0.15
    shininess: float = 20.0
    emission: LinearRGB = (0.0, 0.0, 0.0)
    opacity: float = 1.0

    def __post_init__(self) -> None:
        if not self.glyphs.strip() or any(not " " <= glyph <= "~" for glyph in self.glyphs):
            raise ValueError("glyphs must be a nonblank printable ASCII ramp")
        if self.directions is not None and (
            len(self.directions) != 4 or any(not "!" <= glyph <= "~" for glyph in self.directions)
        ):
            raise ValueError("directions must contain four visible ASCII glyphs")
        if any(not isfinite(x) or x < 0 for x in (self.ambient, self.diffuse, self.specular)):
            raise ValueError("Lighting responses must be finite and nonnegative")
        if not isfinite(self.shininess) or self.shininess <= 0:
            raise ValueError("shininess must be finite and positive")
        if self.opacity not in (0, 1):
            raise ValueError("Point opacity must be 0 or 1")
        object.__setattr__(self, "tint", _triplet(self.tint, "tint"))
        object.__setattr__(self, "emission", _triplet(self.emission, "emission"))


@dataclass(frozen=True, slots=True)
class PointLighting:
    ambient: LinearRGB = (0.30, 0.30, 0.30)
    directional: LinearRGB = (0.78, 0.78, 0.78)
    to_light: tuple[float, float, float] = (-0.45, 0.65, 0.72)

    def __post_init__(self) -> None:
        object.__setattr__(self, "ambient", _triplet(self.ambient, "ambient light"))
        object.__setattr__(self, "directional", _triplet(self.directional, "directional light"))
        direction = tuple(float(v) for v in self.to_light)
        if len(direction) != 3 or not all(isfinite(v) for v in direction) or not any(direction):
            raise ValueError("to_light must be a finite, nonzero world-space vector")
        object.__setattr__(self, "to_light", direction)


class PointRenderer:
    """Render one assembled point cloud into a reusable character framebuffer."""

    def __init__(self, materials: Sequence[PointMaterial], *, lighting: PointLighting = PointLighting(),
                 background: RGB = (3, 5, 8)) -> None:
        self.materials = tuple(materials)
        if not self.materials:
            raise ValueError("At least one material is required")
        if len(background) != 3 or any(not isinstance(v, int) or not 0 <= v <= 255 for v in background):
            raise ValueError("background must be an RGB tuple with byte channels")
        self.background = tuple(background)
        self._tint = np.asarray([m.tint for m in self.materials], dtype=np.float32)
        self._emission = np.asarray([m.emission for m in self.materials], dtype=np.float32)
        self._response = np.asarray(
            [(m.ambient, m.diffuse, m.specular, m.shininess) for m in self.materials], dtype=np.float64,
        )
        self._opaque = np.asarray([m.opacity > 0 for m in self.materials])
        self._directional_material = np.asarray([m.directions is not None for m in self.materials])
        self._has_directions = self._directional_material.any()
        self._ramp_lengths = np.array([len(m.glyphs) for m in self.materials], dtype=np.intp)
        longest = int(self._ramp_lengths.max())
        ramps = b"".join(m.glyphs.encode("ascii").ljust(longest) for m in self.materials)
        self._ramps = np.frombuffer(ramps, dtype=np.uint8).reshape(-1, longest)
        slopes = b"".join((m.directions or "    ").encode("ascii") for m in self.materials)
        self._slopes = np.frombuffer(slopes, dtype=np.uint8).reshape(-1, 4)
        self._ambient = np.asarray(lighting.ambient, dtype=np.float32)
        self._directional = np.asarray(lighting.directional, dtype=np.float32)
        direction = np.asarray(lighting.to_light, dtype=np.float64)
        self._to_light = _unit(direction / np.max(np.abs(direction))).astype(np.float32)
        self._depth = np.empty(0, dtype=np.float32)
        self._owners = np.empty(0, dtype=np.intp)

    def render(self, cloud: "PointCloud | PointWorkspace", camera: Camera3D, target: Framebuffer, *,
               seconds: float = 0, rotation: Mat3 = IDENTITY) -> None:
        if (target.width, target.height) != (camera.width, camera.height):
            raise ValueError("Point camera dimensions must match the character framebuffer")
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("seconds must be finite and nonnegative")
        if np.any(cloud.material_ids >= len(self.materials)):
            raise ValueError("Point material ID is outside the material table")

        target.clear(background=self.background)
        accepted = np.flatnonzero((cloud.reveal_times <= seconds) & self._opaque[cloud.material_ids])
        basis = None
        positions = cloud.positions
        if rotation != IDENTITY:
            basis = np.asarray([(v.x, v.y, v.z) for v in (rotation.x, rotation.y, rotation.z)],
                               dtype=np.float32)
            positions = positions @ basis
        projected = camera.project_points(positions if len(accepted) == len(positions) else positions[accepted])
        x, y, z = projected.T
        valid = np.isfinite(x) & np.isfinite(y) & (x >= 0) & (x < camera.width) & (y >= 0) & (y < camera.height)
        cells = y[valid].astype(np.intp) * camera.width + x[valid].astype(np.intp)
        depths = z[valid]
        indices = accepted[valid]
        size = camera.width * camera.height
        if self._depth.size != size:
            self._depth = np.empty(size, dtype=np.float32)
            self._owners = np.empty(size, dtype=np.intp)
        self._depth.fill(np.inf)
        self._owners.fill(len(cloud.positions))
        if not len(indices):
            return
        np.minimum.at(self._depth, cells, depths)
        nearest = depths == self._depth[cells]
        # At equal depth, keep the first submitted point deterministically.
        np.minimum.at(self._owners, cells[nearest], indices[nearest])
        touched = np.flatnonzero(self._owners < len(cloud.positions))
        chosen = self._owners[touched]
        materials = cloud.material_ids[chosen]
        linear = self._shade(cloud, chosen, materials, camera, positions, basis)
        luminance = np.sqrt(linear @ np.array((0.2126, 0.7152, 0.0722), dtype=np.float32))
        colors = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
        quantized = np.rint(colors * 255).astype(np.uint8)
        directions = self._directions(cloud, chosen, camera, positions, basis)

        lengths = self._ramp_lengths[materials]
        density = np.minimum(lengths - 1, (luminance * lengths).astype(np.intp))
        glyphs = self._ramps[materials, density]
        visible = glyphs != ord(" ")
        directional = visible & (directions >= 0)
        glyphs[directional] = self._slopes[materials[directional], directions[directional]]

        ink = glyphs[visible].tobytes().decode("ascii")
        rows, columns = np.divmod(touched[visible], target.width)
        target._write_visible(rows.tolist(), columns.tolist(), ink, quantized[visible].tolist(), self.background)

    def _shade(self, cloud, chosen, materials, camera, positions, basis):
        normal = cloud.normals[chosen]
        if basis is not None:
            normal = normal @ basis
        ambient, diffuse, specular, shininess = self._response[materials].T
        lambert = np.maximum(0, normal @ self._to_light)
        eye = np.asarray((camera.eye.x, camera.eye.y, camera.eye.z), dtype=np.float32)
        view = _unit(eye - positions[chosen])
        half = _unit(self._to_light + view)
        highlight = np.maximum(0, np.sum(half * normal, axis=1)) ** shininess
        base = cloud.colors[chosen] * self._tint[materials]
        linear = ambient[:, None] * (base * self._ambient)
        linear += diffuse[:, None] * (lambert[:, None] * base * self._directional)
        linear += specular[:, None] * ((highlight * (lambert > 0))[:, None] * self._directional)
        linear += self._emission[materials]
        return np.clip(linear, 0, 1)

    def _directions(self, cloud, chosen, camera, positions, basis):
        result = np.full(len(chosen), -1, dtype=np.int8)
        if not self._has_directions or "tangent" not in cloud.attributes:
            return result
        locations = np.flatnonzero(self._directional_material[cloud.material_ids[chosen]])
        owners = chosen[locations]
        origin = positions[owners]
        tangent = cloud.attributes["tangent"][owners]
        if basis is not None:
            tangent = tangent @ basis
        screen = camera.project_points(origin)
        endpoint = camera.project_points(origin + tangent)
        delta = endpoint[:, :2] - screen[:, :2]
        valid = np.isfinite(delta).all(axis=1) & (np.linalg.norm(delta, axis=1) > 1e-3)
        # Undo cell stretch before binning the projected angle.
        angle = np.arctan2(delta[valid, 1], delta[valid, 0] / camera.pixel_aspect)
        result[locations[valid]] = np.rint(angle * (4 / np.pi)).astype(np.int8) % 4
        return result
