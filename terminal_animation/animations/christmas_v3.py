"""High-definition ASCII presentation of the rotating Christmas scene."""

import math
from time import perf_counter

from ..animation import Animation
from ..framebuffer import Framebuffer
from ..graphics3d.ascii import AsciiPresenter, AsciiSamples, BACKGROUND, QUALITY, RAMP, np
from ..graphics3d.ascii_raster import AsciiRasterizer
from ..graphics3d.math3d import Camera3D, Mat3, Vec3
from .christmas_ascii_text import AsciiGreeting, rotation_angle
from .christmas_ascii_tree import AsciiTree
from .christmas_effects import ParticleSystem
from .christmas_tree import STAR_POSITION, ProceduralTreeGenerator, pine_radius
from .christmas_v2 import _environment

EYE = Vec3(0, 3.50, 15.60)
TARGET = Vec3(0, 2.94, 0)
FOV = 27.1
_PRESETS = tuple(QUALITY)


class AsciiAtmosphere:
    def __init__(self, seed: int) -> None:
        self.particles = ParticleSystem(seed)
        self.marks: dict[tuple[int, int], tuple[float, str, tuple[int, int, int]]] = {}

    def _mark(self, renderer, sx, sy, point, glyph, color, strength, *, flare=False, bias=0.02):
        projected = renderer.camera.project(point)
        if projected is None or strength < 0.08:
            return
        x, y, z = projected
        frame = renderer.frame
        px, py = math.floor(x), math.floor(y)
        if not (0 <= px < frame.width and 0 <= py < frame.height):
            return
        if not frame.depth.visible(py * frame.width + px, z, bias=bias):
            return
        cell = px // sx, py // sy
        shade = tuple(min(255, int(channel * strength)) for channel in color)
        self._place(cell, strength, glyph, shade)
        if flare:
            faint = tuple(channel * 3 // 7 for channel in shade)
            for ox, oy, shape in ((0,-1,"|"),(-1,0,"-"),(1,0,"-"),(0,1,"|")):
                self._place((cell[0] + ox, cell[1] + oy), strength * 0.43, shape, faint)

    def _place(self, cell, strength, glyph, color):
        previous = self.marks.get(cell)
        if previous is None or previous[0] < strength:
            self.marks[cell] = strength, glyph, color

    def draw(self, renderer, target, sx, sy, tree, yaw, seconds):
        self.marks.clear()
        rotation = Mat3.yaw_pitch(yaw)
        for bulb in tree.bulbs:
            phase = (seconds % (math.tau / bulb.speed)) * bulb.speed
            strength = 0.29 + 0.69 * (0.5 + 0.5 * math.sin(phase + bulb.phase)) ** 2.5
            self._mark(renderer, sx, sy, rotation.apply(bulb.position),
                       "+" if strength > 0.72 else ".", bulb.color, strength, bias=0.038)

        for flake in self.particles.snow:
            y = 7.5 - (seconds * flake.speed + flake.phase) % 8
            x = flake.x + 0.38 * math.sin(seconds * flake.drift + flake.phase)
            z = flake.z
            depth = renderer.camera.eye.z - z
            fade = max(0, min(1, y * 3, 7.5 - y))
            self._mark(renderer, sx, sy, Vec3(x, y, z),
                       "+" if depth < 9 and fade > 0.74 else ".",
                       (157, 185, 226), fade * min(0.62, 5.2 / depth))

        for spark in self.particles.sparks:
            age = (seconds + spark.phase) % spark.interval
            if age < spark.life:
                self._spark(renderer, sx, sy, spark, age, spark.angle, spark.height, False)
        phase = (seconds + 5) % 8.2
        for i, spark in enumerate(self.particles.burst):
            age = phase - spark.phase
            if 0 < age < spark.life:
                angle = 1.15 + spark.angle
                self._spark(renderer, sx, sy, spark, age, angle, 2.2 + spark.height, i % 5 == 0)

        self._mark(renderer, sx, sy, STAR_POSITION + Vec3(0,0,0.16), "*",
                   (255, 231, 149), 0.91, flare=True, bias=0.10)
        for (x, y), (_, glyph, color) in self.marks.items():
            target.put(x, y, glyph, color, background=BACKGROUND)

    def _spark(self, renderer, sx, sy, spark, age, angle, base_y, flare):
        strength = math.sin(age * math.pi / spark.life) ** 1.8
        for trail in (2, 1, 0):
            t = age - trail * 0.075
            if t < 0:
                continue
            y = base_y + t * 0.87
            radius = pine_radius(y) + 0.32 + (0.36 * t if flare else 0.055)
            theta = angle + t * 1.13
            point = Vec3(radius * math.cos(theta), y, radius * math.sin(theta))
            glyph = "*" if not trail and strength > 0.75 else "+" if not trail and strength > 0.44 else "."
            self._mark(renderer, sx, sy, point, glyph, spark.color,
                       strength * (1 - trail * 0.28), flare=flare and not trail and strength > 0.69)


class ChristmasSceneV3(Animation):
    tree_factory = ProceduralTreeGenerator
    greeting_factory = AsciiGreeting

    def __init__(self, *, quality: str = "high", ramp: str = RAMP,
                 tree_speed: float = 6.4, greeting_speed: float = 20.0,
                 tree_direction: str = "left", greeting_direction: str = "left",
                 fps: int = 30, adaptive: bool = True, seed: int = 2705) -> None:
        self.requested_quality = _PRESETS.index(quality)
        self.quality_level = self.requested_quality
        self.presenter = AsciiPresenter(ramp)
        self.tree = AsciiTree(self.tree_factory(seed))
        self.greeting = self.greeting_factory()
        self.atmosphere = AsciiAtmosphere(seed + 71)
        self.tree_speed, self.greeting_speed = tree_speed, greeting_speed
        self.tree_direction, self.greeting_direction = tree_direction, greeting_direction
        self.adaptive = adaptive
        self._budget = 1 / fps
        self._over_budget = 0
        self._size = None
        self._ground_size = None
        self.time = 0.0

    @property
    def quality(self) -> str:
        return _PRESETS[self.quality_level]

    def _layout(self, width, rows):
        sx, sy = QUALITY[self.quality]
        self._layout_key = (width, rows, sx, sy)
        if self._ground_size != (width, rows):
            cell_camera = Camera3D(EYE, TARGET, width, rows, fov=FOV, pixel_aspect=2)
            self._ground = AsciiSamples(width, rows)
            _environment(self._ground, cell_camera)
            self._ground_size = width, rows
        environment = self._ground
        self._base = AsciiSamples(width * sx, rows * sy)
        self._frame = AsciiSamples(width * sx, rows * sy)
        if np is not None:
            for small, big in ((environment.pixels, self._base.pixels),
                               (environment.depth.values, self._base.depth.values)):
                big[:] = np.repeat(np.repeat(small.reshape(rows,width), sy, axis=0), sx, axis=1).ravel()
        else:
            for y in range(rows):
                start = y * width
                for small, big in ((environment.pixels, self._base.pixels),
                                   (environment.depth.values, self._base.depth.values)):
                    run = [value for value in small[start:start+width] for _ in range(sx)]
                    for dy in range(sy):
                        index = (y * sy + dy) * width * sx
                        big[index:index + len(run)] = run
        camera = Camera3D(EYE, TARGET, width*sx, rows*sy, fov=FOV, pixel_aspect=2*sx/sy)
        backdrop = AsciiRasterizer(self._base, camera)
        AsciiTree.gifts(backdrop)
        backdrop.finish()
        self._renderer = AsciiRasterizer(self._frame, camera)

    def _draw_subjects(self, yaw: float, orbit: float) -> None:
        self.tree.draw(self._renderer, yaw, self.quality_level + 1)
        self.greeting.draw(self._renderer, orbit)

    def render_at(self, terminal: Framebuffer, seconds: float) -> None:
        width, rows = terminal.width, terminal.height
        if self._size != (width, rows):
            self._size = width, rows
            self.quality_level = min(self.requested_quality, 1) if np is None and self.adaptive else self.requested_quality
            self._layout_key = None
        sx, sy = QUALITY[self.quality]
        if self._layout_key != (width, rows, sx, sy):
            self._layout(width, rows)
        self._frame.restore(self._base)
        yaw = rotation_angle(seconds, self.tree_speed, self.tree_direction)
        orbit = rotation_angle(seconds, self.greeting_speed, self.greeting_direction)
        self._draw_subjects(yaw, orbit)
        self._renderer.finish()
        self.presenter.present(self._frame, terminal, sx, sy, backdrop=self._base)
        self.atmosphere.draw(self._renderer, terminal, sx, sy, self.tree.tree, yaw, seconds)

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self.time += elapsed
        start = perf_counter()
        self.render_at(frame, self.time)
        slow = perf_counter() - start > self._budget * 0.90 or elapsed > self._budget * 1.26
        self._over_budget = max(0, self._over_budget + (1 if slow else -2))
        if self.adaptive and self._over_budget >= 24 and self.quality_level > 0:
            self.quality_level -= 1
            self._over_budget = 0
