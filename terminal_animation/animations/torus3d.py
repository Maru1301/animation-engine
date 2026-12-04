"""A rotating procedural torus using the generic point renderer."""

from functools import lru_cache
from math import tau

from ..animation import Animation
from ..framebuffer import Framebuffer
from ..graphics3d.math3d import Camera3D, Mat3, Vec3


@lru_cache(maxsize=1)
def _geometry():
    from ..graphics3d.geometry import torus

    return torus(1.52, 0.62, (192, 96), color=(0.045, 0.45, 0.71))


class Torus3D(Animation):
    def __init__(self) -> None:
        from ..graphics3d.points import PointLighting, PointMaterial, PointRenderer

        self._cloud = _geometry()
        material = PointMaterial(" .,:-=+*#%@", tint=(0.68, 0.95, 1.0), specular=0.63, shininess=27)
        light = PointLighting(ambient=(0.19, 0.23, 0.36), directional=(1.0, 0.93, 0.78))
        self._renderer = PointRenderer([material], lighting=light)
        self._camera = None
        self._time = 0.0

    def render_at(self, frame: Framebuffer, seconds: float) -> None:
        if self._camera is None or (self._camera.width, self._camera.height) != (frame.width, frame.height):
            self._camera = Camera3D(Vec3(0, 0, 7.9), Vec3(0, 0, 0),
                                    frame.width, frame.height, fov=32, pixel_aspect=2)
        yaw = 0.25 + (seconds * 0.74) % tau
        pitch = 0.94 + (seconds * 0.82) % tau
        self._renderer.render(self._cloud, self._camera, frame, seconds=seconds,
                              rotation=Mat3.yaw_pitch(yaw, pitch))

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self._time += elapsed
        self.render_at(frame, self._time)
