"""Resolve shaded, depth-tested samples to independent ASCII terminal glyphs."""

from functools import lru_cache
from math import inf
from pathlib import Path

from ..framebuffer import Framebuffer
from ..renderer import encode_frame
from .frame import ColorFramebuffer, channels

try:
    import numpy as np
except ImportError:
    np = None

RAMP = " .,:;irsXA253hMHGS#9B&@"
BACKGROUND = (3, 5, 8)
GROUND = 1
PINE_VERTICAL, PINE_UP, PINE_FLAT, PINE_DOWN, PINE_TIP = range(10, 15)
PINE_STROKES = "|/-\\^"
GARLAND, BAUBLE, GIFT, STAR = range(20, 24)
TEXT_FACE, TEXT_BEVEL, TEXT_SIDE = range(30, 33)

QUALITY = {"low": (1, 1), "medium": (1, 2), "high": (2, 4), "ultra": (3, 6)}
_PALETTES = {
    GARLAND: " .,:=+x*%",
    BAUBLE: " .,:;oxO0@",
    GIFT: " .,:;+-=X#",
    STAR: " .:+x*#@",
    TEXT_FACE: " .:;=+xXH#@",
    TEXT_BEVEL: " .:+*#%@",
    TEXT_SIDE: " .,:;irsxz",
}


def density_character(value: float, ramp: str = RAMP) -> str:
    """Index a ramp ordered from least to most ink."""
    return ramp[min(len(ramp) - 1, max(0, int(value * len(ramp))))]


def validate_ramp(ramp: str) -> str:
    if len(ramp) < 2 or any(not " " <= char <= "~" for char in ramp) or not ramp.strip():
        raise ValueError("The ASCII ramp must contain at least two printable characters and visible ink")
    return ramp


class AsciiSamples(ColorFramebuffer):
    """The shared color/depth interface with optional contiguous NumPy storage."""

    def __init__(self, width: int, height: int) -> None:
        if np is None:
            super().__init__(width, height)
        else:
            # The triangle and sphere rasterizers still use the usual framebuffer
            # interface, including its shared surface IDs and depth tests.
            super().__init__(1, 1)
            self.width, self.height = width, height
            self.pixels = np.zeros(width * height, dtype=np.int32)
            self.depth.values = np.full(width * height, np.inf, dtype=np.float32)
            self.surfaces = np.zeros(width * height, dtype=np.uint8)


@lru_cache(maxsize=20000)
def _ink(tag: int, color: int, coverage_step: int, ramp: str) -> tuple[str, tuple[int, int, int]]:
    r, g, b = channels(color)
    light = (r * 0.30 + g * 0.56 + b * 0.14) / 255
    coverage = coverage_step / 8
    signal = (0.21 + 0.86 * light ** 0.50) * (0.43 + 0.57 * coverage)
    if PINE_VERTICAL <= tag <= PINE_TIP:
        glyph = density_character(signal, ramp)
        if 0.17 < light < 0.58 and (coverage < 0.64 or ((g + b) // 8) % 5 == 1):
            glyph = PINE_STROKES[tag - PINE_VERTICAL]
        # Boost chroma and retain visible ink in deep evergreen shadow.
        gain = 1.30 + 0.14 * coverage
        fg = (min(255, 7 + int(r * gain)), min(255, 20 + int(g * gain)),
              min(255, 12 + int(b * gain)))
        return glyph if glyph != " " else ".", fg

    palette = _PALETTES.get(tag, ramp)
    if tag == TEXT_FACE:
        signal = max(signal, 0.54 * coverage + 0.20)
    if tag == TEXT_SIDE:
        signal *= 0.78
    glyph = density_character(signal, palette)
    gold = tag in (TEXT_FACE, TEXT_BEVEL, TEXT_SIDE, STAR)
    gain = 1.36 if gold else 1.44
    fg = tuple(min(255, int(channel * gain + (13 if gold else 7))) for channel in (r, g, b))
    return glyph if glyph != " " else ".", fg


class AsciiPresenter:
    def __init__(self, ramp: str = RAMP) -> None:
        self.ramp = validate_ramp(ramp)
        self._layout = None

    def _backdrop(self, ambient: AsciiSamples, target: Framebuffer, sx: int, sy: int) -> None:
        key = target.width, target.height, sx, sy, ambient
        if self._layout != key:
            self._layout = key
            ink = []
            for y in range(target.height):
                for x in range(target.width):
                    h = ((x + 11) * 73856093 ^ (y + 17) * 19349663) & 0xffff
                    i = (y * sy + sy // 2) * ambient.width + x * sx + sx // 2
                    r, g, b = channels(int(ambient.pixels[i]))
                    if h < 14500 and b >= 48 and ambient.depth.values[i] != inf:
                        glyph = "," if h % 13 == 0 else ":" if h % 29 == 0 else "."
                        ink.append((x, y, glyph, (r * 3 // 5, g * 3 // 5, b * 2 // 3)))
                    elif 33000 <= h < 33340 and y * 5 < target.height * 3:
                        ink.append((x, y, ".", (33 + h % 14, 45 + h % 14, 66 + h % 24)))
            self._background_ink = ink
        put = target.put
        for x, y, glyph, color in self._background_ink:
            put(x, y, glyph, color, background=BACKGROUND)

    def present(self, source: AsciiSamples, target: Framebuffer, sx: int, sy: int, *,
                backdrop: AsciiSamples | None = None) -> None:
        target.clear(background=BACKGROUND)
        self._backdrop(source if backdrop is None else backdrop, target, sx, sy)
        if np is not None:
            resolved = self._array_samples(source, target.width, target.height, sx, sy)
        else:
            resolved = self._python_samples(source, target.width, target.height, sx, sy)
        for cell, tag, color, coverage in resolved:
            y, x = divmod(cell, target.width)
            glyph, fg = _ink(tag, color, coverage, self.ramp)
            target.put(x, y, glyph, fg, background=BACKGROUND)

    @staticmethod
    def _array_samples(source: AsciiSamples, width: int, height: int, sx: int, sy: int):
        def cells(array):
            return array.reshape(height, sy, width, sx).transpose(0, 2, 1, 3).reshape(-1, sx * sy)

        tags = cells(source.surfaces)
        indices = np.flatnonzero(np.any(tags >= 10, axis=1))
        labels = tags[indices]
        z = cells(source.depth.values)[indices]
        masked = np.where(labels >= 10, z, np.inf)
        closest = np.argmin(masked, axis=1)
        row = np.arange(len(indices))
        label = labels[row, closest]
        depth = masked[row, closest]
        membership = (labels >= 10) & (z <= depth[:, None] + 0.28)
        # Give each cell to its nearest material, then average its neighboring
        # samples instead of importing the color of a more distant object.
        family = np.minimum(labels, 24)
        family = np.where((labels >= 10) & (labels <= 14), 10, family)
        nearest_family = family[row, closest]
        membership &= family == nearest_family[:, None]
        count = membership.sum(axis=1)
        colors = cells(source.pixels)[indices]
        r = (((colors >> 16) * membership).sum(axis=1) // count) & 248
        g = ((((colors >> 8) & 255) * membership).sum(axis=1) // count) & 248
        b = (((colors & 255) * membership).sum(axis=1) // count) & 248
        coverage = np.maximum(1, (count * 8 + sx * sy // 2) // (sx * sy))
        packed = (r << 16) | (g << 8) | b
        return zip(indices.tolist(), label.tolist(), packed.tolist(), coverage.tolist())

    @staticmethod
    def _python_samples(source: AsciiSamples, width: int, height: int, sx: int, sy: int):
        samples = [(dy * source.width + dx) for dy in range(sy) for dx in range(sx)]
        for y in range(height):
            for x in range(width):
                origin = y * sy * source.width + x * sx
                visible = [origin + offset for offset in samples if source.surfaces[origin + offset] >= 10]
                if not visible:
                    continue
                near = min(visible, key=source.depth.values.__getitem__)
                tag = source.surfaces[near]
                depth = source.depth.values[near]
                matching = [i for i in visible if source.depth.values[i] <= depth + 0.28
                            and _family(tag) == _family(source.surfaces[i])]
                colors = [channels(source.pixels[i]) for i in matching]
                r, g, b = (sum(values) // len(colors) & 248 for values in zip(*colors))
                yield (y * width + x, tag, (r << 16) | (g << 8) | b,
                       max(1, round(len(matching) * 8 / (sx * sy))))


def _family(label: int) -> int:
    if 10 <= label <= 14:
        return 10
    return min(label, 24)


def write_ascii_capture(frame: Framebuffer, path: Path) -> None:
    """Export the same cells shown live, as text or replayable ANSI."""
    if path.suffix.lower() == ".txt":
        contents = "\n".join("".join(cell[0] for cell in row) for row in frame.rows()) + "\n"
    elif path.suffix.lower() == ".ans":
        contents = "\x1b[0m" + encode_frame(frame, "truecolor", clear_screen=True) + "\x1b[0m"
    else:
        raise ValueError("Christmas V3 captures require a .txt or .ans path")
    path.write_bytes(contents.encode("ascii"))
