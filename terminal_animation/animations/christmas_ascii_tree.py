"""Rotate and light the cached V2 pine geometry for ASCII sample rendering."""

from math import cos, sin

from ..graphics3d.ascii import BAUBLE, GARLAND, GIFT, PINE_FLAT, PINE_TIP, STAR, np
from ..graphics3d.frame import rgb
from ..graphics3d.math3d import Mat3, Vec3
from ..graphics3d.raster import Mesh, SoftwareRenderer
from .christmas_tree import GIFTS, GOLD, STAR_POSITION, ProceduralTreeGenerator, _BARK


class AsciiTree:
    def __init__(self, tree: ProceduralTreeGenerator) -> None:
        self.tree = tree
        self.trunk = Mesh(tree.wood.vertices[:18], tree.wood.faces[:9])
        self.points = [(s.position, s.normal, s.direction, s.radius, s.material.color, s.exposure)
                       for s in tree.sprigs]
        self.points.extend((p, Vec3(p.x, 0.55, p.z).unit(), Vec3(-p.z, 0.07, p.x).unit(),
                            radius, GOLD.color, 1.45) for p, radius in tree.garland)
        self.pine_count = len(tree.sprigs)
        if np is not None:
            self.coords = np.array(
                [(p.x, p.y, p.z, n.x, n.y, n.z, d.x, d.y, d.z, radius, *color, exposure)
                 for p, n, d, radius, color, exposure in self.points], dtype=np.float32,
            ).T
            self._samples = {}
            for density, stride in ((1,4),(2,3),(3,2),(4,1)):
                pine = np.arange(0, self.pine_count, stride)
                tinsel = np.arange(self.pine_count, len(self.points))
                self._samples[density] = self.coords[:, np.r_[pine, tinsel]], len(pine)

    def draw(self, renderer: SoftwareRenderer, yaw: float, density: int, *,
             garland_gain: float = 1.0) -> None:
        rotation = Mat3.yaw_pitch(yaw)
        renderer.mesh(self.trunk, _BARK, rotation=rotation, surface=GIFT)
        if np is not None:
            self._batch(renderer, yaw, density, garland_gain)
        else:
            self._scalar(renderer, yaw, density, garland_gain)
        for position, radius, material in self.tree.ornaments:
            renderer.sphere(rotation.apply(position), radius, material, surface=BAUBLE)
        renderer.mesh(self.tree.star, GOLD, position=STAR_POSITION,
                      rotation=Mat3.yaw_pitch(0.19 * sin(yaw)), surface=STAR)

    @staticmethod
    def gifts(renderer: SoftwareRenderer) -> None:
        for gift in GIFTS:
            ProceduralTreeGenerator._draw_gift(renderer, gift, surface=GIFT)

    def _batch(self, renderer: SoftwareRenderer, yaw: float, density: int, garland_gain: float) -> None:
        frame, camera = renderer.frame, renderer.camera
        samples, pine_count = self._samples[density]
        x, y, z, nx, ny, nz, dx, dy, dz, radius, rr, gg, bb, exposure = samples
        c, s = cos(yaw), sin(yaw)
        world_x = x * c + z * s
        world_z = z * c - x * s
        px, py, pz = world_x - camera.eye.x, y - camera.eye.y, world_z - camera.eye.z
        forward, up = camera.forward, camera.up
        depth = py * forward.y + pz * forward.z
        fx, fy = camera.focal * camera.pixel_aspect, camera.focal
        screen_x = frame.width / 2 + px * fx / depth
        screen_y = frame.height / 2 - (py * up.y + pz * up.z) * fy / depth
        wx = nx * c + nz * s
        wz = nz * c - nx * s
        key = np.maximum(0, -0.52 * wx + 0.72 * ny + 0.47 * wz)
        rim = np.maximum(0, 0.66 * wx + 0.25 * ny - 0.63 * wz)
        tiers = 0.76 + 0.24 * (0.5 + 0.5 * np.cos(21.5 * y + 1.55 * z + 0.52 * x))
        shade = (0.23 + 0.93 * key + 0.33 * rim) * exposure * tiers
        shade[pine_count:] *= garland_gain
        warm = 5 * np.maximum(0, wz) * np.maximum(0, 1 - y * 0.22)
        red = np.minimum(255, rr * shade + warm).astype(np.int32)
        green = np.minimum(255, gg * shade + 2 * warm).astype(np.int32)
        blue = np.minimum(255, bb * (shade + 0.12 * rim)).astype(np.int32)
        color = (red << 16) | (green << 8) | blue

        tangent_x = (dx * c + dz * s) * camera.pixel_aspect
        tangent_y = -(dy * up.y + (dz * c - dx * s) * up.z)
        ax, ay = np.abs(tangent_x), np.abs(tangent_y)
        slopes = np.where(ax < 0.40 * ay, 10,
                          np.where(ay < 0.27 * ax, 12, np.where(tangent_x * tangent_y < 0, 11, 13)))
        slopes = np.where((y > 4.6) & (ay > ax * 0.35), PINE_TIP, slopes).astype(np.uint8)
        slopes[pine_count:] = GARLAND

        # A small oriented point footprint reuses the same depth buffer as
        # meshes. Each offset is tested against snow, gifts and other needles.
        radius_x = np.maximum(0.63, radius * fx / depth)
        radius_y = np.maximum(0.59, radius * fy / depth)
        footprint = ((0, 0), (-0.63, -0.42), (0.63, 0.42), (-0.42, 0.63), (0.42, -0.63))
        if density <= 2:
            footprint = footprint[:3]
        zbuffer = frame.depth.values
        for dx, dy in footprint:
            xx = np.floor(screen_x + radius_x * dx).astype(np.int32)
            yy = np.floor(screen_y + radius_y * dy).astype(np.int32)
            indices = np.flatnonzero((xx >= 0) & (xx < frame.width) &
                                     (yy >= 0) & (yy < frame.height))
            i = yy[indices] * frame.width + xx[indices]
            dep = (depth - radius * (0.92 - 0.31 * (abs(dx) + abs(dy))))[indices]
            visible = dep < zbuffer[i]
            indices, i, dep = indices[visible], i[visible], dep[visible]
            np.minimum.at(zbuffer, i, dep)
            nearest = dep == zbuffer[i]
            selected, i = indices[nearest], i[nearest]
            frame.pixels[i] = color[selected]
            frame.surfaces[i] = slopes[selected]

    def _scalar(self, renderer: SoftwareRenderer, yaw: float, density: int, garland_gain: float) -> None:
        rotation = Mat3.yaw_pitch(yaw)
        skip = 5 if density <= 2 else 3
        for index in range(0, self.pine_count, skip):
            position, normal, direction, radius, color, exposure = self.points[index]
            p = rotation.apply(position)
            n = rotation.apply(normal)
            tangent = rotation.apply(direction)
            light = exposure * (0.3 + 0.73 * max(0, -0.52 * n.x + 0.72 * n.y + 0.47 * n.z))
            slope = PINE_FLAT
            x, y = tangent.x * renderer.camera.pixel_aspect, -tangent.dot(renderer.camera.up)
            if abs(x) < 0.40 * abs(y):
                slope = 10
            elif abs(y) >= 0.27 * abs(x):
                slope = 11 if x * y < 0 else 13
            renderer.splat(p, radius, rgb(*(channel * light for channel in color)), slope)
        gold = rgb(204 * garland_gain, 166 * garland_gain, 79 * garland_gain)
        for position, radius in self.tree.garland[::2]:
            renderer.splat(rotation.apply(position), radius, gold, GARLAND)
