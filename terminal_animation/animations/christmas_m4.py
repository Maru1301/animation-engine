"""Christmas composition authored on the shared procedural ASCII point pipeline."""

import math
from functools import lru_cache
from time import perf_counter

from ..animation import Animation
from ..framebuffer import Framebuffer
from ..graphics3d.ascii import QUALITY, RAMP
from ..graphics3d.math3d import Camera3D, Mat3
from ..timeline import Keyframe, Timeline, Track, clip, ease_out, smoothstep
from .christmas_ascii_text import rotation_angle
from .christmas_effects import ParticleSystem
from .christmas_tree import pine_radius
from .christmas_v3 import EYE, FOV, TARGET
from .christmas_v4 import ForegroundGreeting

_QUALITIES = tuple(QUALITY)


class _Atmosphere:
    """Fill stable point slots with animated emitters, trails and foreground snow."""

    def __init__(self, seed, bulbs):
        import numpy as np

        from .christmas_m4_geometry import linear_rgb, reveal_at, xyz

        bank = ParticleSystem(seed + 71)
        self.flakes = bank.snow
        self.sparks = bank.sparks
        self.burst = bank.burst
        self.spark_colors = {particle.color: linear_rgb(particle.color)
                             for particle in (*self.sparks, *self.burst)}
        self.bulbs = np.asarray([xyz(bulb.position) for bulb in bulbs])
        self.bulb_reveal = reveal_at(self.bulbs)
        self.bulb_color = linear_rgb([bulb.color for bulb in bulbs])
        self.bulb_phase = np.asarray([bulb.phase for bulb in bulbs])
        self.bulb_speed = np.asarray([bulb.speed for bulb in bulbs])
        self.snow_color = linear_rgb((147, 176, 215))
        self.spark_slots = 3 * (len(self.sparks) + len(self.burst))

    def slots(self):
        from .christmas_m4_geometry import BULB, SNOW, SPARK, cloud
        import numpy as np

        return tuple((name, cloud(np.zeros((size, 3)), (0, 1, 0), (0, 0, 0), kind))
                     for name, size, kind in (
                         ("snow", len(self.flakes), SNOW),
                         ("spark", self.spark_slots, SPARK),
                         ("bulb", len(self.bulbs), BULB),
                     ))

    def update(self, work, regions, seconds, pose, opening):
        import numpy as np

        for i, flake in enumerate(self.flakes, start=regions["snow"].start):
            y = 7.5 - (seconds * flake.speed + flake.phase) % 8
            drift = .38 * math.sin(seconds * flake.drift + flake.phase)
            fade = max(0, min(1, y * 3, 7.5 - y))
            gain = fade * min(.64, 5.2 / (EYE.z - flake.z))
            work.positions[i] = (flake.x + drift, y, flake.z) if gain > .06 else (0, 0, 30)
            work.colors[i] = self.snow_color * gain

        spot = regions["spark"]
        work.positions[spot] = (0, 0, 30)
        if opening > .45:
            i = spot.start
            for spark in self.sparks:
                age = (seconds + spark.phase) % spark.interval
                if age < spark.life:
                    i = self._trail(work, i, spark, age, spark.angle, spark.height, opening, burst=False)
            phase = (seconds + 5.0) % 8.2
            for spark in self.burst:
                age = phase - spark.phase
                if 0 < age < spark.life:
                    i = self._trail(work, i, spark, age, spark.angle + 1.15,
                                    spark.height + 2.2, opening, burst=True)

        bulbs = regions["bulb"]
        work.positions[bulbs] = self.bulbs @ pose.basis.T + pose.offset
        strength = .24 + .74 * (.5 + .5 * np.sin(seconds * self.bulb_speed + self.bulb_phase)) ** 2.5
        work.colors[bulbs] = self.bulb_color * strength[:, None]
        work.positions[bulbs][self.bulb_reveal > seconds] = (0, 0, 30)

    def _trail(self, work, index, spark, age, angle, height, opening, *, burst):
        envelope = math.sin(math.pi * age / spark.life) ** 1.65 * opening
        for step in (2, 1, 0):
            t = age - .09 * step
            strength = envelope * (1 - step * .32)
            if t < 0 or strength < .075:
                continue
            y = (height + t * .86) * (.44 + .56 * opening)
            radius = pine_radius(y) + .31 + (.42 * t if burst else .11)
            theta = angle + t * 1.21
            work.positions[index] = (radius * math.cos(theta), y, radius * math.sin(theta))
            work.colors[index] = self.spark_colors[spark.color] * strength
            index += 1
        return index


@lru_cache(maxsize=1)
def _growth_timeline():
    from .christmas_m4_geometry import GREETING_START, GROWTH_SECONDS

    finish = GROWTH_SECONDS
    height = Track([Keyframe(0, .44, ease_out), Keyframe(finish, 1)])
    spread = Track([Keyframe(0, .55, smoothstep), Keyframe(finish, 1)])
    greeting = Track([Keyframe(GREETING_START, .25, smoothstep), Keyframe(GREETING_START + .75, 1)])
    return Timeline(clip(finish, height=height, spread=spread, greeting=greeting))


def _materials(ramp):
    from ..graphics3d.points import PointMaterial
    from . import christmas_m4_geometry as mesh

    material = PointMaterial
    result = {
        mesh.PINE: material(ramp, ambient=.84, diffuse=1.03, specular=.025),
        mesh.NEEDLE: material(ramp, directions="-\\|/", ambient=.83, diffuse=1.05, specular=.025),
        mesh.WOOD: material(" .,:;i=+#", ambient=.94, specular=.03),
        mesh.GARLAND: material(" .,:+*x", ambient=1.06, diffuse=.78, specular=.13),
        mesh.BAUBLE: material(" .:+oO8#", ambient=1.13, diffuse=1, specular=.69, shininess=19),
        mesh.STAR: material(" .+*X#&@", ambient=1.00, diffuse=.95, specular=.45,
                            emission=(.36, .15, .023)),
        mesh.PAPER: material(" .,:;=+x#@", ambient=1.16, diffuse=.92, specular=.08),
        mesh.RIBBON: material(" .,:=+*#%@", ambient=1.18, diffuse=.96, specular=.25),
        mesh.FACE: material(" .:-=+*x#%&@", ambient=1.14, diffuse=1.21, specular=.28,
                            emission=(.13, .057, .007)),
        mesh.BEVEL: material(" .:=+X#%@&", ambient=1.15, diffuse=1.27, specular=.74, shininess=15,
                             emission=(.11, .047, .007)),
        mesh.SIDE: material(" .,:;-=+o", tint=(.77, .65, .39), ambient=1.11, diffuse=.84, specular=.18),
        mesh.GROUND: material("....,::", ambient=.62, diffuse=.45, specular=0),
        mesh.SNOW: material("...+*", ambient=2.0, diffuse=0, specular=0),
        mesh.SPARK: material("...+*", ambient=3.25, diffuse=0, specular=0),
        mesh.BULB: material("...+*", ambient=3.2, diffuse=0, specular=0),
    }
    return [result[index] for index in range(len(result))]


class ChristmasSceneM4(Animation):
    """Growing pine, orbiting typography and particles in one depth pass."""

    def __init__(self, *, quality: str = "high", ramp: str = RAMP,
                 tree_speed: float = 6.4, greeting_speed: float = 20.0,
                 tree_direction: str = "left", greeting_direction: str = "left",
                 fps: int = 30, adaptive: bool = True, seed: int = 2705) -> None:
        from ..graphics3d.points import PointLighting, PointRenderer

        self.quality = quality
        self.seed = seed
        self.tree_speed, self.greeting_speed = tree_speed, greeting_speed
        self.tree_direction, self.greeting_direction = tree_direction, greeting_direction
        self.adaptive = adaptive
        self._budget = 1 / fps
        self._slow = 0
        self._time = 0.0
        self._camera = None
        self._loaded_quality = None
        self._timeline = _growth_timeline()
        light = PointLighting(ambient=(.37, .38, .40), directional=(1, .92, .76),
                              to_light=(-.53, .70, .49))
        self._renderer = PointRenderer(_materials(ramp), lighting=light)
        self._load_geometry()

    def _load_geometry(self):
        import numpy as np

        from ..graphics3d.deform import assemble_point_groups
        from .christmas_m4_geometry import GARLAND, NEEDLE, PINE, scene_geometry

        geometry, self._letters, bulbs, self._star = scene_geometry(self.seed, self.quality)
        self._effects = _Atmosphere(self.seed, bulbs)
        self._work, self._regions = assemble_point_groups((*geometry, *self._effects.slots()))
        self._work.colors = self._work.colors.copy()
        ids = self._work.material_ids
        self._garland = np.flatnonzero(ids == GARLAND)
        self._foliage = np.flatnonzero((ids == PINE) | (ids == NEEDLE))
        self._wave_height = self._work.source.positions[self._foliage, 1]
        self._wave_active = False
        self._loaded_quality = self.quality

    def render_at(self, target: Framebuffer, seconds: float) -> None:
        from ..graphics3d.deform import Transform

        channels = self._timeline.sample(seconds)
        height, spread = channels["height"], channels["spread"]
        if self._loaded_quality != self.quality:
            self._load_geometry()
        size = target.width, target.height
        if self._camera is None or size != (self._camera.width, self._camera.height):
            self._camera = Camera3D(EYE, TARGET, *size, min(48, (FOV + 1.1) * max(1, 3.27 * size[1] / size[0])),
                                    pixel_aspect=2)

        yaw = rotation_angle(seconds, self.tree_speed, self.tree_direction)
        orbit = rotation_angle(seconds - self._timeline.duration, self.greeting_speed, self.greeting_direction)
        tree = Transform.from_pose(rotation=Mat3.yaw_pitch(yaw), scale=(spread, height, spread))
        work, regions = self._work, self._regions
        work.evaluate(seconds, transform=tree, region=regions["tree"])
        star = Transform.from_pose(translation=self._star, rotation=Mat3.yaw_pitch(.19 * math.sin(yaw)), scale=1.07)
        work.evaluate(seconds, transform=star, region=regions["star"])
        for index, offset in enumerate(self._letters):
            position, rotation = ForegroundGreeting.placement(offset, orbit)
            dip = .30 * max(0, math.cos(orbit + offset))
            pose = Transform.from_pose(translation=(position.x, position.y - dip, position.z),
                                       rotation=rotation, scale=.91 * channels["greeting"])
            work.evaluate(seconds, transform=pose, region=regions[index])

        opening = (height - .44) / .56
        self._light_canopy(seconds, orbit)
        self._effects.update(work, regions, seconds, tree, opening)
        self._renderer.render(work, self._camera, target, seconds=seconds)

    def _light_canopy(self, seconds, orbit):
        import numpy as np

        colors, unlit = self._work.colors, self._work.source.colors
        colors[self._garland] = unlit[self._garland] * (1 - .51 * max(0, math.cos(orbit)) ** 3)
        wave = (seconds + 4.9) % 8.2
        if wave < 1.6:
            crest = .75 + wave * 2.75
            band = np.clip(1 - np.abs(self._wave_height - crest) / .72, 0, 1)
            intensity = .021 * math.sin(math.pi * wave / 1.6)
            warmth = band[:, None] * np.array((1, .68, .15), dtype=np.float32) * intensity
            colors[self._foliage] = unlit[self._foliage] + warmth
            self._wave_active = True
        elif self._wave_active:
            colors[self._foliage] = unlit[self._foliage]
            self._wave_active = False

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self._time += elapsed
        prepared = self._loaded_quality == self.quality
        start = perf_counter()
        self.render_at(frame, self._time)
        if self.adaptive and prepared:
            slow = perf_counter() - start > self._budget * .88
            self._slow = max(0, self._slow + (1 if slow else -2))
            if self._slow >= 20 and self.quality != _QUALITIES[0]:
                self.quality = _QUALITIES[_QUALITIES.index(self.quality) - 1]
                self._slow = 0
