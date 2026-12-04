"""Color treatments for the M8.5 review only."""

from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import patch

import numpy as np

from terminal_animation.animations import christmas_m4_geometry as christmas
from terminal_animation.animations import rose_geometry as rose
from terminal_animation.animations.rose_m8_petals import LEAF_RIB, PETAL_LIP, TYPE_SIDE
from terminal_animation.graphics3d.points import PointLighting, PointRenderer


STYLES = {"base": "M8.4", "a": "A / Rich and Saturated", "b": "B / Luminous and Magical",
          "c": "C / Cinematic and Elegant"}

# Gains are applied to the authored linear base color by material family.
# Gifts and lamps retain their individual colors and animation envelopes.
CHRISTMAS_COLORS = {
    "a": {"pine": (.36, 2.02, 1.20), "red": (1.48, .67, .86), "gold": (1.30, 1.04, .49),
          "accent": (1.23, .94, .81), "weather": (.78, .96, 1.15)},
    "b": {"pine": (.40, 1.68, 2.67), "red": (1.30, .48, 1.47), "gold": (1.22, 1.24, 1.04),
          "accent": (1.24, 1.11, 1.44), "weather": (.82, .97, 1.95)},
    "c": {"pine": (.64, 1.34, 2.14), "red": (1.22, 1.01, .59), "gold": (1.25, .79, .43),
          "accent": (.97, .72, .58), "weather": (.55, .72, 1.13)},
}
ROSE_COLORS = {
    "a": {"petal": (1.94, 1.24, 1.18), "lip": (1.89, 1.36, 1.28), "green": (.59, 1.61, 1.02),
          "ribbon": (1.49, .76, 1.12), "paper": (1.06, .83, .66), "gold": (1.27, 1.07, .50)},
    "b": {"petal": (1.65, .92, 2.38), "lip": (1.53, 1.30, 2.43), "green": (.60, 1.65, 2.13),
          "ribbon": (.98, .59, 2.13), "paper": (.71, .93, 1.40), "gold": (1.20, 1.19, .90)},
    "c": {"petal": (1.57, 1.61, .73), "lip": (1.59, 1.91, .72), "green": (.58, 1.16, 1.99),
          "ribbon": (1.10, .81, .56), "paper": (.91, .86, .77), "gold": (1.10, .88, .53)},
}

CHRISTMAS_FAMILIES = {
    "pine": (christmas.PINE, christmas.NEEDLE), "red": (christmas.BAUBLE,),
    "gold": (christmas.STAR, christmas.GARLAND, christmas.FACE, christmas.BEVEL, christmas.SIDE),
    "accent": (christmas.PAPER, christmas.RIBBON, christmas.BULB),
    "weather": (christmas.SNOW, christmas.SPARK, christmas.GROUND),
}
ROSE_FAMILIES = {
    "petal": (rose.PETAL,), "lip": (PETAL_LIP, rose.FALLEN), "green": (rose.LEAF, rose.STEM, LEAF_RIB),
    "ribbon": (rose.RIBBON,), "paper": (rose.PAPER,), "gold": (rose.GOLD, rose.EDGE, TYPE_SIDE),
}

LIGHTS = {
    "christmas": {
        "a": PointLighting((.31, .41, .43), (1, .98, .89), (-.66, .64, .40)),
        "b": PointLighting((.27, .44, .73), (.88, 1, 1), (-.54, .62, .57)),
        "c": PointLighting((.30, .40, .50), (1, .89, .72), (-.76, .57, .37)),
    },
    "rose": {
        "a": PointLighting((.44, .28, .37), (1, .93, .85), (-.57, .61, .57)),
        "b": PointLighting((.39, .30, .52), (1, .90, 1), (-.49, .59, .64)),
        "c": PointLighting((.37, .32, .35), (1, .91, .74), (-.71, .56, .46)),
    },
}


def christmas_materials(materials, style):
    ids = christmas
    changes = {
        "a": {ids.PINE: dict(diffuse=1.45), ids.NEEDLE: dict(diffuse=1.39),
              ids.BAUBLE: dict(specular=.30, tint=(1, .86, .84)),
              ids.STAR: dict(emission=(.27, .128, .012)), ids.FACE: dict(emission=(.085, .043, .007))},
        "b": {ids.PINE: dict(diffuse=1.37), ids.NEEDLE: dict(diffuse=1.36, emission=(.004, .051, .049)),
              ids.STAR: dict(emission=(.37, .195, .030), specular=.21),
              ids.GARLAND: dict(diffuse=.79, emission=(.028, .009, .001)),
              ids.FACE: dict(emission=(.14, .073, .012)), ids.BEVEL: dict(emission=(.16, .082, .011)),
              ids.BULB: dict(ambient=3.2), ids.SPARK: dict(ambient=3.1)},
        "c": {ids.PINE: dict(ambient=.91, diffuse=1.21), ids.NEEDLE: dict(ambient=.93, diffuse=1.06),
              ids.STAR: dict(emission=(.25, .128, .014), specular=.19),
              ids.FACE: dict(ambient=.92, diffuse=.81, emission=(.075, .033, .004)),
              ids.BAUBLE: dict(specular=.25), ids.PAPER: dict(diffuse=.68), ids.GROUND: dict(ambient=.39)},
    }[style]
    return [replace(material, **changes.get(i, {})) for i, material in enumerate(materials)]


def rose_materials(materials, style):
    changes = {
        "a": {rose.PETAL: dict(diffuse=1.26, tint=(.91, 1, 1), specular=.08, emission=(.047, .004, .010)),
              PETAL_LIP: dict(diffuse=1.42, specular=.15, emission=(.091, .015, .036)),
              rose.RIBBON: dict(specular=.35), rose.PAPER: dict(ambient=.92), rose.GOLD: dict(diffuse=1.04)},
        "b": {rose.PETAL: dict(diffuse=1.30, tint=(.87, 1, 1), specular=.11, emission=(.058, .004, .039)),
              PETAL_LIP: dict(diffuse=1.18, specular=.14, emission=(.19, .058, .198)),
              rose.EDGE: dict(emission=(.10, .036, .007), specular=.33),
              rose.GOLD: dict(diffuse=1.07, emission=(.055, .025, .003)),
              rose.LEAF: dict(diffuse=1.24), rose.PAPER: dict(ambient=.92)},
        "c": {rose.PETAL: dict(ambient=.96, diffuse=1.22, specular=.07, emission=(.028, .005, .008)),
              PETAL_LIP: dict(ambient=.88, diffuse=1.31, specular=.14, emission=(.066, .014, .019)),
              rose.RIBBON: dict(specular=.28), rose.PAPER: dict(ambient=.88, diffuse=.76),
              rose.FALLEN: dict(ambient=.93), rose.SPARK: dict(ambient=.70)},
    }[style]
    return [replace(material, **changes.get(i, {})) for i, material in enumerate(materials)]


def gains_for(kind, style, count):
    families, schemes = ((CHRISTMAS_FAMILIES, CHRISTMAS_COLORS) if kind == "christmas"
                         else (ROSE_FAMILIES, ROSE_COLORS))
    gains = np.ones((count, 3), dtype=np.float32)
    for family, ids in families.items():
        gains[list(ids)] = schemes[style][family]
    return gains


def paint(source, gain):
    """Preserve paint variations and hue at the brightest source samples."""
    mapped = source * gain
    peak = mapped.max(axis=1, keepdims=True)
    # Roll the source palette over smoothly from .78 to a peak below 1.
    # Real specular and emission in PointRenderer can still reach clipping.
    excess = np.maximum(peak - .78, 0)
    limited = np.minimum(peak, .78) + excess / (1 + excess / .22)
    return mapped * np.divide(limited, peak, out=np.ones_like(peak), where=peak > 0)


@contextmanager
def color_treatment(scene, kind, style):
    if style == "base":
        yield
        return
    baseline = scene._renderer
    materials = (christmas_materials if kind == "christmas" else rose_materials)(baseline.materials, style)
    renderer = PointRenderer(materials, lighting=LIGHTS[kind][style], background=baseline.background)
    gains = gains_for(kind, style, len(materials))[scene._work.material_ids]
    actual_render = renderer.render

    def render(cloud, *args, **kwargs):
        original = cloud.colors
        cloud.colors = paint(original, gains)
        try:
            actual_render(cloud, *args, **kwargs)
        finally:
            cloud.colors = original

    with patch.object(renderer, "render", render), patch.object(scene, "_renderer", renderer):
        yield
