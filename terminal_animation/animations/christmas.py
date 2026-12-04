"""A layered Christmas scene, with animated light and accumulating snowfall."""

import math
import random
from dataclasses import dataclass

from ..animation import Animation
from ..colors import RGB
from ..framebuffer import Framebuffer
from .snow import Snowfall

_GREETING = "Merry X'mas"
_LIGHTS: tuple[RGB, ...] = (
    (255, 71, 104), (121, 210, 255), (255, 210, 86),
    (221, 126, 255), (115, 255, 182),
)
_WRAPPING: tuple[RGB, ...] = ((191, 51, 82), (46, 134, 216), (143, 68, 181))
_STAR: RGB = (255, 210, 88)
_DECORATION_SEED = 1201


def _intensity(color: RGB, level: float) -> RGB:
    r, g, b = color
    return round(r * level), round(g * level), round(b * level)


@dataclass(frozen=True)
class Light:
    x: int
    y: int
    color: RGB
    phase: float
    rate: float


class ChristmasScene(Animation):
    def __init__(self, *, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self._size = (0, 0)
        self._time = 0.0
        self._snowbank: list[float] = []

    def _layout(self, width: int, height: int) -> None:
        self._size = width, height
        scene_height = min(height, max(8, width * 3 // 4 + 5))
        top = (height - scene_height) // 2
        self._center = (width - 1) // 2
        self._greeting_y = max(0, top + scene_height - 2)
        self._ground_y = self._greeting_y - 1
        self._star_y = top + (2 if scene_height >= 14 else 0)
        crown_y = self._star_y + (2 if scene_height >= 12 else 1)
        trunk_height = 2 if scene_height >= 16 else 1
        base_y = self._ground_y - trunk_height
        self._snowfall = Snowfall(self._rng, width, max(0, self._ground_y))
        self._snow_limit = min(3.0, 0.75 + scene_height / 12)
        previous_snow = self._snowbank
        if previous_snow:
            self._snowbank = [
                min(self._snow_limit, previous_snow[x * len(previous_snow) // width])
                for x in range(width)
            ]
        else:
            self._snowbank = [0.0] * width
        self._firs: dict[tuple[int, int], tuple[str, RGB]] = {}
        self._lights: list[Light] = []
        self._presents: list[tuple[int, int, str, RGB]] = []

        decor = random.Random(_DECORATION_SEED)
        self._sky = [
            (decor.randrange(width), decor.randrange(max(1, self._ground_y)),
             "*" if i % 11 == 0 else ".", (54, 78, 128) if i % 11 == 0 else (34, 53, 91))
            for i in range(width * max(0, self._ground_y) // 49)
        ]
        if crown_y > base_y:
            return

        foliage_height = base_y - crown_y + 1
        half = min((width - 1) // 2, max(1, round(foliage_height * 1.12)))
        for tier in range(3):
            start = crown_y + round((foliage_height - 1) * tier * 0.30)
            end = min(base_y, crown_y + round((foliage_height - 1) * (0.48 + tier * 0.26)))
            radius = round(half * (0.51 + tier * 0.245))
            for y in range(start, end + 1):
                spread = round(radius * (y - start + 1) / (end - start + 1))
                for dx in range(-spread, spread + 1):
                    if spread and abs(dx) == spread:
                        glyph = "/" if dx < 0 else "\\"
                    elif y == end:
                        glyph = decor.choice("vv^")
                    else:
                        glyph = decor.choice("^:;*.,")
                    # Brighter branch tips face the star on the upper left.
                    shade = max(0, min(1, 0.71 - 0.26 * dx / max(1, spread)
                                       - 0.18 * tier + 0.24 * decor.random()))
                    color = (12 + round(24 * shade), 73 + round(104 * shade),
                             54 + round(50 * shade))
                    self._firs[self._center + dx, y] = glyph, color

        for y in range(base_y + 1, self._ground_y + 1):
            trunk_half = min((width - 1) // 2, int(scene_height >= 15))
            for dx in range(-trunk_half, trunk_half + 1):
                self._firs[self._center + dx, y] = ("|", (125, 74, 48))

        for (x, y), (glyph, _) in self._firs.items():
            if glyph not in "/\\|" and decor.random() < 0.14:
                self._lights.append(Light(
                    x, y, decor.choice(_LIGHTS), decor.uniform(0, math.tau),
                    decor.uniform(1.2, 3.5),
                ))
        self._layout_presents(width, scene_height, half)

    def _layout_presents(self, width: int, scene_height: int, half: int) -> None:
        if width < 7 or scene_height < 8:
            return
        gap = min(max(2, half // 4), max(2, (width - 1) // 5))
        gift_width = 5 if width >= 18 and scene_height >= 12 else 3
        gifts = ((-gap - gift_width + 1, 2), (gap, 2))
        if width >= 28 and scene_height >= 15:
            gifts += ((gap + gift_width + 1, 3),)
        for index, (offset, gift_height) in enumerate(gifts):
            color = _WRAPPING[index]
            for row in range(gift_height):
                y = self._ground_y - gift_height + 1 + row
                for column in range(gift_width):
                    x = self._center + offset + column
                    glyph = "+" if row in (0, gift_height - 1) else ":"
                    cell_color = _intensity(color, 1.0 if row == 0 else 0.78)
                    if column == gift_width // 2:
                        glyph = "*" if row == 0 else "|"
                        cell_color = (255, 210, 141)
                    self._presents.append((x, y, glyph, cell_color))

    def _draw_background(self, frame: Framebuffer) -> None:
        for x, y, glyph, color in self._sky:
            frame.put(x, y, glyph, color)
        if self._ground_y < 0:
            return
        for x, depth in enumerate(self._snowbank):
            frame.put(x, self._ground_y, "_" if depth >= 0.25 else ".", (84, 133, 179))
            for row in range(math.ceil(depth)):
                fullness = min(1.0, depth - row)
                glyph = "_" if fullness >= 0.55 else "."
                frame.put(x, self._ground_y - row, glyph,
                          _intensity((179, 219, 250), 0.50 + 0.50 * fullness))

    def _draw_flakes(self, frame: Framebuffer, *, foreground: bool) -> None:
        for flake in self._snowfall.flakes:
            if flake.foreground != foreground:
                continue
            x, y = int(flake.x), math.floor(flake.y)
            if y >= self._ground_y - int(self._snowbank[x]):
                continue
            if foreground:
                if (x, y) == (self._center, self._star_y):
                    continue
                glyph, color = ("*", (199, 226, 255)) if flake.speed > 7 else ("+", (141, 185, 228))
            else:
                glyph, color = ".", (75, 112, 159)
            frame.put(x, y, glyph, color)

    def _draw_decorations(self, frame: Framebuffer) -> None:
        for light in self._lights:
            wave = 0.5 + 0.5 * math.sin(light.phase + self._time * light.rate)
            level = 0.32 + 0.68 * wave ** 1.7
            frame.put(light.x, light.y, "o", _intensity(light.color, level))

        if self._star_y < self._greeting_y:
            level = 0.84 + 0.16 * math.sin(self._time * 2.2)
            if self._star_y > 0 and self._star_y + 1 < self._ground_y and frame.width >= 9:
                for dy, rays in ((-1, "\\|/"), (0, "- -"), (1, "/|\\")):
                    for dx, glyph in enumerate(rays, start=-1):
                        if glyph != " ":
                            frame.put(self._center + dx, self._star_y + dy, glyph,
                                      _intensity(_STAR, level * 0.72))
            frame.put(self._center, self._star_y, "*", (255, round(209 + 39 * level), 135))

        for x, y, glyph, color in self._presents:
            frame.put(x, y, glyph, color)

    def _draw_greeting(self, frame: Framebuffer) -> None:
        start = (frame.width - len(_GREETING)) // 2
        for index, glyph in enumerate(_GREETING):
            crest = (0.5 + 0.5 * math.sin(index * 0.62 - self._time * 2.7)) ** 2
            color = (round(197 + 58 * crest), round(119 + 102 * crest), round(32 + 97 * crest))
            frame.put(start + index, self._greeting_y, glyph, color)

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        if self._size != (frame.width, frame.height):
            self._layout(frame.width, frame.height)
        self._time += elapsed
        for column in self._snowfall.advance(elapsed):
            self._snowbank[column] = min(self._snow_limit, self._snowbank[column] + 0.32)

        self._draw_background(frame)
        self._draw_flakes(frame, foreground=False)
        for (x, y), (glyph, color) in self._firs.items():
            frame.put(x, y, glyph, color)
        self._draw_decorations(frame)
        self._draw_flakes(frame, foreground=True)
        self._draw_greeting(frame)
