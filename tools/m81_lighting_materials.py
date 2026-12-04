"""Material inputs and scoped pre-clamp diagnostics for M8.1-C."""

from dataclasses import replace
from unittest.mock import patch

import numpy as np

from terminal_animation.graphics3d import points

LUMA = np.array((.2126, .7152, .0722))

# These substitutions belong to the test fixtures. Material IDs, point data,
# palettes, lighting directions, and scene defaults follow the original scene.
TORUS_SPECULAR = {0: dict(specular=.35, shininess=36)}
MATERIAL_TRIALS = {
    "torus-3d": {0: dict(ambient=.88, diffuse=.92, specular=.38, shininess=32)},
    "m3-growth": {0: dict(ambient=.88, diffuse=1.03, specular=.15, shininess=25)},
    "m3-bloom": {0: dict(ambient=.88, diffuse=1.03, specular=.15, shininess=25)},
    "christmas-m4": {
        0: dict(ambient=.75, diffuse=1.08, specular=.025),
        1: dict(ambient=.80, diffuse=1.07, specular=.025),
        4: dict(ambient=.97, specular=.48, shininess=24),
        5: dict(diffuse=.84, specular=.31, emission=(.29, .128, .024)),
        6: dict(ambient=1.09, diffuse=.85, specular=.04),
        7: dict(ambient=.94, diffuse=.92, specular=.33, shininess=23),
        8: dict(ambient=1.02, diffuse=1.08, specular=.22, emission=(.10, .048, .007)),
        9: dict(ambient=.91, diffuse=1.11, specular=.53, shininess=22, emission=(.075, .037, .007)),
        10: dict(ambient=.95, diffuse=.83, tint=(.74, .65, .44)),
    },
    "rose-bouquet": {
        0: dict(ambient=.78, diffuse=1.18, specular=.18, shininess=24, emission=(.022, .004, .010)),
        3: dict(ambient=1.21, diffuse=1.08, specular=.035),
        4: dict(ambient=1.08, diffuse=1.13, specular=.45, shininess=17, emission=(.042, .004, .012)),
        5: dict(ambient=1.13, diffuse=1.04, specular=.26, emission=(.105, .052, .023)),
        6: dict(ambient=.97, diffuse=1.04, specular=.47, shininess=24),
    },
}

MATERIAL_NAMES = {
    "christmas-m4": ("pine", "needles", "trunk", "garland", "bauble", "star",
                     "gift paper", "gift ribbon", "type face", "type bevel", "type side",
                     "ground", "snow", "spark", "bulb"),
    "rose-bouquet": ("petal", "leaf", "stem", "paper", "ribbon", "type face",
                     "type edge", "fallen petal", "spark"),
}


def material_tables(renderer, substitutions):
    """Build candidate arrays with the production material table constructor."""
    materials = (replace(material, **substitutions.get(index, {}))
                 for index, material in enumerate(renderer.materials))
    trial = points.PointRenderer(tuple(materials), background=renderer.background)
    return trial._tint, trial._emission, trial._response


def use_tables(renderer, tables):
    renderer._tint, renderer._emission, renderer._response = tables


class _ShaderTrace:
    """Delegate NumPy except for the existing shade method's final clamp."""

    def __init__(self, shoulder):
        self.raw = None
        self.shoulder = shoulder

    def __getattr__(self, name):
        return getattr(np, name)

    def clip(self, a, *args, **kwargs):
        self.raw = a
        if self.shoulder:
            return highlight_shoulder(a)
        return np.clip(a, *args, **kwargs)


def trace_shader(renderer, *, shoulder=False):
    """Intercept only the shader's final output map inside a scoped patch."""
    shade = renderer._shade
    trace = _ShaderTrace(shoulder)

    def record(cloud, chosen, materials, camera, positions, basis):
        trace.materials = materials
        with patch.object(points, "np", trace):
            trace.shaded = shade(cloud, chosen, materials, camera, positions, basis)
        return trace.shaded

    return patch.object(renderer, "_shade", record), trace


def capture_lighting(scene, frame, timestamp, *, shoulder=False):
    scope, trace = trace_shader(scene._renderer, shoulder=shoulder)
    with scope:
        scene.render_at(frame, timestamp)
    return trace.raw, trace.shaded, trace.materials


def highlight_shoulder(linear, knee=.82):
    """Compress bright peaks toward 1 while preserving the linear RGB ratio."""
    peak = linear.max(axis=1)
    bright = peak > knee
    if not bright.any():
        return linear
    high = peak[bright]
    headroom = 1 - knee
    out_peak = knee + headroom * (high - knee) / (high - knee + headroom)
    result = linear.copy()
    result[bright] *= (out_peak / high)[:, None]
    return result


def hue_shift(before, after):
    """Angular change in a linear-RGB opponent plane, excluding low chroma."""
    valid = (np.ptp(before, axis=1) >= .03) & (np.ptp(after, axis=1) >= .03)
    if not valid.any():
        return 0.0, 0.0
    def angle(rgb):
        r, g, b = rgb[valid].T
        return np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)
    wrapped = (angle(after) - angle(before) + np.pi) % (2 * np.pi) - np.pi
    return tuple(np.round(np.percentile(np.abs(np.degrees(wrapped)), (50, 95)), 3))


def light_metrics(raw, mapped):
    clipped = raw > 1
    hue_p50, hue_p95 = hue_shift(raw, mapped)
    over_range = clipped.any(axis=1)
    clipped_hue = hue_shift(raw[over_range], mapped[over_range])
    return {
        "samples": len(raw),
        "over_range_cells": int(np.count_nonzero(over_range)),
        "over_range_hue_abs_p50_p95_degrees": list(clipped_hue),
        "over_range_channels_rgb": clipped.sum(axis=0).tolist(),
        "output_ceiling_cells": int(np.count_nonzero((mapped >= 1).any(axis=1))),
        "raw_max_rgb": np.round(raw.max(axis=0), 4).tolist(),
        "input_to_mapped_hue_abs_p50_p95_degrees": [hue_p50, hue_p95],
        "mapped_linear_luma_p05_p10_p25_p50_p90_p95_p99":
            np.round(np.percentile(mapped @ LUMA, (5, 10, 25, 50, 90, 95, 99)), 5).tolist(),
    }
