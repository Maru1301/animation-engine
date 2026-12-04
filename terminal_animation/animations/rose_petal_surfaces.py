"""Layer-specific parametric surfaces for overlapping rose petals."""

from dataclasses import dataclass
from functools import lru_cache
from math import pi, tau

import numpy as np


@dataclass(frozen=True)
class Layer:
    form: str
    count: int
    radius: float
    height: float
    span: float
    twist: float
    roll: float


@dataclass(frozen=True)
class Petal:
    layer: Layer
    angle: float
    scale: tuple[float, float, float]
    bias: float
    cusp: float
    stagger: float
    root: float
    offset: tuple[float, float]


def smooth(value):
    value = np.clip(value, 0, 1)
    return value * value * (3 - 2 * value)


def longitudinal(form, t, roll):
    if form == "hood":
        # A terminal blade closes over the center with a rounded roof.
        return .33 * t + .80 * np.sin(.68 * pi * t) - (.69 + roll) * t ** 7, t ** .67 - .10 * t ** 6
    if form == "wrap":
        # Walls rise and pull inward again at the lip of the wrapped center.
        return .36 * t + .76 * np.sin(.59 * pi * t) - (.14 + roll) * t ** 8, t ** .76 + .03 * t ** 5
    if form == "shoulder":
        # A bowl with a soft crest and a reverse curl near the outer margin.
        return 1.03 * t ** .81 - .26 * roll * t ** 9, 1.30 * t - .30 * t ** 3 - roll * t ** 10
    # The outer blade sweeps outward and drops after its high point.
    return t ** .79 + .26 * roll * t ** 9, np.sin(.70 * pi * t) + .09 * t - 1.62 * roll * t ** 8


def surface(petal, u, v, bloom):
    layer = petal.layer
    reach, lift, width = petal.scale
    # A narrow insertion spreads into a broad blade. Retreating lateral corners
    # and one unequal shoulder shape the distal outline in 3D.
    t = u * (1 - .15 * v ** 4 + .052 * petal.bias * v ** 3)
    broad = .05 + .95 * np.sin(.71 * pi * t) ** .82
    half_span = layer.span * width * broad * (1 + .14 * petal.bias * v * t)
    radius, height = longitudinal(layer.form, t, layer.roll)
    cup = (.13 if layer.form in ("hood", "wrap") else .10) * v * v * t ** 1.4
    cusp = np.exp(-((v - petal.cusp) / .22) ** 2) * u ** 8
    asymmetric_edge = layer.roll * (.84 * cusp - .42 * v * petal.bias * u ** 5)

    open_radius = petal.root + layer.radius * reach * (radius - cup)
    open_height = layer.height * lift * (height + cup + .15 * v * t ** 1.7 - asymmetric_edge)
    open_angle = petal.angle + layer.twist * t ** 1.28 + half_span * v

    # Outer petals loosen first while younger petals keep wrapping the bud.
    # Closed distal edges narrow toward a staggered cap, with no coincident pole.
    bud_radius = petal.root + (.23 + .15 * layer.radius) * reach * np.sin(.86 * pi * t) ** .86
    bud_radius *= 1 - .14 * v * v
    bud_height = (.75 + .19 * layer.height) * lift * t ** .82 + .03 * v * t ** 2
    bud_angle = petal.angle + (.53 + .6 * layer.twist) * t ** 1.4 + .91 * half_span * v
    opened = smooth((bloom - petal.stagger) / (1 - petal.stagger))
    r = bud_radius + (open_radius - bud_radius) * opened
    y = bud_height + (open_height - bud_height) * opened + .055 * petal.bias * t * u
    angle = bud_angle + (open_angle - bud_angle) * opened
    x = r * np.cos(angle) + t ** 1.55 * petal.offset[0]
    z = r * np.sin(angle) + t ** 1.55 * petal.offset[1]
    if layer.form == "hood":
        # Curl across the axis in a Cartesian cross section to keep the distal
        # width finite where a purely polar surface would pinch into a pole.
        turn = smooth((t - .68) / .31)
        blade = petal.angle + layer.twist
        across = .22 * layer.radius * v * turn
        closure = .50 * layer.radius * turn
        x -= closure * np.cos(blade) + across * np.sin(blade)
        z -= closure * np.sin(blade) - across * np.cos(blade)
    return np.stack((x, y, z), axis=-1)


@lru_cache(maxsize=16)
def arrange_petals(layers, seed, *, irregular=False):
    rng = np.random.default_rng(seed)
    phase = rng.uniform(0, tau)
    petals = []
    for index, layer in enumerate(layers):
        # Unequal sectors are normalized so there's no closing seam or equal ring.
        sectors = rng.uniform(.72, 1.28, layer.count) if not irregular else rng.uniform(.59, 1.41, layer.count)
        angles = phase + tau * np.r_[0, sectors.cumsum()[:-1]] / sectors.sum()
        phase += rng.uniform(.42, .95)
        lean = .045 + .011 * index if not irregular else .065 + .022 * index
        for i, angle in enumerate(angles):
            reach = rng.uniform(.79, 1.17) if irregular else rng.uniform(.92, 1.09)
            lift = rng.uniform(.83, 1.16) if irregular else rng.uniform(.91, 1.10)
            size = (reach, lift, rng.uniform(.90, 1.10))
            # Neighboring petals share a small lean. Stagger direction between
            # layers and between uneven groups in the garden rose.
            heading = phase + (.52 * i if irregular else .18 * i)
            offset = (lean * np.cos(heading), lean * np.sin(heading))
            petals.append(Petal(layer, angle, size, rng.uniform(-.85, .85), rng.uniform(-.72, .72),
                                .04 + .105 * index + rng.uniform(-.035, .035),
                                .025 + .012 * (len(layers) - index), offset))
    return tuple(petals)


def grid_size(petal, area_scale):
    # Broader guards get more probes than smaller, narrower center petals.
    layer = petal.layer
    weight = .44 + .56 * layer.radius * layer.span
    across = max(8, round((area_scale * weight / 1.66) ** .5))
    along = max(12, round(area_scale * weight / across))
    return along, across


def petal_grid(petal, area_scale):
    along, across = grid_size(petal, area_scale)
    rows = np.linspace(.004, 1, along) ** .80
    return np.meshgrid(rows, np.linspace(-1, 1, across), indexing="ij")


def calyx(bloom, *, blade_grid=(13, 7), base_grid=(12, 20)):
    """Common five sepals and a small receptacle beneath every comparison."""
    grid = blade_grid
    u, v = np.meshgrid(np.linspace(0, 1, grid[0]), np.linspace(-1, 1, grid[1]), indexing="ij")
    opening = smooth(bloom)
    for angle in np.arange(5) * tau / 5 + .17:
        def blade(t, lateral):
            width = .094 * np.sin(pi * (.05 + .91 * t)) ** .85
            radius = .075 + (.235 + .22 * opening) * t + .026 * (1 - lateral * lateral) * np.sin(pi * t)
            height = -.17 + (.73 - .81 * opening) * t + .11 * opening * np.sin(pi * t)
            return np.stack((radius * np.cos(angle) - width * lateral * np.sin(angle), height,
                             radius * np.sin(angle) + width * lateral * np.cos(angle)), axis=-1)

        delta_u = blade(u + .001, v) - blade(u - .001, v)
        delta_v = blade(u, v + .001) - blade(u, v - .001)
        normal = np.cross(delta_v, delta_u)
        normal /= np.linalg.norm(normal, axis=2, keepdims=True)
        yield grid, blade(u, v).reshape(-1, 3), normal.reshape(-1, 3)

    grid = base_grid
    height, angle = np.meshgrid(np.linspace(-.32, .06, grid[0]), np.linspace(0, tau, grid[1]), indexing="ij")
    phase = pi * (height + .32) / .38
    radius = .064 + .077 * np.sin(phase) ** 2
    slope = .077 * pi / .38 * np.sin(2 * phase)
    normal = np.stack((np.cos(angle), -slope, np.sin(angle)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    yield (grid, np.stack((radius * np.cos(angle), height, radius * np.sin(angle)), axis=-1).reshape(-1, 3),
           normal.reshape(-1, 3))
