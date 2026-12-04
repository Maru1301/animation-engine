"""Font-mask calibration used by the isolated M8.1-B experiment."""

import numpy as np

ASCII = "".join(map(chr, range(32, 127)))
LUMA = np.array((0.2126, 0.7152, 0.0722))
STEPS_PER_SLOT = 64


def decode_srgb(code):
    return np.where(code <= .04045, code / 12.92, ((code + .055) / 1.055) ** 2.4)


def encode_srgb(linear):
    return np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - .055)


def lightness(linear):
    """CIE L* relative to display white. Input is linear relative luminance."""
    return np.where(linear <= (6 / 29) ** 3, (29 / 3) ** 3 * linear,
                    116 * np.cbrt(linear) - 16)


class FontCoverage:
    def __init__(self, painter):
        self.name = painter._font.getname()
        self.masks = np.stack([np.asarray(painter._mask(char), dtype=np.float32).ravel() / 255
                               for char in ASCII])
        self.antialiased = self.masks.mean(axis=1)
        self.white_linear = decode_srgb(self.masks).mean(axis=1)

    def glyph_index(self, chars):
        return np.frombuffer(chars.encode("ascii"), dtype=np.uint8) - 32

    def brightness(self, indices, foreground, background):
        """Model the Pillow backend's sRGB alpha blend, then integrate light."""
        alpha = self.masks[indices][..., None]
        rgb = background + alpha * (foreground[..., None, :] - background)
        return lightness(decode_srgb(rgb).mean(axis=-2) @ LUMA)

    def report(self, chars):
        return {char: {
            "nonzero_fraction": round(float((self.masks[ord(char) - 32] > 0).mean()), 4),
            "aa_alpha_mean": round(float(self.antialiased[ord(char) - 32]), 4),
            "linear_white": round(float(self.white_linear[ord(char) - 32]), 4),
            "white_Lstar": round(float(lightness(self.white_linear[ord(char) - 32])), 2),
        } for char in sorted(set(chars))}


def eligible(palette, directions=None):
    marks = palette.replace(" ", "")
    # Repeated marks are intentional weights in the current atmosphere/ground
    # palettes. Directional materials already delegate shape to projected tangents.
    return not directions and len(marks) > 1 and len(set(marks)) == len(marks)


def ordered_ramp(palette, profile):
    marks = iter(sorted(palette.replace(" ", ""), key=lambda char: profile.white_linear[ord(char) - 32]))
    return "".join(next(marks) if char != " " else " " for char in palette)


def palette_model(palette, profile, level, foreground, background):
    """Target a smooth lightness interpolation at the current foreground value."""
    indices = profile.glyph_index(palette)
    model = profile.brightness(indices[None, :], foreground[:, None, :], background)
    eligible_slots = indices != 0
    levels = np.clip((level - 1 / len(palette)) / (1 - 1 / len(palette)), 0, 1) if palette.startswith(" ") else level
    low = model[:, eligible_slots].min(axis=1)
    high = model[:, eligible_slots].max(axis=1)
    target = low + levels * (high - low)
    return model, target


def ramp_table(palette, directions, profile, mode, background):
    if mode == "baseline" or not eligible(palette, directions):
        return palette.encode("ascii")
    if mode == "B1":
        return ordered_ramp(palette, profile).encode("ascii")
    if mode != "B2":
        raise ValueError(f"Unknown glyph experiment mode {mode}")
    length = len(palette) * STEPS_PER_SLOT
    level = (np.arange(length) + .5) / length
    gray = np.repeat(encode_srgb(level ** 2)[:, None], 3, axis=1)
    model, target = palette_model(palette, profile, level, gray, background)
    indices = profile.glyph_index(palette)
    error = np.abs(model - target[:, None])
    error[:, indices == 0] = np.inf
    choices = indices[error.argmin(axis=1)] + np.uint8(32)
    original = indices[np.arange(length) // STEPS_PER_SLOT]
    choices[original == 0] = ord(" ")
    return choices.tobytes()


def install_tables(renderer, profile, mode):
    """Reuse the renderer's original per-material indexing in the experiment."""
    background = np.array(renderer.background) / 255
    tables = [ramp_table(mat.glyphs, mat.directions, profile, mode, background)
              for mat in renderer.materials]
    width = max(map(len, tables))
    renderer._ramp_lengths = np.array(list(map(len, tables)), dtype=np.intp)
    renderer._ramps = np.frombuffer(b"".join(table.ljust(width) for table in tables), dtype=np.uint8)
    renderer._ramps = renderer._ramps.reshape(len(tables), width)
    return renderer._ramps.nbytes + renderer._ramp_lengths.nbytes
