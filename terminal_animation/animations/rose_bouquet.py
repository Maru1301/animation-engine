"""Blooming roses, falling petals, and animated extruded typography."""

import math
from functools import lru_cache

from ..animation import Animation
from ..framebuffer import Framebuffer
from ..graphics3d.ascii import RAMP
from ..graphics3d.math3d import Camera3D, Mat3, Vec3
from ..timeline import Keyframe, Timeline, Track, clip, smoothstep

EYE = Vec3(0, 6.55, 11.85)
TARGET = Vec3(0, 2.40, .25)
TITLE_START = 2.70
BLOOM_END = 5.75


@lru_cache(maxsize=1)
def _timeline():
    from .rose_geometry import FLOWERS

    tracks = {
        f"rose{i}": Track([Keyframe(start, 0, smoothstep), Keyframe(start + 4.15, 1)])
        for i, (_, _, _, _, start) in enumerate(FLOWERS)
    }
    tracks["title"] = Track([Keyframe(TITLE_START, 0, smoothstep), Keyframe(4.6, 1)])
    return Timeline(clip(BLOOM_END, **tracks))


class _Atmosphere:
    PETALS = 8
    STARS = 26

    def __init__(self, seed):
        import numpy as np

        rng = np.random.default_rng(seed + 689)
        self.falls = [
            (rng.uniform(.2, 7), rng.uniform(3.2, 4.6), (-1 if i % 2 else 1),
             rng.uniform(1.28, 2.15), rng.uniform(.45, 1.45), rng.uniform(0, math.tau))
            for i in range(self.PETALS)
        ]
        self.positions = rng.uniform((-4.5, .30, -3.5), (4.5, 5.7, -.7), (self.STARS, 3))
        self.rate = rng.uniform(.55, 1.65, self.STARS)
        self.phase = rng.uniform(0, math.tau, self.STARS)
        self.glow = np.array((.20, .13, .125), dtype=np.float32)

    def groups(self, petal):
        import numpy as np

        from ..graphics3d.pointcloud import PointCloud
        from .rose_geometry import SPARK

        starfield = PointCloud(self.positions, np.tile((0, 1, 0), (self.STARS, 1)),
                               np.broadcast_to(self.glow, (self.STARS, 3)), np.full(self.STARS, SPARK))
        return (("stars", starfield), *((f"fall{i}", petal) for i in range(self.PETALS)))

    def update(self, work, regions, seconds):
        import numpy as np

        from ..graphics3d.deform import Transform

        pulse = .50 + .50 * np.sin(seconds * self.rate + self.phase)
        work.colors[regions["stars"]] = self.glow * (.14 + .86 * pulse**5)[:, None]
        entrance = smoothstep(max(0, min(1, (seconds - 1.1) / .60)))
        for i, (phase, life, side, start_x, start_z, turn) in enumerate(self.falls):
            age = (seconds + phase) % (life + 3.0)
            region = regions[f"fall{i}"]
            if seconds <= 1.1 or age >= life:
                work.positions[region] = (0, 0, 30)
                continue
            t = age / life
            drift = math.sin(age * 2.5 + turn)
            x = side * (start_x + 1.34 * t) + .22 * drift
            y = 3.26 - 3.05 * t + .12 * drift
            z = start_z + .70 * t + .16 * math.sin(age * 1.8 + turn)
            scale = .65 + .34 * math.sin(math.pi * t)
            pose = Transform.from_pose(translation=(x, y, z), scale=scale,
                                       rotation=Mat3.yaw_pitch(age * 4.0 + turn, age * 2.3))
            work.evaluate(seconds, transform=pose, region=region)
            envelope = entrance * min(1, 11*t, 9*(1-t))
            work.colors[region] = work.source.colors[region] * (envelope * .74)


def _materials(ramp):
    from ..graphics3d.points import PointMaterial
    from . import rose_geometry as ink

    material = PointMaterial
    result = {
        ink.PETAL: material(ramp, ambient=.91, diffuse=1.12, specular=.22, shininess=17,
                            emission=(.029, .005, .011)),
        ink.LEAF: material(" .,:;-irsXA2#@", ambient=.91, diffuse=1.12, specular=.14),
        ink.STEM: material(" .,:;irx2", ambient=.88, diffuse=1.0, specular=.07),
        ink.PAPER: material(" .,:;irsXA253hMH", ambient=1.20, diffuse=1.08, specular=.10),
        ink.RIBBON: material(" .,:;irsXA2h#@", ambient=1.27, diffuse=1.06, specular=.54, shininess=11,
                             emission=(.051, .005, .014)),
        ink.GOLD: material(" .:-=+*x#%&@", ambient=1.25, diffuse=1.06, specular=.33,
                           emission=(.13, .060, .021)),
        ink.EDGE: material(" .,:;=+ox#", ambient=1.1, diffuse=1.08, specular=.63,
                           tint=(.83, .66, .58), emission=(.07, .021, .007)),
        ink.FALLEN: material(" .,:*+sS", ambient=1.8, diffuse=.66, specular=.10),
        ink.SPARK: material("....+*", ambient=1.30, diffuse=0, specular=0),
    }
    return [result[i] for i in range(len(result))]


class RoseBouquet(Animation):
    def __init__(self, *, quality: str = "medium", ramp: str = RAMP, seed: int = 517) -> None:
        from ..graphics3d.deform import assemble_point_groups
        from ..graphics3d.points import PointLighting, PointRenderer
        from .rose_geometry import FLOWERS, bouquet_geometry

        geometry, petal = bouquet_geometry(quality, seed)
        self._atmosphere = _Atmosphere(seed)
        self._work, self._regions = assemble_point_groups((*geometry, *self._atmosphere.groups(petal)))
        self._work.colors = self._work.colors.copy()
        self._flowers = FLOWERS
        self._timeline = _timeline()
        self._camera = None
        self._time = 0.0
        self._renderer = PointRenderer(
            _materials(ramp), background=(6, 4, 10),
            lighting=PointLighting(ambient=(.32, .28, .33), directional=(1.0, .83, .75),
                                   to_light=(-.48, .76, .52)),
        )

    def render_at(self, frame: Framebuffer, seconds: float) -> None:
        from ..graphics3d.deform import Transform

        channels = self._timeline.sample(seconds)
        size = frame.width, frame.height
        if self._camera is None or size != (self._camera.width, self._camera.height):
            aspect = size[0] / size[1]
            fov = min(52, 31.2 * max(1, 3.1 / aspect))
            # The camera already fits the horizontal span in very tall grids.
            # Close the field of view gradually to give the bouquet more room.
            portrait = max(0, min(1, (2.5 - aspect) / 1.35))
            fov += portrait * (22.5 - fov)
            self._camera = Camera3D(EYE, TARGET, *size, fov=fov, pixel_aspect=2)

        work, regions = self._work, self._regions
        sway = math.sin(seconds * .52)
        bouquet = Transform.from_pose(rotation=Mat3.yaw_pitch(.11*sway, .025*sway),
                                      pivot=(0, .65, 0))
        work.evaluate(seconds, transform=bouquet, region=regions["bouquet"])
        for i, (origin, scale, lean, _, _) in enumerate(self._flowers):
            name = f"rose{i}"
            opening = channels[name]
            turn = .27 * origin[0] + .05 * math.sin(.61*seconds + i)
            head = Transform.from_pose(translation=origin, rotation=Mat3.yaw_pitch(turn, lean), scale=scale)

            pose = bouquet @ head
            region = regions[name]
            if opening == 1:
                work.evaluate(seconds, transform=pose, region=region)
            else:
                work.evaluate_radial_bend(.29 + .71*opening, 1.25 - .25*opening, .66*(1-opening),
                                          transform=pose, region=region)

        title = regions["title"]
        if seconds < TITLE_START:
            work.positions[title] = (0, 0, 30)
        else:
            show = channels["title"]
            bob = .035 * math.sin(seconds * 1.39)
            pose = Transform.from_pose(translation=(0, .49 + bob - .21*(1-show), 1.57),
                                       rotation=Mat3.yaw_pitch(.16 * math.sin(.75*seconds), -.06),
                                       scale=.33 + .61*show)
            work.evaluate(seconds, transform=pose, region=title)

        self._atmosphere.update(work, regions, seconds)
        self._renderer.render(work, self._camera, frame, seconds=seconds)

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self._time += elapsed
        self.render_at(frame, self._time)
