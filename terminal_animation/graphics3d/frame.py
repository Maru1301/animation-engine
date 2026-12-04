"""Color and depth storage, blending and deterministic RGB PNG capture."""

from pathlib import Path
from struct import pack
from zlib import compress, crc32

from ..colors import RGB


def rgb(r: float, g: float, b: float) -> int:
    return (min(255, max(0, int(r))) << 16
            | min(255, max(0, int(g))) << 8
            | min(255, max(0, int(b))))


def channels(color: int) -> RGB:
    return color >> 16, color >> 8 & 255, color & 255


class DepthBuffer:
    def __init__(self, size: int) -> None:
        self.values = [float("inf")] * size

    def visible(self, index: int, depth: float, *, bias: float = 0) -> bool:
        return depth <= self.values[index] + bias


class ColorFramebuffer:
    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        size = width * height
        self.pixels = [0] * size
        self.depth = DepthBuffer(size)
        self.surfaces = bytearray(size)

    def restore(self, base: "ColorFramebuffer") -> None:
        self.pixels[:] = base.pixels
        self.depth.values[:] = base.depth.values
        self.surfaces[:] = base.surfaces

    def opaque(self, i: int, depth: float, color: int, surface: int = 0) -> None:
        if depth < self.depth.values[i]:
            self.depth.values[i] = depth
            self.pixels[i] = color
            self.surfaces[i] = surface

    def blend(self, i: int, color: RGB, opacity: float, *, additive: bool = False) -> None:
        r, g, b = channels(self.pixels[i])
        cr, cg, cb = color
        old = 1 if additive else 1 - opacity
        self.pixels[i] = rgb(r * old + cr * opacity, g * old + cg * opacity, b * old + cb * opacity)


def write_png(frame: ColorFramebuffer, path: Path, *, scale: int = 4) -> None:
    """Nearest-neighbor sample enlargement, with no platform image dependency."""
    raw = bytearray()
    for y in range(frame.height):
        start = y * frame.width
        row = b"\0" + b"".join(bytes(channels(c)) * scale for c in frame.pixels[start:start + frame.width])
        raw.extend(row * scale)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

    header = pack(">IIBBBBB", frame.width * scale, frame.height * scale, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", compress(raw, 6)) + chunk(b"IEND", b""))
