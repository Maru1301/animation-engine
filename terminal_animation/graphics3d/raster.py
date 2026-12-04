"""Depth-tested triangle rasterization, shaded spheres, and point samples."""

import math
from collections.abc import Callable
from dataclasses import dataclass

from ..colors import RGB
from .frame import ColorFramebuffer
from .lighting import LightingSystem, Material
from .math3d import Camera3D, IDENTITY, ORIGIN, Mat3, ScreenPoint, Vec3


@dataclass(frozen=True, slots=True)
class Face:
    indices: tuple[int, int, int, int]
    normal: Vec3


@dataclass(frozen=True, slots=True)
class Mesh:
    vertices: tuple[Vec3, ...]
    faces: tuple[Face, ...]


class MeshBuilder:
    def __init__(self) -> None:
        self.vertices: dict[Vec3, int] = {}
        self.faces: list[Face] = []

    def quad(self, a: Vec3, b: Vec3, c: Vec3, d: Vec3, normal: Vec3 | None = None) -> None:
        indices = tuple(self.vertices.setdefault(v, len(self.vertices)) for v in (a, b, c, d))
        n = normal if normal is not None else (b - a).cross(c - a).unit()
        self.faces.append(Face(indices, n))

    def build(self) -> Mesh:
        return Mesh(tuple(self.vertices), tuple(self.faces))


class SoftwareRenderer:
    def __init__(self, frame: ColorFramebuffer, camera: Camera3D) -> None:
        self.frame = frame
        self.camera = camera
        self.lighting = LightingSystem(camera.eye)

    def mesh(self, mesh: Mesh, material: Material, *, position: Vec3 = ORIGIN,
             rotation: Mat3 = IDENTITY, surface: int = 0,
             face_surface: Callable[[Vec3], int] | None = None) -> None:
        world = [rotation.apply(v) + position for v in mesh.vertices]
        projected = [self.camera.project(p) for p in world]
        eye = self.camera.eye
        normals: dict[Vec3, Vec3] = {}
        shades: dict[Vec3, int] = {}
        for face in mesh.faces:
            a, b, c, d = face.indices
            normal = normals.get(face.normal)
            if normal is None:
                normal = normals[face.normal] = rotation.apply(face.normal)
            p = world[a]
            if normal.x * (eye.x - p.x) + normal.y * (eye.y - p.y) + normal.z * (eye.z - p.z) <= 0:
                continue
            pa, pb, pc, pd = projected[a], projected[b], projected[c], projected[d]
            if pa is None or pb is None or pc is None or pd is None:
                continue
            color = shades.get(face.normal)
            if color is None:
                color = shades[face.normal] = self.lighting.shade(normal, p, material)
            tag = surface if face_surface is None else face_surface(face.normal)
            self.triangle(pa, pb, pc, color, tag)
            if d != c:
                self.triangle(pa, pc, pd, color, tag)

    def triangle(self, a: ScreenPoint, b: ScreenPoint, c: ScreenPoint,
                 color: int, surface: int = 0) -> None:
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c
        area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(area) < 1e-5:
            return
        frame = self.frame
        width = frame.width
        left = max(0, math.ceil(min(ax, bx, cx) - 0.5))
        right = min(width - 1, math.floor(max(ax, bx, cx) - 0.5))
        top = max(0, math.ceil(min(ay, by, cy) - 0.5))
        bottom = min(frame.height - 1, math.floor(max(ay, by, cy) - 0.5))
        au, av = (by - cy) / area, (cx - bx) / area
        bu, bv = (cy - ay) / area, (ax - cx) / area
        ai, bi, ci = 1 / az, 1 / bz, 1 / cz
        depth_values, pixels, surfaces = frame.depth.values, frame.pixels, frame.surfaces
        for y in range(top, bottom + 1):
            xa = au * (left + 0.5 - cx) + av * (y + 0.5 - cy)
            xb = bu * (left + 0.5 - cx) + bv * (y + 0.5 - cy)
            index = y * width + left
            for _ in range(left, right + 1):
                xc = 1 - xa - xb
                if xa >= -1e-6 and xb >= -1e-6 and xc >= -1e-6:
                    inverse_depth = xa * ai + xb * bi + xc * ci
                    if inverse_depth * depth_values[index] > 1:
                        depth_values[index] = 1 / inverse_depth
                        pixels[index] = color
                        surfaces[index] = surface
                xa += au
                xb += bu
                index += 1

    def splat(self, center: Vec3, radius: float, color: int, surface: int = 0) -> None:
        projected = self.camera.project(center)
        if projected is None:
            return
        sx, sy, depth = projected
        width, height = self.frame.width, self.frame.height
        screen_radius = max(0.59, self.camera.focal * radius / depth)
        inverse_radius_squared = 1 / screen_radius ** 2
        for y in range(max(0, math.floor(sy - screen_radius)), min(height, math.ceil(sy + screen_radius))):
            dy = (y + 0.5 - sy) ** 2
            for x in range(max(0, math.floor(sx - screen_radius)), min(width, math.ceil(sx + screen_radius))):
                radial = ((x + 0.5 - sx) ** 2 + dy) * inverse_radius_squared
                if radial < 1:
                    self.frame.opaque(y * width + x, depth - radius * math.sqrt(1 - radial), color, surface)

    def sphere(self, center: Vec3, radius: float, material: Material, *, surface: int = 0) -> None:
        projected = self.camera.project(center)
        if projected is None:
            return
        sx, sy, depth = projected
        screen_radius = max(0.68, self.camera.focal * radius / depth)
        width, height = self.frame.width, self.frame.height
        horizontal_radius = screen_radius * self.camera.pixel_aspect
        camera = self.camera
        for y in range(max(0, math.floor(sy - screen_radius)), min(height, math.ceil(sy + screen_radius))):
            v = (sy - y - 0.5) / screen_radius
            for x in range(max(0, math.floor(sx - horizontal_radius)), min(width, math.ceil(sx + horizontal_radius))):
                u = (x + 0.5 - sx) / horizontal_radius
                if u * u + v * v < 1:
                    w = math.sqrt(1 - u * u - v * v)
                    normal = camera.right * u + camera.up * v - camera.forward * w
                    color = self.lighting.shade(normal, center + normal * radius, material)
                    self.frame.opaque(y * width + x, depth - radius * w, color, surface)

    def particle(self, point: Vec3, color: RGB, opacity: float, *, additive: bool = True,
                 size: float = 0.7, bias: float = 0.0) -> ScreenPoint | None:
        projected = self.camera.project(point)
        if projected is None:
            return None
        x, y, depth = projected
        width, height = self.frame.width, self.frame.height
        radius = max(0.72, size)
        visible = False
        for py in range(max(0, math.floor(y - radius)), min(height, math.ceil(y + radius))):
            for px in range(max(0, math.floor(x - radius)), min(width, math.ceil(x + radius))):
                weight = max(0.0, 1 - math.hypot(px + 0.5 - x, py + 0.5 - y) / radius)
                index = py * width + px
                if weight > 0 and self.frame.depth.visible(index, depth, bias=bias):
                    self.frame.blend(index, color, opacity * min(1.0, weight * 1.7), additive=additive)
                    visible = True
        return projected if visible else None


class BloomProcessor:
    @staticmethod
    def glow(frame: ColorFramebuffer, source: ScreenPoint, color: RGB,
             radius: float, strength: float) -> None:
        x, y, _ = source
        for py in range(max(0, math.floor(y - radius)), min(frame.height, math.ceil(y + radius))):
            for px in range(max(0, math.floor(x - radius)), min(frame.width, math.ceil(x + radius))):
                falloff = 1 - math.hypot(px + 0.5 - x, py + 0.5 - y) / radius
                if falloff > 0:
                    frame.blend(py * frame.width + px, color, strength * falloff ** 2, additive=True)
