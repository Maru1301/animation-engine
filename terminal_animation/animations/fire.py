"""Rising fire particles that deposit heat into nearby cells."""

import math
import random
from dataclasses import dataclass

from ..animation import Animation
from ..framebuffer import Framebuffer

_GLYPHS = ".:;+=*#%@"
_PALETTE = (
    (122, 21, 16), (161, 31, 19), (195, 46, 20),
    (228, 66, 20), (250, 96, 23), (255, 132, 29),
    (255, 171, 40), (255, 206, 72), (255, 239, 149),
)


@dataclass
class Particle:
    x: float
    y: float
    drift: float
    rise: float
    life: float
    age: float = 0.0


class Fire(Animation):
    def __init__(self) -> None:
        self._random = random.Random()
        self._particles: list[Particle] = []
        self._spawn_credit = 0.0
        self._time = 0.0
        self._size = (0, 0)

    def _spawn(self, width: int, height: int) -> Particle:
        center = (width - 1) / 2
        x = self._random.triangular(center * 0.12, center * 1.88, center)
        return Particle(
            x, height - 1,
            self._random.uniform(-4, 4),
            self._random.uniform(0.38, 0.72) * height,
            self._random.uniform(0.65, 1.3),
        )

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        width, height = frame.width, frame.height
        if (width, height) != self._size:
            self._size = width, height
            self._particles.clear()
            self._spawn_credit = max(1, width // 2)

        self._time += elapsed
        self._spawn_credit += width * 8 * elapsed
        spawn_count = int(self._spawn_credit)
        self._spawn_credit -= spawn_count
        self._particles.extend(self._spawn(width, height) for _ in range(spawn_count))

        heat: dict[tuple[int, int], float] = {}
        active = []
        for particle in self._particles:
            particle.age += elapsed
            if particle.age >= particle.life:
                continue
            wind = 3.5 * math.sin(self._time * 3 + particle.y * 0.38)
            particle.x += elapsed * (particle.drift + wind)
            particle.y -= elapsed * particle.rise
            x, y = round(particle.x), round(particle.y)
            if y < 0 or not -1 <= x <= width:
                continue
            active.append(particle)
            intensity = (1 - particle.age / particle.life) ** 1.6
            for offset, weight in ((-1, 0.32), (0, 0.85), (1, 0.32)):
                cell = x + offset, y
                heat[cell] = heat.get(cell, 0.0) + intensity * weight

        self._particles = active
        for (x, y), intensity in heat.items():
            shade = min(len(_PALETTE) - 1, int(intensity * (len(_PALETTE) - 1)))
            frame.put(x, y, _GLYPHS[shade], _PALETTE[shade])
