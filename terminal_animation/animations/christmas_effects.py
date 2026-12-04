"""Sparse snow, gold spiral sparks, burst timing, and light traveling over the pine."""

import math
import random
from dataclasses import dataclass

from ..colors import RGB
from ..graphics3d.math3d import Vec3
from ..graphics3d.raster import BloomProcessor, SoftwareRenderer
from .christmas_tree import FOLIAGE, STAR_POSITION, Bulb, pine_radius

_GOLD: tuple[RGB, ...] = (
    (255, 193, 77), (255, 163, 52), (255, 227, 150), (255, 243, 194),
)


@dataclass(frozen=True, slots=True)
class Flake:
    x: float
    z: float
    phase: float
    speed: float
    drift: float


@dataclass(frozen=True, slots=True)
class Spark:
    angle: float
    height: float
    phase: float
    life: float
    interval: float
    color: RGB


def _phase(seconds: float, rate: float) -> float:
    return (seconds % (math.tau / rate)) * rate


def _light_foliage(renderer: SoftwareRenderer, source: tuple[float, float, float],
                   color: RGB, strength: float) -> None:
    """Approximate a small point light on visible branches at the emitter depth."""
    x, y, depth = source
    frame = renderer.frame
    radius = 2.8
    for py in range(max(0, math.floor(y - radius)), min(frame.height, math.ceil(y + radius))):
        for px in range(max(0, math.floor(x - radius)), min(frame.width, math.ceil(x + radius))):
            i = py * frame.width + px
            if frame.surfaces[i] != FOLIAGE:
                continue
            separation = abs(frame.depth.values[i] - depth)
            if separation < 0.55:
                fade = max(0.0, 1 - math.hypot(px + 0.5 - x, py + 0.5 - y) / radius)
                if fade:
                    frame.blend(i, color, strength * fade * (1 - separation / 0.55), additive=True)


class ParticleSystem:
    def __init__(self, seed: int) -> None:
        rng = random.Random(seed)
        self.snow = [
            Flake(rng.uniform(-7.8, 7.8), rng.uniform(-6.5, 6.8), rng.uniform(0, 8),
                  rng.uniform(0.29, 0.63), rng.uniform(0.07, 0.29))
            for _ in range(62)
        ]
        self.sparks = [
            Spark(rng.uniform(0, math.tau), rng.uniform(0.34, 4.25), rng.uniform(0, 8),
                  rng.uniform(0.85, 1.75), rng.uniform(5.5, 10.5), rng.choice(_GOLD))
            for _ in range(32)
        ]
        self.burst = [
            Spark(rng.uniform(-0.68, 0.68), rng.uniform(-0.5, 0.65), rng.uniform(0, 0.43),
                  rng.uniform(0.57, 1.25), 0, rng.choice(_GOLD))
            for _ in range(14)
        ]

    def draw(self, renderer: SoftwareRenderer, bulbs: list[Bulb], seconds: float) -> None:
        frame = renderer.frame
        wave = (seconds + 0.2) % 8.6
        if wave < 2.15:
            crest_y = frame.height * (0.78 - 0.70 * wave / 2.15)
            envelope = 0.19 * math.sin(math.pi * wave / 2.15)
            radius = max(1.5, frame.height * 0.045)
            for y in range(max(0, round(crest_y-radius*2)), min(frame.height, round(crest_y+radius*2))):
                row = y * frame.width
                for x in range(frame.width):
                    i = row + x
                    if frame.surfaces[i] == FOLIAGE:
                        dy = (y - crest_y) / radius + 0.64 * math.sin(x * 0.065 + seconds)
                        intensity = envelope * max(0.0, 1 - abs(dy)) ** 2
                        if intensity:
                            frame.blend(i, (218, 158, 61), intensity, additive=True)

        for bulb in bulbs:
            shimmer = 0.43 + 0.50 * (0.5 + 0.5 * math.sin(_phase(seconds, bulb.speed) + bulb.phase)) ** 1.8
            source = renderer.particle(bulb.position, bulb.color, shimmer, size=0.91, bias=0.027)
            if source is not None:
                _light_foliage(renderer, source, bulb.color, shimmer * 0.15)
                BloomProcessor.glow(frame, source, bulb.color, 2.8, shimmer * 0.28)

        star = renderer.camera.project(STAR_POSITION + Vec3(0, 0.02, 0.12))
        if star is not None:
            pulse = 0.59 + 0.13 * math.sin(_phase(seconds, 1.5))
            self._star_glow(renderer, star, pulse)

        for spark in self.sparks:
            age = (seconds + spark.phase) % spark.interval
            if age < spark.life:
                self._spark(renderer, spark, age, spark.angle, spark.height, burst=False)
        burst_time = (seconds + 5.0) % 8.2
        event = math.floor((seconds + 5.0) / 8.2)
        for spark in self.burst:
            age = burst_time - spark.phase
            if 0 < age < spark.life:
                direction = (math.pi / 2 + 0.9 * math.sin(event * 2.2 + 0.5))
                self._spark(renderer, spark, age, direction + spark.angle, 2.3 + spark.height, burst=True)

        for flake in self.snow:
            y = 7.5 - (seconds * flake.speed + flake.phase) % 8.0
            x = flake.x + 0.39 * math.sin(seconds * flake.drift + flake.phase)
            depth = max(1.0, renderer.camera.eye.z - flake.z)
            edge_fade = min(1.0, max(0.0, y * 2.4), max(0.0, 7.5 - y))
            renderer.particle(Vec3(x, y, flake.z), (175, 202, 235),
                              opacity=edge_fade * min(0.75, 3.9 / depth), additive=False,
                              size=min(1.7, 0.32 + renderer.camera.focal * 0.032 / depth))

    @staticmethod
    def _star_glow(renderer: SoftwareRenderer, source: tuple[float, float, float], pulse: float) -> None:
        x, y, depth = source
        frame = renderer.frame
        core_x, core_y = math.floor(x), math.floor(y)
        if not (0 <= core_x < frame.width and 0 <= core_y < frame.height):
            return
        if not frame.depth.visible(core_y * frame.width + core_x, depth, bias=0.2):
            return
        BloomProcessor.glow(frame, source, (255, 160, 55), max(3.5, frame.height * 0.095), pulse * 0.67)
        BloomProcessor.glow(frame, source, (255, 213, 127), 2.4, pulse * 0.70)

    @staticmethod
    def _spark(renderer: SoftwareRenderer, spark: Spark, age: float,
               direction: float, base_y: float, *, burst: bool) -> None:
        brightness = math.sin(math.pi * age / spark.life) ** 1.55
        for trail in (3, 2, 1, 0):
            t = age - trail * 0.045
            if t < 0:
                continue
            theta = direction + t * (1.18 if burst else 1.36)
            y = base_y + t * (0.72 if burst else 0.85)
            radius = pine_radius(y) + 0.26 + (t * 0.8 if burst else 0.14)
            position = Vec3(radius * math.cos(theta), y, radius * math.sin(theta))
            head = renderer.particle(position, spark.color, brightness * (1 - trail * 0.22),
                                     size=1.16 if trail == 0 else 0.78)
            if trail == 0 and head is not None:
                _light_foliage(renderer, head, spark.color, brightness * 0.33)
                BloomProcessor.glow(renderer.frame, head, spark.color,
                                    3.1 if burst else 2.45, brightness * 0.34)
