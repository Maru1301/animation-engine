"""Cinematic Christmas scene using the existing animation loop and terminal framebuffer."""

import math
import random

from ..animation import Animation
from ..framebuffer import Framebuffer
from ..graphics3d.frame import ColorFramebuffer, rgb
from ..graphics3d.math3d import Camera3D, Vec3
from ..graphics3d.raster import SoftwareRenderer
from ..graphics3d.terminal import TerminalPresenter
from .christmas_effects import ParticleSystem
from .christmas_text import TextMeshGenerator
from .christmas_tree import GIFTS, ProceduralTreeGenerator

_EYE = Vec3(0.0, 3.19, 14.6)
_TARGET = Vec3(0.0, 2.86, 0.0)


def _environment(frame: ColorFramebuffer, camera: Camera3D) -> None:
    width, height = frame.width, frame.height
    for y in range(height):
        for x in range(width):
            u, v = (x + 0.5) / width - 0.5, (y + 0.5) / height
            ray = camera.ray(x + 0.5, y + 0.5)
            depth = -camera.eye.y / ray.y if ray.y < -0.001 else math.inf
            halo = math.exp(-9 * u * u - 4.5 * (v - 0.36) ** 2)
            vignette = max(0.62, 1 - (u * u * 1.12 + (v - 0.54) ** 2 * 0.58))
            base = (5 + 8 * halo, 8 + 13 * halo, 17 + 22 * halo)
            index = y * width + x
            if depth < 34:
                p = camera.eye + ray * depth
                dist = p.x * p.x + p.z * p.z
                warmth = math.exp(-0.15 * (p.x * p.x + (p.z - 1.15) ** 2))
                contact = 0.46 * math.exp(-dist * 1.25)
                for gift in GIFTS:
                    dx, dz = p.x - gift.position.x, p.z - gift.position.z
                    contact += 0.28 * math.exp(-8.5 * (dx * dx + dz * dz))
                mottling = 0.53 * math.sin(p.x * 4.4 + math.sin(p.z * 4.6)) + 0.47 * math.sin(p.z * 7.7 + p.x * 2.1)
                cloud = math.exp(-0.08 * (p.x * p.x + (p.z - 2.4) ** 2))
                snow = ((51 + 57 * warmth + 14 * cloud + mottling * 3) * (1-contact),
                        (68 + 32 * warmth + 16 * cloud + mottling * 4) * (1-contact),
                        (98 + 2 * warmth + 17 * cloud + mottling * 5) * (1-contact))
                fog = min(1, max(0, (depth - 15) / 19))
                base = tuple(a * fog + b * (1 - fog) for a, b in zip(base, snow))
                frame.depth.values[index] = depth
            frame.pixels[index] = rgb(*(channel * vignette for channel in base))

    rng = random.Random(94)
    for _ in range(min(95, width * height // 119)):
        x, y = rng.randrange(width), rng.randrange(max(1, height * 61 // 100))
        i = y * width + x
        if math.isinf(frame.depth.values[i]):
            brightness = rng.randrange(15, 63)
            frame.blend(i, (brightness, brightness + 12, brightness + 30),
                        rng.uniform(0.34, 0.67), additive=True)


class ChristmasSceneV2(Animation):
    def __init__(self, seed: int = 2705) -> None:
        self.tree = ProceduralTreeGenerator(seed)
        self.text = TextMeshGenerator()
        self.particles = ParticleSystem(seed + 71)
        self.presenter = TerminalPresenter()
        self.time = 0.0
        self._size = (0, 0)

    def _resize(self, width: int, height: int) -> None:
        self._size = width, height
        camera = Camera3D(_EYE, _TARGET, width, height, fov=29.3)
        self._base = ColorFramebuffer(width, height)
        _environment(self._base, camera)
        self.tree.draw(SoftwareRenderer(self._base, camera))
        self._frame = ColorFramebuffer(width, height)
        self._renderer = SoftwareRenderer(self._frame, camera)

    def render_pixels(self, width: int, rows: int, seconds: float) -> ColorFramebuffer:
        """Render an absolute time through the same pipeline used in the terminal."""
        size = width, rows * 2
        if size != self._size:
            self._resize(*size)
        self._frame.restore(self._base)
        self.text.draw(self._renderer, seconds)
        self.particles.draw(self._renderer, self.tree.bulbs, seconds)
        return self._frame

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self.time += elapsed
        self.presenter.present(self.render_pixels(frame.width, frame.height, self.time), frame)
