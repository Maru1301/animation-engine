"""Style A material treatments and authored luminous events for the M8 scenes."""

from dataclasses import replace

from .sparkle_effects import (
    BLUSH, GOLD, HONEY, PINK, PROFILES, Burst, HighlightSweep, LightTrail,
    SparkleField, Timing, Twinkle, glitter, helix, twinkles,
)

LIGHTING = {
    "christmas": {
        "baseline": ((.40, .48, .43), (1, .98, .88)),
        "bright": ((.48, .60, .46), (.98, 1., .87)),
        "radiant": ((.52, .72, .50), (1., 1., .88)),
        "high-impact": ((.55, .79, .50), (1., 1., .86)),
    },
    "rose": {
        "baseline": ((.48, .46, .47), (1, .98, .86)),
        "bright": ((.61, .54, .57), (1., .97, .89)),
        "radiant": ((.72, .62, .67), (1., .97, .91)),
        "high-impact": ((.79, .69, .74), (1., .96, .93)),
    },
}


def christmas_palette(materials, treatment):
    from . import christmas_m4_geometry as ids

    if treatment == "baseline":
        return
    level = ("bright", "radiant", "high-impact").index(treatment)
    emerald = ((.65, 1., .82), (.56, 1., .87), (.49, 1., .91))[level]
    green_fill = ((.001, .017, .006), (.002, .054, .020), (.003, .100, .042))[level]
    gold = ((.11, .063, .008), (.19, .102, .014), (.32, .167, .023))[level]
    crown = ((.31, .165, .019), (.44, .257, .044), (.66, .40, .099))[level]
    for index, values in {
        ids.PINE: dict(tint=emerald, emission=green_fill, ambient=.97, diffuse=1.21),
        ids.NEEDLE: dict(tint=emerald, emission=green_fill, ambient=1.04, diffuse=1.28),
        ids.BAUBLE: dict(tint=(1., .73, .85), emission=(.083, .007, .013)),
        ids.GARLAND: dict(tint=(1, .92, .74), emission=tuple(c * .52 for c in gold)),
        ids.STAR: dict(emission=crown),
        ids.FACE: dict(emission=gold, tint=(1., .93, .72)),
        ids.BEVEL: dict(emission=tuple(c * .82 for c in gold)),
        ids.SIDE: dict(tint=(.83, .65, .44)),
        ids.BULB: dict(ambient=(2.88, 3.08, 3.54)[level]),
        ids.SPARK: dict(ambient=(2.84, 3.06, 3.42)[level]),
    }.items():
        materials[index] = replace(materials[index], **values)


def rose_palette(materials, treatment):
    from .rose_geometry import EDGE, FALLEN, GOLD as TITLE, LEAF, PETAL, RIBBON, STEM
    from .rose_m8_petals import LEAF_RIB, PETAL_LIP, TYPE_SIDE

    if treatment == "baseline":
        return
    level = ("bright", "radiant", "high-impact").index(treatment)
    blush = ((.070, .012, .025), (.122, .028, .058), (.183, .058, .110))[level]
    lip = ((.11, .029, .052), (.141, .065, .110), (.207, .117, .179))[level]
    gold = ((.09, .046, .007), (.16, .087, .014), (.28, .17, .037))[level]
    for index, values in {
        PETAL: dict(tint=(.91, .86, 1.), diffuse=1.10, ambient=1.15, emission=blush),
        PETAL_LIP: dict(tint=(.84, .88, 1.), diffuse=1.10, specular=.13, emission=lip),
        FALLEN: dict(tint=(.91, .81, 1.)),
        LEAF: dict(tint=(.72, 1., .86), ambient=1.04, emission=(.002, .022, .008)),
        LEAF_RIB: dict(tint=(.75, 1., .83), emission=(.003, .034, .013)),
        STEM: dict(tint=(.75, 1., .85)),
        RIBBON: dict(tint=(1., .81, 1.), specular=.43, emission=tuple(c * .91 for c in blush)),
        TITLE: dict(emission=gold, tint=(1., .95, .74)),
        EDGE: dict(emission=tuple(c * .71 for c in gold)),
        TYPE_SIDE: dict(tint=(.67, .53, .35)),
    }.items():
        materials[index] = replace(materials[index], **values)


def luminous_field(scene, name, seed, anchor_count, *, finite_flares=False):
    import numpy as np

    profile = PROFILES[name]
    rng = np.random.default_rng(seed + 8606)
    christmas = scene == "christmas"
    colors = (GOLD, HONEY, HONEY) if christmas else (HONEY, PINK, BLUSH, GOLD)
    # Build the shared population first so the core star placement is stable across profiles.
    sides = np.where(np.arange(17 + 28) % 2, -1, 1)
    x = rng.uniform(1.72, 3.10, len(sides)) * sides
    y = rng.uniform(1.30, 5.67 if christmas else 5.43, len(sides))
    z = rng.uniform(.14, 2.67, len(sides))
    positions = np.column_stack((x, y, z))
    stars = twinkles(rng, positions[:profile.twinkles], colors, profile, start=2.28)
    offsets = [(0, .033, .14)] * anchor_count
    stars += twinkles(rng, offsets, colors, profile, start=4.42 if christmas else 3.1,
                      anchors=range(anchor_count))
    if christmas:
        stars += (Twinkle((0., 6.12, .27), Timing(5.54, 1.42, 5.30), HONEY,
                          1.21 * profile.gain, 1.43 * profile.size, .76, 0.),)
        if finite_flares:
            stars = (*stars[:-1], _finite_flare(stars[-1], (1., .72, .32)))
    # Pair the peak of each coherent burst with at least one distinct star motif.
    accents = (
        (((-2.05, 3.11, 2.09), 5.54, 6.86), ((2.42, 3.84, 1.84), 8.01, 7.51),
         ((-.97, 4.55, 1.38), 5.74, 6.86), ((1.65, 4.91, 2.04), 8.24, 7.51))
        if christmas else
        (((-2.29, 4.34, 1.55), 3.02, 6.72), ((2.39, 3.92, 1.66), 4.85, 6.18),
         ((-1.63, 5.21, 1.65), 3.03, 6.72), ((1.81, 4.96, 1.92), 5.02, 6.18))
    )
    motif_count = {"subtle": 0, "balanced": 2, "magical": 4}[name]
    for i, (position, start, period) in enumerate(accents[:motif_count]):
        motif = Twinkle(position, Timing(start, 1.46, period), colors[i % len(colors)],
                        1.39 * profile.gain, 1.29 * profile.size, .60, i)
        if finite_flares and i < 2:
            motif = _finite_flare(motif, (1., .65, .24) if christmas else (1., .54, .72))
        stars += (motif,)
    motes = glitter(rng, positions[17:17 + profile.glitter], colors, profile, start=1.45 if christmas else 1.75)
    events = (
        (((-2.22, 2.33, 2.13), (-.64, .65, .13), 5.73, 6.86),
         ((2.21, 3.21, 1.84), (.52, .81, .17), 8.21, 7.51))
        if christmas else
        (((-2.11, 3.82, 1.76), (-.38, .85, .14), 3.14, 6.72),
         ((2.25, 3.32, 1.94), (.41, .83, .23), 5.04, 6.18))
    )
    spread, speed = (.63, (.52, 1.61)) if finite_flares else (.79, (.47, 1.80))
    for origin, direction, start, period in events:
        motes += Burst(origin, direction, spread, speed, (.67, 1.31), start, period,
                       profile.burst, colors, profile.gain).emit(rng)
    trails = tuple(
        LightTrail(helix((2.68 if christmas else 2.84) - i * .23, 1.60 + i * .85, 2.01,
                         -1.3 + i * 2.6, .90 if christmas else .62, taper=.29 if christmas else .09),
                   Timing(4.15 + i * .93, 2.17, 6.89 + i * .22), colors[i], profile.gain * .84,
                   spacing=.071)
        for i in range(profile.trails)
    )
    return SparkleField(stars, motes, trails)


def _finite_flare(star, color):
    timing = star.timing
    life = timing.life * .67
    centered = Timing(timing.start + (timing.life - life) / 2, life, timing.period)
    return replace(star, timing=centered, color=color, peak=star.peak * 1.34, size=star.size * 1.50,
                   frequency=star.frequency * 1.6, extended=True)


def sweep(work, indices, timing, gain, color=HONEY, width=.24):
    import numpy as np

    x = work.source.positions[indices, 0]
    coordinates = (x - x.min()) / max(.001, np.ptp(x))
    return HighlightSweep(indices, coordinates, timing, color, width, gain)
