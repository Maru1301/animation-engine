"""Procedural rose petals, foliage, paper folds, and stroke typography."""

from functools import lru_cache
from math import pi, tau

import numpy as np

from ..graphics3d.extrude import extrude_strokes
from ..graphics3d.geometry import merge_point_clouds, sample_surface, sphere
from ..graphics3d.pointcloud import PointCloud

PETAL, LEAF, STEM, PAPER, RIBBON, GOLD, EDGE, FALLEN, SPARK = range(9)
GREETING = "FOR YOU"
# Each entry gives the flower head's position, scale, lean, color, and open time.
FLOWERS = (
    ((-1.04, 4.07, -.88), .64, .66, "wine", .45),
    ((0, 4.32, .03), .90, .85, "red", .20),
    ((-1.62, 3.43, .17), .82, .80, "pink", .65),
    ((1.58, 3.66, .21), .84, .81, "blush", 1.00),
    ((.16, 3.13, 1.04), .77, .91, "wine", 1.34),
)
PALETTES = {
    "red": ((.19, .008, .023), (.86, .11, .14)),
    "wine": ((.24, .010, .055), (.70, .13, .27)),
    "pink": ((.30, .022, .078), (.93, .28, .38)),
    "blush": ((.36, .066, .103), (1.0, .43, .41)),
}
QUALITY = {
    "low": ((12, 10), (34, 16), .058),
    "medium": ((17, 12), (43, 21), .043),
    "high": ((28, 21), (64, 31), .032),
    "ultra": ((39, 29), (88, 42), .023),
}


def _paint(surface, color, ink):
    shape = surface.positions.shape
    return PointCloud(surface.positions, surface.normals, np.broadcast_to(color, shape),
                      np.full(len(surface.positions), ink))


@lru_cache(maxsize=16)
def _rose(samples, palette, seed):
    rng = np.random.default_rng(seed)
    shadow, cream = map(np.array, PALETTES[palette])
    petals = []
    for layer, (reach, lift, count) in enumerate(((1, .03, 6), (.79, .15, 5),
                                                   (.57, .30, 5), (.34, .46, 4))):
        phase = layer * 1.37 + rng.uniform(-.23, .23)
        for i in range(count):
            start = phase + i * tau / count
            length = reach * rng.uniform(.92, 1.07)
            curl = rng.uniform(.13, .24)

            def petal(u, v):
                # Wide spiraling rims curl inward near the ends of the petals.
                angle = start + (.40 + .08 * layer) * u - v * ((.09 + .55 * np.sin(pi * u * .63)) * (1 + .09 * layer))
                radius = length * (.12 + .92*u - .20*v**2*u**3 - .07*u**9)
                crest = .16 * np.cos(v * pi * .73 + i * .48) * u**3
                y = lift + length * (.075*u + .31*u**3 + .21*v*v*u + crest - curl*u**8 + .06*u**12)
                return np.stack((radius * np.cos(angle), y, radius * np.sin(angle)), axis=-1)

            surface = sample_surface(petal, (0, 1), (-1, 1), samples)
            u, v = np.meshgrid(np.linspace(0, 1, samples[0]), np.linspace(-1, 1, samples[1]), indexing="ij")
            u, v = u.ravel(), v.ravel()
            lip = np.maximum(u**8, .68 * np.abs(v)**9 * u**2)
            cup = .39 + .38 * np.clip((u - .22) / .54, 0, 1)
            fold = .76 + .24 * np.cos(2.4*v + .75*u + .53*i)
            shade = (cup * fold + .23 * lip) * (1 - .10 * layer)
            colors = (shadow + (.27*u + .72*lip)[:, None] * (cream - shadow)) * shade[:, None]
            petals.append(_paint(surface, colors, PETAL))
    core = sphere(.105, (16, 8), color=tuple(shadow * .79), material_id=PETAL)
    petals.append(PointCloud(core.positions + (0, .40, 0), core.normals, core.colors, core.material_ids))
    return merge_point_clouds(*petals)


def _stem(end, samples):
    tip = np.asarray(end) + (0, -.09, 0)
    base = np.array((tip[0] * .14, .29, tip[2] * .13))
    delta = tip - base

    def tube(u, t):
        bend = np.stack((delta[0] * t*t, delta[1] * t, delta[2] * t*t), axis=-1)
        radius = .075 - .039 * t
        ring = np.stack((radius * np.cos(u), np.zeros_like(u), -radius * np.sin(u)), axis=-1)
        return base + bend + ring

    return sample_surface(tube, (0, tau), (0, 1), samples, periodic=(True, False),
                          color=(.028, .18, .065), material_id=STEM)


def _leaf(start, end, width, samples):
    start = np.asarray(start)
    direction = np.subtract(end, start)
    cross = np.array((-direction[2], 0.0, direction[0]))
    cross /= np.linalg.norm(cross)

    def surface(t, v):
        profile = np.sin(pi * t) ** .78
        side = width * profile * v * (1 + .075 * np.sin(19 * pi * t))
        curve = .15 * profile - .23 * v*v * profile
        return start + t[..., None] * direction + side[..., None] * cross + curve[..., None] * (0, 1, 0)

    leaf = sample_surface(surface, (.004, .996), (-1, 1), samples)
    _, v = np.meshgrid(np.linspace(.004, .996, samples[0]), np.linspace(-1, 1, samples[1]), indexing="ij")
    midrib = np.exp(-42 * v.ravel()**2)
    green = np.asarray((.025, .235, .093)) + midrib[:, None] * (.023, .11, .048)
    # The normals face upward in both mirrored leaves.
    normals = leaf.normals * np.where(leaf.normals[:, 1] < 0, -1, 1)[:, None]
    return PointCloud(leaf.positions, normals, green, np.full(len(green), LEAF))


def _wrap(samples):
    sheets = []
    for i, (phase, tint) in enumerate((
        (.26, (.30, .16, .095)),
        (2.17, (.44, .28, .175)),
        (4.24, (.55, .37, .245)),
    )):
        def fold(u, v):
            theta = phase - 1.46 * u + .37 * v
            scallop = .15 * np.cos(6.2 * u + phase) + .068 * np.sin(13 * u - phase)
            radius = .19 + (1.16 + .10 * i + scallop) * v ** 1.20
            edge = 2.25 - .48 * np.sin(theta) + .39 * (np.abs(u) ** 4) + .19 * np.cos(3*theta)
            # Front paper dips beneath the lowest rose. Side peaks frame leaves.
            y = .46 + v * edge
            z = radius * np.sin(theta) - .08
            return np.stack((radius * np.cos(theta), y, z), axis=-1)

        sheet = sample_surface(fold, (-1, 1), (0, 1), samples)
        u, v = np.meshgrid(np.linspace(-1, 1, samples[0]), np.linspace(0, 1, samples[1]), indexing="ij")
        hem = .82 + .18 * v.ravel() + .17 * (np.abs(u.ravel()) > .94)
        sheets.append(_paint(sheet, np.asarray(tint) * hem[:, None], PAPER))
    return sheets


def _ribbon(samples):
    ruby = (.58, .032, .15)

    def band(u, t):
        r = .52 + .10 * t
        return np.stack((r*np.cos(u), 1.25 + .19*t, -r*np.sin(u)), axis=-1)

    pieces = [sample_surface(band, (0, tau), (0, 1), samples,
                             periodic=(True, False), color=ruby, material_id=RIBBON)]
    for side in (-1, 1):
        def loop(a, v):
            s, c = np.sin(a), np.cos(a)
            return np.stack((side * (.10 + .67*(1-c)/2 + v*.05*s),
                             1.34 + .15*s + .20*(1-c)/2 + v*.072*c,
                             .78 + .21*(1-c)/2 + v*(.075 - .038*s)), axis=-1)

        pieces.append(sample_surface(loop, (0, tau), (-1, 1), samples,
                                     periodic=(True, False), color=ruby, material_id=RIBBON))
        def tail(u, v):
            return np.stack((side*(.06 + .55*u) + .099*v,
                             1.34 - .64*u + .14*u**8 * np.maximum(0, 1-abs(v)),
                             .83 + .10*u + .085*np.sin(pi*u) - .036*v), axis=-1)

        pieces.append(sample_surface(tail, (0, 1), (-1, 1), samples, color=ruby, material_id=RIBBON))

    knot = sphere(.15, (18, 11), color=(.65, .062, .17), material_id=RIBBON)
    pieces.append(PointCloud(knot.positions + (0, 1.35, .85), knot.normals, knot.colors, knot.material_ids))
    return pieces


_STROKES = {
    "F": (.53, (((.04, 0), (.04, .92), (.47, .92)), ((.04, .49), (.39, .49)))),
    "O": (.66, (((.22, .02), (.07, .12), (.02, .34), (.02, .63), (.10, .82),
                 (.24, .92), (.43, .92), (.58, .82), (.64, .62), (.64, .29),
                 (.55, .10), (.41, .02), (.22, .02)),)),
    "R": (.62, (((.04, 0), (.04, .92), (.43, .92), (.55, .83), (.56, .66),
                  (.48, .53), (.37, .49), (.04, .49)), ((.31, .49), (.58, 0)))),
    "Y": (.61, (((.02, .92), (.30, .48), (.59, .92)), ((.30, .48), (.30, 0)))),
    "U": (.61, (((.03, .92), (.03, .26), (.10, .08), (.23, .01), (.39, .01),
                  (.53, .10), (.59, .26), (.59, .92)),)),
}


def _lettering(spacing):
    tracking = .22
    x = 0.0
    paths = []
    for letter in GREETING:
        if letter == " ":
            x += .40
            continue
        width, strokes = _STROKES[letter]
        paths.extend(np.asarray(stroke) + (x, 0) for stroke in strokes)
        x += width + tracking
    center = (x - tracking) / 2
    return extrude_strokes((path - (center, .46) for path in paths), width=.136, depth=.19,
                           spacing=spacing, color=(.96, .52, .25), material_id=GOLD,
                           side_material_id=EDGE)


def _loose_petal(samples):
    def petal(u, v):
        width = .16 * np.sin(pi * u) ** .6
        return np.stack((v * width, .42 * u - .20, .13*u*u + .08*v*v*u), axis=-1)

    return sample_surface(petal, (.015, .985), (-1, 1), samples, color=(.83, .16, .30),
                          material_id=FALLEN)


@lru_cache(maxsize=4)
def bouquet_geometry(quality, seed):
    petal_samples, paper_samples, spacing = QUALITY[quality]
    flowers = [(f"rose{i}", _rose(petal_samples, spec[3], seed + i))
               for i, spec in enumerate(FLOWERS)]
    stems = [_stem(spec[0], (12, 48)) for spec in FLOWERS]
    leaves = [_leaf(a, b, width, petal_samples) for a, b, width in (
        ((-.53, 2.00, .41), (-2.20, 2.83, .22), .30),
        ((-.88, 2.58, .05), (-2.31, 3.26, -.30), .29),
        ((.40, 2.23, .24), (2.26, 2.83, .42), .34),
        ((.85, 2.79, -.05), (2.16, 3.38, -.36), .28),
        ((0, 2.16, .48), (-1.35, 2.62, 1.27), .30),
        ((.26, 2.50, .62), (1.37, 2.94, .83), .28),
        ((.08, 2.78, -.18), (.97, 4.31, -.76), .27),
    )]
    bouquet = merge_point_clouds(*stems, *leaves, *_wrap(paper_samples), *_ribbon(petal_samples))
    return (("bouquet", bouquet), ("title", _lettering(spacing)), *flowers), _loose_petal((12, 9))
