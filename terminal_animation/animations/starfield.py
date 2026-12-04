"""A perspective starfield with short motion trails."""

import random
from dataclasses import dataclass

from ..animation import Animation
from ..framebuffer import Framebuffer
from .geometry import line, project

_NEAR = 0.75
_FAR = 9.0


@dataclass
class Star:
    x: float
    y: float
    depth: float
    speed: float


class Starfield(Animation):
    def __init__(self) -> None:
        self._random = random.Random()
        self._stars: list[Star] = []

    def _star(self, x_limit: float, y_limit: float, *, initial: bool = False) -> Star:
        return Star(
            self._random.uniform(-x_limit, x_limit),
            self._random.uniform(-y_limit, y_limit),
            self._random.uniform(_NEAR, _FAR) if initial else _FAR,
            self._random.uniform(1.8, 4.4),
        )

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        width, height = frame.width, frame.height
        count = max(1, min(360, width * height // 30))
        scale = min(width / 2, height) * 0.65
        x_limit = width * _FAR / (4 * scale)
        y_limit = height * _FAR / (2 * scale)
        del self._stars[count:]
        self._stars.extend(
            self._star(x_limit, y_limit, initial=True) for _ in range(count - len(self._stars))
        )

        visible = []
        for index, star in enumerate(self._stars):
            star.depth -= star.speed * elapsed
            if star.depth > _NEAR:
                head = project((star.x, star.y, star.depth), width, height, scale)
                if 0 <= head[0] < width and 0 <= head[1] < height:
                    visible.append((star, head))
                    continue
            self._stars[index] = self._star(x_limit, y_limit)

        for star, head in sorted(visible, key=lambda item: -item[0].depth):
            tail_depth = min(_FAR, star.depth + star.speed * 0.09)
            tail = project((star.x, star.y, tail_depth), width, height, scale)
            for x, y in line(tail, head):
                frame.put(x, y, ".", (57, 81, 126))
            if star.depth < 3:
                frame.put(*head, "*", (229, 244, 255))
            elif star.depth < 6:
                frame.put(*head, "+", (157, 196, 242))
            else:
                frame.put(*head, ".", (112, 145, 197))
