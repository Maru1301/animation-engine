"""Reusable snow particles and a continuously replenished snowfall."""

import math
import random
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Snowflake:
    x: float
    y: float
    speed: float
    drift: float
    phase: float
    foreground: bool

    def advance(self, elapsed: float, width: int) -> None:
        """Integrate horizontal sway and wrap at the sides of the viewport."""
        next_phase = self.phase + 1.3 * elapsed
        sway = 0.65 * (math.cos(self.phase) - math.cos(next_phase)) / 1.3
        self.x = (self.x + self.drift * elapsed + sway) % width
        self.y += self.speed * elapsed
        self.phase = next_phase % math.tau


class Snowfall:
    def __init__(self, rng: random.Random, width: int, floor: int) -> None:
        self._rng = rng
        self.width = width
        self.floor = floor
        count = min(240, max(1, width * floor // 27))
        self.flakes = [self._spawn(rng.uniform(0, floor)) for _ in range(count)]

    def _spawn(self, y: float) -> Snowflake:
        near = self._rng.random() < 0.35
        speed = self._rng.uniform(4.6, 9.4) if near else self._rng.uniform(2.0, 5.2)
        return Snowflake(
            self._rng.random() * self.width, y, speed,
            self._rng.uniform(-2.1, 2.1), self._rng.uniform(0.0, math.tau), near,
        )

    def advance(self, elapsed: float) -> Iterator[int]:
        """Advance all flakes and yield the columns where flakes reached the ground."""
        for index, flake in enumerate(self.flakes):
            remaining = elapsed
            # Preserve any time left in the frame when a flake lands.
            while remaining > 0:
                time_to_floor = max(0.0, (self.floor - flake.y) / flake.speed)
                if remaining < time_to_floor:
                    flake.advance(remaining, self.width)
                    break
                flake.advance(time_to_floor, self.width)
                yield int(flake.x)
                remaining -= time_to_floor
                flake = self._spawn(self._rng.uniform(-5.0, -0.5))
                self.flakes[index] = flake
