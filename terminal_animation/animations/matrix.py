"""Matrix-style digital rain using printable ASCII characters."""

import math
import random
from dataclasses import dataclass

from ..animation import Animation
from ..framebuffer import Framebuffer

_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*+:."
_GREENS = (
    (164, 255, 179), (53, 238, 95), (23, 201, 68),
    (11, 159, 47), (8, 114, 34), (8, 70, 23),
)


@dataclass
class Drop:
    head: float
    speed: float
    glyphs: list[str]


class MatrixRain(Animation):
    def __init__(self) -> None:
        self._random = random.Random()
        self._drops: dict[int, Drop] = {}

    def _drop(self, height: int, *, initial: bool = False) -> Drop:
        length = self._random.randint(max(3, height // 5), max(3, height * 3 // 4))
        start = self._random.uniform(-length, height if initial else 0)
        return Drop(start, self._random.uniform(9, 23), self._random.choices(_ALPHABET, k=length))

    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        self._drops = {x: drop for x, drop in self._drops.items() if x < frame.width}
        for x in range(0, frame.width, 2):
            drop = self._drops.get(x)
            if drop is None:
                drop = self._drop(frame.height, initial=True)
                self._drops[x] = drop

            previous_row = math.floor(drop.head)
            drop.head += drop.speed * elapsed
            head_row = math.floor(drop.head)
            length = len(drop.glyphs)
            if head_row - length >= frame.height:
                self._drops[x] = self._drop(frame.height)
                continue
            for row in range(previous_row + 1, head_row + 1):
                drop.glyphs[row % length] = self._random.choice(_ALPHABET)
            for offset in range(max(0, head_row - frame.height + 1), min(length, head_row + 1)):
                shade = min(len(_GREENS) - 1, (offset * len(_GREENS) + length - 1) // length)
                row = head_row - offset
                frame.put(x, row, drop.glyphs[row % length], _GREENS[shade])
