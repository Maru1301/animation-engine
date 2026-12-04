"""Small playback demos for the M3 timeline and geometry authoring API."""

import math
from functools import lru_cache

from ..animation import Animation
from ..framebuffer import Framebuffer
from ..graphics3d.math3d import Camera3D, Vec3
from ..timeline import Keyframe, Timeline, TimelinePlayer, Track, clip, parallel, sequence, smoothstep


@lru_cache(maxsize=1)
def _growth_cloud():
    from ..graphics3d.geometry import cone, cylinder, merge_point_clouds
    from ..graphics3d.pointcloud import PointCloud

    layers = []
    trunk = cylinder(0.19, 0.9, (48, 24), color=(0.33, 0.13, 0.056))
    for radius, height, base, color in (
        (1.43, 1.48, 0.55, (0.022, 0.24, 0.13)),
        (1.14, 1.55, 1.15, (0.034, 0.35, 0.17)),
        (0.82, 1.49, 1.78, (0.049, 0.43, 0.19)),
    ):
        cloud = cone(radius, height, (96, 36), color=color)
        raised = cloud.positions + (0, base + height / 2, 0)
        layers.append(PointCloud(raised, cloud.normals, cloud.colors, cloud.material_ids))
    rooted = PointCloud(trunk.positions + (0, 0.45, 0), trunk.normals, trunk.colors, trunk.material_ids)
    tree = merge_point_clouds(rooted, *layers)
    return PointCloud(tree.positions, tree.normals, tree.colors, tree.material_ids,
                      reveal_times=0.12 + 0.72 * tree.positions[:, 1])


@lru_cache(maxsize=1)
def _bloom_cloud():
    import numpy as np

    from ..graphics3d.geometry import merge_point_clouds, sample_surface, sphere

    layers = [sphere(0.21, (48, 25), color=(0.95, 0.47, 0.085))]
    for length, count, phase, color in (
        (1.38, 7, 0.3, (0.74, 0.037, 0.17)),
        (1.04, 5, 0.8, (0.94, 0.08, 0.25)),
        (0.65, 4, 0.2, (1.0, 0.22, 0.34)),
    ):
        for index in range(count):
            angle = phase + index * math.tau / count
            c, s = math.cos(angle), math.sin(angle)
            reach = length * (1 + 0.08 * math.sin(3 * angle))

            def petal(u, v):
                width = (0.04 + 0.59 * np.sin(u * np.pi * 0.94)) * reach
                r = reach * (0.08 + 0.92 * u - 0.15 * u**3 * v**2)
                side = -v * width
                y = (0.38 * u + 0.33 * u**5 + 0.29 * v**2 * u) * reach
                return np.stack((c * r - s * side, y, s * r + c * side), axis=-1)

            layers.append(sample_surface(petal, (0, 1), (-1, 1), (46, 36), color=color))
    return merge_point_clouds(*layers)


@lru_cache(maxsize=1)
def _timeline():
    growth = Track([Keyframe(0, (0.6, 0.65), smoothstep), Keyframe(3.1, (1.0, 1.0))])
    bloom = Track([Keyframe(0, (0.29, 1.5, 0.27), smoothstep),
                   Keyframe(2.9, (1.37, 0.6, -0.10))])
    return Timeline(parallel(
        sequence(clip(0.2), clip(3.1, growth=growth)),
        sequence(clip(0.55), clip(2.9, bloom=bloom), clip(0.55)),
    ), loop=True, markers={"open": 3.45})


class TimelineDemo(Animation):
    def __init__(self, kind: str) -> None:
        from ..graphics3d.deform import PointWorkspace
        from ..graphics3d.points import PointLighting, PointMaterial, PointRenderer

        self.player = TimelinePlayer(_timeline())
        self._kind = kind
        if kind == "growth":
            self._workspace = PointWorkspace(_growth_cloud())
            self._eye, self._target, self._fov = Vec3(0, 2.8, 7.7), Vec3(0, 1.62, 0), 31
        elif kind == "bloom":
            self._workspace = PointWorkspace(_bloom_cloud())
            self._eye, self._target, self._fov = Vec3(0, 4.6, 4.7), Vec3(0, 0.50, 0), 33
        else:
            raise ValueError(f"Unknown timeline demo: {kind}")

        material = PointMaterial(" .,:;irsXA253hMHGS#9B&@", specular=0.16)
        self._renderer = PointRenderer([material], lighting=PointLighting(ambient=(0.35, 0.32, 0.32)))
        self._camera = None

    def render_at(self, frame: Framebuffer, seconds: float) -> None:
        self._render(frame, seconds, self.player.timeline.sample(seconds))

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        channels = self.player.advance(elapsed)
        self._render(frame, self.player.seconds, channels)

    def _render(self, frame, seconds, channels):
        from ..graphics3d.deform import Transform, radial_bend

        local_time = self.player.timeline.local_time(seconds)
        if self._kind == "growth":
            width, height = channels.get("growth", (0.6, 0.65))
            pose = Transform.from_pose(scale=(width, height, width))
            cloud = self._workspace.evaluate(local_time, transform=pose)
        else:
            radial, vertical, bend = channels.get("bloom", (0.29, 1.5, 0.27))

            def open_petals(positions, _time):
                return radial_bend(positions, radial, vertical, bend)

            cloud = self._workspace.evaluate(local_time, warp=open_petals)

        size = frame.width, frame.height
        if self._camera is None or size != (self._camera.width, self._camera.height):
            self._camera = Camera3D(self._eye, self._target, *size, fov=self._fov, pixel_aspect=2)
        self._renderer.render(cloud, self._camera, frame, seconds=local_time)
