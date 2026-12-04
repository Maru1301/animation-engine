"""Christmas M8 scene authored on the existing point-cloud renderer."""

import math
from dataclasses import replace
from functools import lru_cache
from time import perf_counter

from ..animation import Animation
from ..graphics3d.ascii import QUALITY, RAMP
from ..graphics3d.math3d import Camera3D, Mat3, Vec3
from ..timeline import Keyframe, Timeline, Track, clip, smoothstep
from .christmas_ascii_text import _design, _stroke, orbit_point, rotation_angle
from .christmas_text import GREETING


ORBIT_RADIUS = 4.13
LETTER_SCALE = (.70, 1.06, .89)
HERO_TIME = 6.30
GROWTH_END = 4.80
PINE_RAMP = " .,:;irvxoXzS2A3hM#@"


@lru_cache(maxsize=1)
def _timeline():
    return Timeline(clip(7.2,
        spread=Track([Keyframe(0, .55, smoothstep), Keyframe(GROWTH_END, 1)]),
        height=Track([Keyframe(0, .72, smoothstep), Keyframe(GROWTH_END, 1)]),
        star=Track([Keyframe(4.28, .32, smoothstep), Keyframe(4.94, 1)]),
        lettering=Track([Keyframe(4.56, .36, smoothstep), Keyframe(5.96, 1)]),
        atmosphere=Track([Keyframe(0, 0, smoothstep), Keyframe(1.15, 1)]),
        lamps=Track([Keyframe(3.25, 0, smoothstep), Keyframe(5.10, 1)]),
    ))


def framing(columns, rows):
    """Keep the tree large in portrait and reserve horizontal orbit margins."""
    aspect = columns / rows
    wide = min(1.0, max(0.0, (aspect - 1.12) / 1.45))
    return (Camera3D(Vec3(0, 4.13 - .37 * (1 - wide), 14.0 + .55 * wide),
                     Vec3(0, 3.10 - .12 * wide, 0), columns, rows,
                     fov=21.5 + 8.5 * wide, pixel_aspect=2),
            .68 + .32 * wide)


@lru_cache(maxsize=1)
def letter_layout():
    """Angular advances include a real word break and a generous apostrophe."""
    from ..graphics3d.raster import MeshBuilder

    shapes = {}
    for char in dict.fromkeys(GREETING.replace(" ", "")):
        width, strokes = _design(char)
        builder = MeshBuilder()
        for stroke in strokes:
            if char == "'":
                stroke_width = .094
            elif char in "ea":
                stroke_width = .074
            else:
                stroke_width = .081
            _stroke(builder, stroke, width, stroke_width)
        shapes[char] = builder.build()
    return tuple((char, shapes[char]) for char in GREETING if char != " ")


def _letter_axes(offset, orbit, fit, growth):
    angle = orbit + offset * fit
    front = max(0.0, math.cos(angle))
    # The lower near arc clears the crown. The far arc passes through the
    # central boughs' view, with occlusion resolved in the same depth pass.
    y = 1.24 + .21 * (1 - front) + .035 * math.sin(angle)
    yaw = angle - .93 * math.sin(angle) * front
    position = orbit_point(angle, y - .16 * (1 - growth), ORBIT_RADIUS)
    # Narrow the portrait orbit laterally so side passes stay inside the frame.
    # Keep foreground distance and rear canopy occlusion through the full turn.
    position = Vec3(position.x * (.25 + .75 * fit), position.y, position.z)
    return position, Mat3.yaw_pitch(yaw, -.13 * front)


def letter_pose(offset, orbit, fit, growth):
    from ..graphics3d.deform import Transform

    position, rotation = _letter_axes(offset, orbit, fit, growth)
    return Transform.from_pose(translation=(position.x, position.y, position.z),
                               rotation=rotation, scale=fit * growth)


@lru_cache(maxsize=12)
def reading_offsets(camera, fit):
    """Pack real extrusion bounds for the central reading pose, on resize."""
    from itertools import product

    outlines = []
    for _, mesh in letter_layout():
        x_scale, y_scale, z_scale = LETTER_SCALE
        coordinates = [(v.x * x_scale, v.y * y_scale, v.z * z_scale) for v in mesh.vertices]
        axes = tuple(map(tuple, zip(*coordinates)))
        outlines.append(tuple(Vec3(*vertex) * fit for vertex in
                              product(*((min(axis), max(axis)) for axis in axes))))
    gap = max(1.05, camera.width * .011)

    def bounds(index, offset):
        position, rotation = _letter_axes(offset, 0, fit, 1)
        projected = [camera.project(position + rotation.apply(vertex))[0] for vertex in outlines[index]]
        return min(projected), max(projected)

    def arrange(left):
        angles = []
        end = left
        for index, (glyph, _) in enumerate(letter_layout()):
            desired = end + (gap * (3.0 if glyph == "X" else 1) if index else 0.0)
            lo, hi = -1.03 / fit, 1.03 / fit
            for _ in range(13):
                middle = (lo + hi) / 2
                if bounds(index, middle)[0] < desired:
                    lo = middle
                else:
                    hi = middle
            angles.append(hi)
            end = bounds(index, hi)[1]
        return tuple(angles), end

    left = camera.width * .12
    for _ in range(6):
        _, right = arrange(left)
        left += (camera.width - right - left) * .53
    return arrange(left)[0]


def _materials(ramp):
    from . import christmas_m4_geometry as ids
    from .christmas_m4 import _materials as authored_palettes

    materials = authored_palettes(RAMP if ramp is None else ramp)
    responses = {
        ids.PINE: dict(ambient=.86, diffuse=1.37, specular=.021),
        ids.NEEDLE: dict(ambient=.96, diffuse=1.33, specular=.014),
        ids.BAUBLE: dict(ambient=.88, diffuse=.96, specular=.31, shininess=24),
        ids.GARLAND: dict(ambient=.90, diffuse=.64, specular=.06),
        ids.STAR: dict(ambient=.96, diffuse=.78, specular=.24, shininess=24, emission=(.27, .138, .017)),
        ids.PAPER: dict(ambient=1.17, diffuse=.87, specular=.035),
        ids.RIBBON: dict(ambient=.82, diffuse=.91, specular=.41, shininess=23),
        ids.FACE: dict(ambient=.84, diffuse=.82, specular=.11, emission=(.093, .056, .012)),
        ids.BEVEL: dict(ambient=.83, diffuse=.94, specular=.34, shininess=27, emission=(.075, .043, .009)),
        ids.SIDE: dict(ambient=.78, diffuse=.84, tint=(.73, .58, .45)),
        ids.GROUND: dict(ambient=.56, diffuse=.37),
        ids.SNOW: dict(ambient=1.52),
        ids.SPARK: dict(ambient=2.94),
        ids.BULB: dict(ambient=2.88),
    }
    for index, params in responses.items():
        materials[index] = replace(materials[index], **params)
    if ramp is None:
        materials[ids.PINE] = replace(materials[ids.PINE], glyphs=PINE_RAMP)
    return materials


@lru_cache(maxsize=8)
def _stage(seed, quality):
    import numpy as np

    from ..graphics3d.deform import PointWorkspace, Transform
    from .christmas_m4_geometry import DENSITY, STAR, _ground, _mesh, _presents, _text_material, cloud, linear_rgb
    from .christmas_m8_geometry import canopy_geometry
    from .christmas_tree import GIFTS, _star

    _, spacing, count = DENSITY[quality]
    tree, decorations, bulbs = canopy_geometry(seed, quality)
    gift_inks = (((200, 29, 57), (252, 202, 96)), ((34, 115, 151), (230, 219, 168)),
                 ((172, 40, 110), (252, 184, 70)), ((207, 37, 49), (250, 184, 74)),
                 ((34, 130, 96), (244, 182, 87)), ((94, 60, 155), (249, 205, 108)))
    gifts = tuple(replace(gift, paper=replace(gift.paper, color=paper), ribbon=replace(gift.ribbon, color=ribbon))
                  for gift, (paper, ribbon) in zip(GIFTS, gift_inks))
    stage = [("canopy", tree), ("decorations", decorations),
             ("gifts", _presents(spacing * 1.08, gifts))]
    ground = _ground(seed, count)
    haze = np.clip((ground.positions[:, 2] + 9) / 5, 0, 1)
    stage.append(("ground", cloud(ground.positions, ground.normals, ground.colors * haze[:, None],
                                  ground.material_ids)))
    crown = _mesh(_star(), spacing * .83, linear_rgb((255, 191, 64)), STAR)
    star_reveal = 4.32 + .21 * np.linalg.norm(crown.positions[:, :2], axis=1)
    stage.append(("star", cloud(crown.positions, crown.normals, crown.colors, STAR,
                                reveal=star_reveal)))
    letters = {}
    for index, (char, mesh) in enumerate(letter_layout()):
        if char not in letters:
            points = _mesh(mesh, spacing * .76, linear_rgb((255, 202, 83)), _text_material)
            scaled = PointWorkspace(points).evaluate(0, transform=Transform.from_pose(
                scale=LETTER_SCALE))
            letters[char] = cloud(scaled.positions, scaled.normals, points.colors, points.material_ids)
        glyph = letters[char]
        # Each stroke fades in bottom-up from a short staggered entrance.
        reveal = 4.68 + index * .039 + .28 * np.clip((glyph.positions[:, 1] + .26) / 1.45, 0, 1)
        stage.append((index, cloud(glyph.positions, glyph.normals, glyph.colors,
                                   glyph.material_ids, reveal=reveal)))
    return tuple(stage), bulbs


def burst_age(seconds, shift):
    """A short attention accent, recurring after the wide foreground reading arc."""
    return (seconds - 7.68 - shift) % 9.25


class _Accents:
    def __init__(self, seed, bulbs):
        import numpy as np

        from .christmas_effects import ParticleSystem
        from .christmas_m4_geometry import linear_rgb, xyz

        bank = ParticleSystem(seed + 71)
        self.flakes = np.array([(f.x, f.z, f.phase, f.speed, f.drift) for f in bank.snow[:44]])
        self.snow = linear_rgb((132, 175, 215))
        self.sparks = bank.sparks[:17]
        self.burst = bank.burst[:11]
        self.shift = (seed % 13) * .031
        self.colors = {spark.color: linear_rgb(spark.color) for spark in self.sparks}
        self.burst_color = linear_rgb((255, 185, 68))
        self.bulbs = np.array([xyz(b.position) for b in bulbs])
        self.bulb_color = linear_rgb([b.color for b in bulbs])
        self.phase = np.array([b.phase for b in bulbs])
        self.speed = np.array([b.speed for b in bulbs])

    def slots(self):
        import numpy as np

        from .christmas_m4_geometry import BULB, SNOW, SPARK, cloud

        return tuple((name, cloud(np.zeros((count, 3)), (0, 1, 0), (0, 0, 0), ink))
                     for name, count, ink in (("snow", len(self.flakes), SNOW),
                         ("spark", 3 * (len(self.sparks) + len(self.burst)), SPARK),
                         ("bulb", len(self.bulbs), BULB)))

    def update(self, work, regions, t, tree, atmosphere, lamps):
        import numpy as np

        x, z, phase, rate, wind = self.flakes.T
        y = 7.0 - (t * rate + phase) % 7.6
        gain = atmosphere * np.clip(np.minimum(y * 2, 7.0 - y), 0, .54)
        snow = work.positions[regions["snow"]]
        snow[:, 0] = x + .28 * np.sin(t * wind + phase)
        snow[:, 1] = y
        snow[:, 2] = np.where(gain > .07, z, 30)
        work.colors[regions["snow"]] = self.snow * gain[:, None]

        lamp = regions["bulb"]
        work.positions[lamp] = self.bulbs @ tree.basis.T + tree.offset
        shimmer = .24 + .68 * (.5 + .5 * np.sin(t * self.speed + self.phase)) ** 2
        work.colors[lamp] = self.bulb_color * (lamps * shimmer)[:, None]
        if lamps == 0:
            work.positions[lamp, 2] = 30

        spark = regions["spark"]
        work.positions[spark] = (0, 0, 30)
        if t < 4.25:
            return
        opening = min(1.0, (t - 4.25) / .94)
        phase = burst_age(t, self.shift)
        index = spark.start
        for family, burst in ((self.sparks, False), (self.burst, True)):
            for item in family:
                age = phase - item.phase if burst else (t + item.phase) % item.interval
                if not 0 < age < item.life:
                    continue
                for step in (2, 1, 0):
                    trail = age - .065 * step
                    if trail < 0:
                        continue
                    gain = opening * math.sin(math.pi * trail / item.life) ** 2 * (1 - step * .35)
                    if gain < .10:
                        continue
                    height = (2.0 if burst else .18) + (.85 * item.height if not burst else item.height)
                    y = height + trail * (.94 if burst else .53)
                    radius = 2.73 - .32 * y + trail * (.52 if burst else .14)
                    angle = item.angle + (.92 if burst else 0) + 1.36 * trail
                    work.positions[index] = (radius * math.cos(angle), y, radius * math.sin(angle))
                    work.colors[index] = (self.burst_color if burst else self.colors[item.color]) * gain
                    index += 1


class ChristmasSceneM8(Animation):
    """An open-branched pine with a low orbital greeting and warm accents."""

    def __init__(self, *, quality="high", ramp=None, tree_speed=6.4, greeting_speed=20.0,
                 tree_direction="left", greeting_direction="left", fps=30, adaptive=True, seed=2705,
                 brightness="radiant", effects="magical", finite_flares=False):
        from ..graphics3d.points import PointLighting, PointRenderer
        from .m8_vibrancy import LIGHTING, christmas_palette
        from .sparkle_effects import sparkle_materials

        self.quality, self.seed = quality, seed
        self.tree_speed, self.tree_direction = tree_speed, tree_direction
        self.greeting_speed, self.greeting_direction = greeting_speed, greeting_direction
        self.adaptive, self._budget = adaptive, 1 / fps
        self._slow, self._time = 0, 0.0
        self._camera = None
        self._effects = effects
        self._finite_flares = finite_flares
        materials = _materials(ramp)
        christmas_palette(materials, brightness)
        self._effect_material = len(materials)
        if effects:
            materials.extend(sparkle_materials())
        ambient, directional = LIGHTING["christmas"][brightness]
        self._renderer = PointRenderer(materials, background=(3, 6, 9),
            lighting=PointLighting(ambient=ambient, directional=directional, to_light=(-.66, .64, .40)))
        self._load()

    def _load(self):
        import numpy as np

        from ..graphics3d.deform import assemble_point_groups
        from .christmas_m4_geometry import GARLAND
        from .m8_vibrancy import luminous_field, sweep
        from .sparkle_effects import PROFILES, Timing

        stage, bulbs = _stage(self.seed, self.quality)
        self._accents = _Accents(self.seed, bulbs)
        groups = (*stage, *self._accents.slots())
        if self._effects:
            profile = PROFILES[self._effects]
            self._anchors = np.linspace(0, len(bulbs) - 1, min(len(bulbs), profile.twinkles // 2), dtype=int)
            self._sparkles = luminous_field("christmas", self._effects, self.seed, len(self._anchors),
                                             finite_flares=self._finite_flares)
            groups += (("luminous", self._sparkles.cloud(self._effect_material)),)
        self._work, self._regions = assemble_point_groups(groups)
        self._work.colors = self._work.colors.copy()
        self._loaded_quality = self.quality
        self._garland = np.flatnonzero(self._work.material_ids == GARLAND)
        if self._effects:
            regions = self._regions
            self._sweeps = tuple(
                sweep(self._work, regions[index], Timing(5.48 + .074 * index, .79, 6.19),
                      .62 * profile.gain, width=.40)
                for index in range(len(letter_layout()))
            )

    def _update_luminous(self, seconds):
        work, regions = self._work, self._regions
        bulbs = work.positions[regions["bulb"]][self._anchors]
        self._sparkles.write(work, regions["luminous"], seconds, self._camera, bulbs)
        for glint in self._sweeps:
            work.colors[glint.indices] = work.source.colors[glint.indices]
            glint.apply(work, seconds)

    def render_at(self, target, seconds):
        from ..graphics3d.deform import Transform

        values = _timeline().sample(seconds)
        if self._loaded_quality != self.quality:
            self._load()
        size = target.width, target.height
        if self._camera is None or size != (self._camera.width, self._camera.height):
            self._camera, self._fit = framing(*size)
            self._orbit_angles = reading_offsets(self._camera, self._fit)

        yaw = rotation_angle(seconds, self.tree_speed, self.tree_direction)
        orbit = rotation_angle(seconds - HERO_TIME, self.greeting_speed, self.greeting_direction)
        spread = values["spread"]
        tree = Transform.from_pose(rotation=Mat3.yaw_pitch(yaw),
                                   scale=(spread, values["height"], spread))
        work, region = self._work, self._regions
        work.evaluate(seconds, transform=tree, region=region["canopy"])
        work.evaluate(seconds, transform=tree, region=region["decorations"])
        if seconds >= 4.32:
            star = Transform.from_pose(translation=(0, 5.94, 0),
                rotation=Mat3.yaw_pitch(.19 * math.sin(seconds * .59)), scale=.94 * values["star"])
            work.evaluate(seconds, transform=star, region=region["star"])
        if seconds >= 4.68:
            for index, offset in enumerate(self._orbit_angles):
                pose = letter_pose(offset, orbit, self._fit, values["lettering"])
                work.evaluate(seconds, transform=pose, region=region[index])
        work.colors[self._garland] = work.source.colors[self._garland] * (
            .74 + .21 * (.5 + .5 * math.sin(.84 * seconds)))
        self._accents.update(work, region, seconds, tree, values["atmosphere"], values["lamps"])
        if self._effects:
            self._update_luminous(seconds)
        self._renderer.render(work, self._camera, target, seconds=seconds)

    def draw(self, frame, elapsed):
        self._time += elapsed
        start = perf_counter()
        self.render_at(frame, self._time)
        if self.adaptive:
            slow = perf_counter() - start > self._budget * .88
            self._slow = max(0, self._slow + (1 if slow else -2))
            qualities = tuple(QUALITY)
            if self._slow >= 20 and self.quality != qualities[0]:
                self.quality = qualities[qualities.index(self.quality) - 1]
                self._slow = 0
