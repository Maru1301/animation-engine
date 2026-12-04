"""Absolute-time luminous accents for scenes using the point renderer."""

from dataclasses import dataclass
from math import cos, pi, sin, tau
from typing import Callable

import numpy as np

from ..graphics3d.pointcloud import PointCloud
from ..graphics3d.points import PointMaterial


@dataclass(frozen=True, slots=True)
class EffectProfile:
    twinkles: int
    glitter: int
    burst: int
    trails: int
    gain: float
    size: float


PROFILES = {
    "subtle": EffectProfile(6, 9, 7, 1, .68, .75),
    "balanced": EffectProfile(11, 18, 13, 2, .94, 1.),
    "magical": EffectProfile(17, 28, 25, 3, 1.33, 1.23),
}

GOLD = (1., .57, .105)
HONEY = (1., .77, .31)
PINK = (1., .32, .57)
BLUSH = (1., .54, .69)


def envelope(age, life):
    """Fade smoothly to zero at both lifetime boundaries."""
    if not 0 < age < life:
        return 0.
    return sin(pi * age / life) ** 2


@dataclass(frozen=True, slots=True)
class Timing:
    start: float
    life: float
    period: float = 0.

    def age(self, seconds):
        elapsed = seconds - self.start
        return elapsed % self.period if elapsed >= 0 and self.period else elapsed


@dataclass(frozen=True, slots=True)
class Twinkle:
    position: tuple[float, float, float]
    timing: Timing
    color: tuple[float, float, float]
    peak: float
    size: float
    frequency: float
    phase: float
    anchor: int | None = None
    extended: bool = False


@dataclass(frozen=True, slots=True)
class Glitter:
    origin: tuple[float, float, float]
    velocity: tuple[float, float, float]
    drift: float
    timing: Timing
    color: tuple[float, float, float]
    peak: float
    frequency: float
    phase: float

    def state(self, seconds):
        age = self.timing.age(seconds)
        fade = envelope(age, self.timing.life)
        if not fade:
            return None
        x, y, z = self.origin
        vx, vy, vz = self.velocity
        phase = self.phase
        wobble = self.drift * (sin(phase + age * 2.4) - sin(phase))
        shimmer = .72 + .28 * (.5 + .5 * cos(age * tau * self.frequency + phase)) ** 4
        return (x + vx * age + wobble, y + vy * age, z + vz * age - .4 * wobble), self.peak * fade * shimmer


@dataclass(frozen=True, slots=True)
class Burst:
    origin: tuple[float, float, float]
    direction: tuple[float, float, float]
    spread: float
    speed: tuple[float, float]
    life: tuple[float, float]
    start: float
    period: float
    count: int
    colors: tuple[tuple[float, float, float], ...]
    peak: float

    def emit(self, rng):
        direction = np.asarray(self.direction, dtype=float)
        direction /= np.linalg.norm(direction)
        particles = []
        for index in range(self.count):
            scatter = rng.normal(size=3)
            scatter /= np.linalg.norm(scatter)
            vector = direction + scatter * self.spread
            vector *= rng.uniform(*self.speed) / np.linalg.norm(vector)
            timing = Timing(self.start + rng.uniform(0., .23), rng.uniform(*self.life), self.period)
            particles.append(Glitter(self.origin, tuple(vector), .10, timing, self.colors[index % len(self.colors)],
                                     self.peak * rng.uniform(.66, 1.), rng.uniform(1.1, 2.4), rng.uniform(0, tau)))
        return tuple(particles)


@dataclass(frozen=True, slots=True)
class LightTrail:
    curve: Callable[[float], tuple[float, float, float]]
    timing: Timing
    color: tuple[float, float, float]
    peak: float
    spacing: float = .065
    samples: int = 4


def helix(radius, height, rise, phase, turns, *, taper=0., center=(0., 0.)):
    """Build a world-space curve sampled from normalized age."""
    def curve(t):
        angle = phase + tau * turns * t
        distance = radius * (1 - taper * t)
        return center[0] + distance * cos(angle), height + rise * t, center[1] + distance * sin(angle)

    return curve


def twinkles(rng, positions, colors, profile, *, start, anchors=()):
    """Use authored positions with independent, seeded timing and intensity."""
    return tuple(Twinkle(tuple(p), Timing(start + rng.uniform(0, 3.1), rng.uniform(.64, 1.2), rng.uniform(3.4, 6.5)),
                         colors[i % len(colors)], profile.gain * rng.uniform(.74, 1.12),
                         profile.size * rng.uniform(.88, 1.25), rng.uniform(.45, 1.2), rng.uniform(0, tau),
                         anchors[i] if i < len(anchors) else None)
                 for i, p in enumerate(positions))


def glitter(rng, positions, colors, profile, *, start):
    return tuple(Glitter(tuple(p), (rng.uniform(-.38, .38), rng.uniform(.22, .66), rng.uniform(-.16, .29)),
                         rng.uniform(.06, .17), Timing(start + rng.uniform(0., 4.7), rng.uniform(.73, 1.54),
                                                      rng.uniform(4.1, 8.1)),
                         colors[i % len(colors)], profile.gain * rng.uniform(.34, .85), rng.uniform(1.3, 3.),
                         rng.uniform(0, tau)) for i, p in enumerate(positions))


def sparkle_materials():
    return [PointMaterial(glyphs, ambient=exposure, diffuse=0, specular=0)
            for glyphs, exposure in (("..:+*", 2.26), ("+*", 2.68), ("-", 2.18), ("|", 2.18))]


class SparkleField:
    """Pack scene-independent effects into fixed point slots for normal depth testing."""

    def __init__(self, stars=(), motes=(), trails=()):
        self.stars, self.motes, self.trails = stars, motes, trails
        slots, offset = [], 0
        for star in stars:
            slots.append(offset)
            offset += 9 if star.extended else 5
        self.star_slots = tuple(slots)
        self.mote_start = offset
        self.count = self.mote_start + len(motes) + sum(trail.samples for trail in trails)
        self.active_samples = 0

    def cloud(self, material_offset):
        ids = []
        for star in self.stars:
            ids.extend((1, 2, 2, 3, 3))
            if star.extended:
                ids.extend((2, 2, 3, 3))
        ids.extend([0] * (self.count - self.mote_start))
        return PointCloud(np.zeros((self.count, 3)), np.broadcast_to((0, 1, 0), (self.count, 3)),
                          np.zeros((self.count, 3)), np.asarray(ids, dtype=np.int32) + material_offset)

    def write(self, work, region, seconds, camera, anchors=()):
        """Write positions and colors into a workspace with writable color storage."""
        positions, colors = work.positions[region], work.colors[region]
        ray = camera.forward
        eye = camera.eye
        positions[:] = (eye.x - ray.x, eye.y - ray.y, eye.z - ray.z)
        colors.fill(0)
        right, up = camera.right, camera.up
        active = 0
        for base, star in zip(self.star_slots, self.stars):
            age = star.timing.age(seconds)
            fade = envelope(age, star.timing.life)
            if fade < .015:
                continue
            oscillation = .86 + .14 * (.5 + .5 * cos(tau * star.frequency * age + star.phase))
            gain = fade * star.peak * oscillation
            x, y, z = star.position
            if star.anchor is not None:
                anchor = anchors[star.anchor]
                x += anchor[0]
                y += anchor[1]
                z += anchor[2]
            positions[base] = (x, y, z)
            colors[base] = tuple(c * gain for c in star.color)
            active += 1
            opening = max(0., (fade - .53) / .47)
            if opening < .1:
                continue
            depth = (x - eye.x) * ray.x + (y - eye.y) * ray.y + (z - eye.z) * ray.z
            if depth <= .05:
                continue
            span = star.size * opening * depth / camera.focal
            # Cross arms sit on the same world-depth plane as the core.
            ratios = ((.54, .94), (1., .68)) if star.extended else ((1., .78),)
            for index, (reach, shade) in enumerate(ratios):
                arm_x = .83 * span * reach
                arm_y = .97 * span * reach
                ink = tuple(c * gain * opening * shade for c in star.color)
                for arm, axis, distance in ((1, right, arm_x), (2, right, -arm_x),
                                            (3, up, arm_y), (4, up, -arm_y)):
                    slot = base + 4 * index + arm
                    positions[slot] = (x + axis.x * distance, y + axis.y * distance, z + axis.z * distance)
                    colors[slot] = ink
                active += 4
        cursor = self.mote_start
        for mote in self.motes:
            state = mote.state(seconds)
            if state is not None:
                position, gain = state
                if gain > .018:
                    positions[cursor] = position
                    colors[cursor] = tuple(c * gain for c in mote.color)
                    active += 1
            cursor += 1
        for trail in self.trails:
            age = trail.timing.age(seconds)
            for index in range(trail.samples):
                sample = age - index * trail.spacing
                strength = trail.peak * envelope(sample, trail.timing.life) * (1 - index / trail.samples) ** 1.5
                if strength > .018:
                    positions[cursor] = trail.curve(sample / trail.timing.life)
                    colors[cursor] = tuple(c * strength for c in trail.color)
                    active += 1
                cursor += 1
        self.active_samples = active


class HighlightSweep:
    """A moving specular accent on selected authored points, with no light search."""

    def __init__(self, indices, coordinates, timing, color, width, strength):
        self.indices, self.coordinates, self.timing = indices, coordinates, timing
        self.color, self.width, self.strength = np.asarray(color), width, strength

    def apply(self, work, seconds):
        age = self.timing.age(seconds)
        fade = envelope(age, self.timing.life)
        if fade == 0:
            return
        distance = (self.coordinates - age / self.timing.life) / self.width
        gain = self.strength * fade * np.maximum(0, 1 - distance * distance) ** 2
        # Modulate the lit base. An unrevealed or dark face stays dark.
        base = work.colors[self.indices]
        work.colors[self.indices] = base + gain[:, None] * (base @ self.color)[:, None] * self.color
