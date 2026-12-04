"""Layered rose bloom, satin ribbon, and a quiet three-dimensional greeting."""

import math
from dataclasses import replace
from functools import lru_cache

from ..animation import Animation
from ..graphics3d.math3d import Camera3D, Mat3, Vec3
from ..timeline import Keyframe, Timeline, Track, clip, smoothstep

TITLE_START = 5.72
HERO_TIME = 7.65
PETAL_RAMP = " .,:;ilrvcouxnzsX2a3ShH#@"


@lru_cache(maxsize=1)
def _timeline():
    return Timeline(clip(8.0,
        wrap=Track([Keyframe(3.58, .52, smoothstep), Keyframe(4.85, 1)]),
        ribbon=Track([Keyframe(4.50, .52, smoothstep), Keyframe(5.46, 1)]),
        title=Track([Keyframe(TITLE_START, 0, smoothstep), Keyframe(7.52, 1)]),
    ))


def framing(columns, rows):
    """Use a closer portrait framing and retain breathing room around the title."""
    aspect = columns / rows
    landscape = min(1.0, max(0.0, (aspect - 1.13) / 1.52))
    camera = Camera3D(Vec3(0, 6.14 + .48 * landscape, 12.24 + .48 * landscape),
                      Vec3(0, 2.78 - .055 * landscape, .17), columns, rows,
                      fov=19.4 + 10.7 * landscape, pixel_aspect=2)
    return camera, .86 + .14 * landscape


def rose_materials(ramp):
    from ..graphics3d.points import PointMaterial
    from .rose_bouquet import _materials
    from .rose_geometry import EDGE, FALLEN, GOLD, LEAF, PAPER, PETAL, RIBBON, SPARK, STEM

    materials = _materials(ramp)
    response = {
        PETAL: dict(ambient=1.09, diffuse=1.13, specular=.055, shininess=26, emission=(.042, .007, .013)),
        LEAF: dict(ambient=.91, diffuse=1.16, specular=.09, shininess=26),
        STEM: dict(ambient=.86, diffuse=.91),
        PAPER: dict(ambient=.96, diffuse=.98, specular=.032),
        RIBBON: dict(ambient=.92, diffuse=1.14, specular=.34, shininess=22, emission=(.030, .007, .017)),
        GOLD: dict(ambient=.88, diffuse=.99, specular=.09, shininess=30, emission=(.034, .016, .003)),
        EDGE: dict(ambient=.86, diffuse=1.03, tint=(.96, .84, .68), specular=.45, shininess=24,
                   emission=(.025, .010, .004)),
        FALLEN: dict(ambient=1.24, diffuse=.64, specular=.08),
        SPARK: dict(ambient=.94),
    }
    for index, values in response.items():
        materials[index] = replace(materials[index], **values)
    materials.extend((
        PointMaterial(" .,:;ovxsX#", ambient=1.08, diffuse=1.19, specular=.105, shininess=26,
                      emission=(.072, .019, .034)),
        PointMaterial(" .,:;+x", directions="-\\|/", ambient=.88, diffuse=1.03, specular=.06),
        PointMaterial(" .,:;-=o", tint=(.58, .49, .38), ambient=.79, diffuse=.91, specular=.13),
    ))
    return materials


class _Accents:
    def __init__(self, seed):
        import numpy as np

        rng = np.random.default_rng(seed + 764)
        self.falls = tuple(
            (5.36 + i * .63 + rng.uniform(0, .33), rng.uniform(2.7, 3.5),
             rng.uniform(7.4, 9.5), (-1 if i % 2 else 1), rng.uniform(1.69, 2.36),
             rng.uniform(0, math.tau), rng.uniform(.55, .95))
            for i in range(6))
        self.positions = rng.uniform((-4.30, .65, -3.0), (4.30, 5.65, -1.6), (16, 3))
        self.rate = rng.uniform(.61, 1.31, len(self.positions))
        self.phase = rng.uniform(0, math.tau, len(self.positions))
        self.color = np.array((.22, .131, .081), dtype=np.float32)

    def slots(self, petal):
        import numpy as np

        from ..graphics3d.pointcloud import PointCloud
        from .rose_geometry import SPARK

        count = len(self.positions)
        stars = PointCloud(self.positions, np.broadcast_to((0, 1, 0), (count, 3)),
                           np.broadcast_to(self.color, (count, 3)), np.full(count, SPARK))
        return (("stars", stars), *((f"fall{i}", petal) for i in range(len(self.falls))))

    def update(self, work, regions, seconds):
        import numpy as np

        from ..graphics3d.deform import Transform

        pulse = .5 + .5 * np.sin(seconds * self.rate + self.phase)
        sky = smoothstep(min(1, seconds / 1.90))
        work.colors[regions["stars"]] = self.color * (sky * (.09 + .73 * pulse ** 6))[:, None]
        for i, (start, life, interval, side, origin_x, phase, reach) in enumerate(self.falls):
            region = regions[f"fall{i}"]
            age = (seconds - start) % interval
            if seconds <= start or age >= life:
                work.positions[region] = (0, 0, 30)
                continue
            t = age / life
            drift = math.sin(2.3 * age + phase)
            x = side * (origin_x + reach * t) + .165 * drift
            y = 3.50 - 2.72 * t - .25 * t*t + .096 * drift
            z = .65 + .57 * t + .17 * math.sin(age * 1.27 + phase)
            roll = Mat3.yaw_pitch(age * (2.8 + .17*i) + phase, .24 + age * 2.05)
            pose = Transform.from_pose(translation=(x, y, z), rotation=roll,
                                       scale=.69 + .16 * math.sin(math.pi * t))
            work.evaluate(seconds, transform=pose, region=region)
            fade = smoothstep(min(1, 7 * t, 7 * (1-t)))
            work.colors[region] = work.source.colors[region] * (.69 * fade)


class RoseBouquetM8(Animation):
    """A staggered five-rose bloom evaluated at an absolute timestamp."""

    def __init__(self, *, quality="medium", ramp=PETAL_RAMP, seed=517,
                 brightness="radiant", effects="magical", finite_flares=False):
        import numpy as np

        from ..graphics3d.deform import assemble_point_groups
        from ..graphics3d.points import PointLighting, PointRenderer
        from .m8_vibrancy import LIGHTING, luminous_field, rose_palette, sweep
        from .rose_m8_geometry import bouquet_parts
        from .rose_hybrid_tea import HybridTeaWorkspace
        from .rose_m8_petals import PETAL_LIP
        from .sparkle_effects import BLUSH, PROFILES, Timing, sparkle_materials

        self.quality, self.seed = quality, seed
        stage, self._rigs, self._heads, petal = bouquet_parts(quality, seed)
        self._accents = _Accents(seed)
        self._effects = effects
        materials = rose_materials(ramp)
        rose_palette(materials, brightness)
        groups = (*stage, *self._accents.slots(petal))
        if effects:
            profile = PROFILES[effects]
            head_count = min(len(self._rigs), profile.twinkles // 3 + 1)
            self._sparkles = luminous_field("rose", effects, seed, head_count, finite_flares=finite_flares)
            groups += (("luminous", self._sparkles.cloud(len(materials))),)
            materials.extend(sparkle_materials())
        self._work, self._regions = assemble_point_groups(groups)
        self._work.colors = self._work.colors.copy()
        if effects:
            anchors = []
            for index, rig in enumerate(self._rigs[:head_count]):
                lips = np.flatnonzero(rig.cloud.material_ids == PETAL_LIP)
                xyz = rig.cloud.positions[lips]
                best = np.argmax(xyz[:, 2] + .37 * xyz[:, 0] * (-1 if index % 2 else 1))
                anchors.append(self._regions[index].start + lips[best])
            self._anchors = np.asarray(anchors)
            self._ribbon_glint = sweep(self._work, self._regions["ribbon"], Timing(5.02, 1.35, 6.18),
                                       .76 * profile.gain, color=BLUSH)
            self._title_glint = sweep(self._work, self._regions["title"], Timing(7.31, 1.54, 5.88),
                                      .69 * profile.gain)
        self._petals = HybridTeaWorkspace(max(len(rig.cloud.positions) for rig in self._rigs))
        ambient, directional = LIGHTING["rose"][brightness]
        self._renderer = PointRenderer(materials, background=(7, 4, 9),
            lighting=PointLighting(ambient=ambient, directional=directional, to_light=(-.69, .65, .38)))
        self._camera, self._time = None, 0.0

    def _update_luminous(self, seconds):
        work, regions = self._work, self._regions
        self._sparkles.write(work, regions["luminous"], seconds, self._camera, work.positions[self._anchors])
        ribbon = regions["ribbon"]
        work.colors[ribbon] = work.source.colors[ribbon]
        self._ribbon_glint.apply(work, seconds)
        self._title_glint.apply(work, seconds)

    def render_at(self, frame, seconds):
        import numpy as np

        from ..graphics3d.deform import Transform

        values = _timeline().sample(seconds)
        size = frame.width, frame.height
        if self._camera is None or size != (self._camera.width, self._camera.height):
            self._camera, self._fit = framing(*size)

        sway = math.sin(.48 * seconds)
        portrait = (1 - self._fit) / .14
        bouquet = Transform.from_pose(rotation=Mat3.yaw_pitch(.078 * sway, .023 * sway),
                                     scale=(1 - .055 * portrait, 1 + .11 * portrait, 1), pivot=(0, 2.15, 0))
        work, regions = self._work, self._regions
        eye = np.array((self._camera.eye.x, self._camera.eye.y, self._camera.eye.z), dtype=np.float32)
        work.evaluate(seconds, transform=bouquet, region=regions["greenery"])
        for i, (rig, (origin, size, lean, heading, start)) in enumerate(zip(self._rigs, self._heads)):
            region = regions[i]
            age = seconds - start
            if age <= 0:
                work.positions[region] = (0, 0, 30)
                continue
            grown = smoothstep(min(1.0, age / .82))
            head = Transform.from_pose(translation=origin,
                rotation=Mat3.yaw_pitch(.16 * origin[0] + heading + .038 * math.sin(.69 * seconds + i), lean),
                scale=size * (.135 + .865 * grown))
            self._petals.evaluate(rig, age, bouquet @ head, work, region, eye)
            work.colors[region] = work.source.colors[region] * (.27 + .73 * grown)

        for group in ("paper", "ribbon"):
            spread = values["wrap" if group == "paper" else group]
            pose = Transform.from_pose(scale=(spread, 1, spread), pivot=(0, 1.18, 0))
            work.evaluate(seconds, transform=bouquet @ pose, region=regions[group])
        title = regions["title"]
        show = values["title"]
        if show:
            elevation = .66 - .30 * portrait - .14 * (1 - show) + .025 * math.sin(1.17 * seconds)
            pose = Transform.from_pose(translation=(0, elevation, 1.27),
                rotation=Mat3.yaw_pitch(-.065 + .058 * math.sin(.72 * seconds), -.16 - .08 * portrait),
                scale=self._fit * (.77 + .23 * show))
            work.evaluate(seconds, transform=pose, region=title)
            work.colors[title] = work.source.colors[title] * show
        else:
            work.positions[title] = (0, 0, 30)
            work.colors[title] = 0

        self._accents.update(work, regions, seconds)
        if self._effects:
            self._update_luminous(seconds)
        self._renderer.render(work, self._camera, frame, seconds=seconds)

    def draw(self, frame, elapsed):
        self._time += elapsed
        self.render_at(frame, self._time)
