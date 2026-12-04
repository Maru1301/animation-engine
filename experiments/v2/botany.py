"""Local petal, stem, leaf and wrapping models for the R1 Rose artwork."""

from functools import lru_cache
from math import tau

import numpy as np


PETAL, LEAF, STEM, PAPER, BOW = range(5)
FAN = ((-.18, 4.56, .17, .78, .10, -.09, 2.12),
       (-1.23, 4.01, -.08, .62, .05, -.27, 2.82),
       (1.20, 4.17, .02, .67, -.07, .28, 3.30),
       (-1.22, 3.10, .33, .66, -.18, -.20, 3.77),
       (1.25, 3.12, .34, .58, .08, .29, 4.33),
       (-.20, 3.41, .94, .79, -.09, -.13, 2.65),
       (.44, 2.53, .58, .66, -.23, .15, 4.72))
CASCADE = (FAN[0], FAN[1], (1.06, 4.45, -.19, .61, .09, .32, 3.08), FAN[3],
           (.97, 3.44, .55, .82, .10, .20, 3.58),
           (-.24, 3.35, .98, .78, -.17, -.12, 2.81),
           (-.64, 2.55, .47, .61, -.25, -.22, 4.55))
TRIAD = ((-.30, 4.44, .50, .99, .13, -.21, 2.31),
         (-1.07, 3.36, .16, .82, -.21, -.24, 3.36),
         (1.06, 3.79, .09, .84, .06, .27, 3.80),
         (.38, 2.88, .88, .89, -.18, .18, 4.32),
         (.93, 4.64, -.40, .48, .07, .34, 2.72))


def smooth(x):
    x = np.clip(x, 0., 1.)
    return x*x*(3 - 2*x)


def unit(v):
    return v / np.maximum(1e-8, np.linalg.norm(v, axis=-1, keepdims=True))


def pose(pitch, yaw):
    a, b, c, d = np.cos(pitch), np.sin(pitch), np.cos(yaw), np.sin(yaw)
    return np.array(((c, b*d, a*d), (0, a, -b), (-d, b*c, a*c)), dtype=np.float32)


def surface(x, y, z, tone, edge, part, material):
    points = np.stack(np.broadcast_arrays(x, y, z), axis=-1)
    normal = unit(np.cross(np.gradient(points, axis=0), np.gradient(points, axis=1)))
    shape, count = points.shape[:2], points.size//3
    return (points.reshape(-1, 3).astype(np.float32), normal.reshape(-1, 3).astype(np.float32),
            np.broadcast_to(tone, shape).ravel().astype(np.float32),
            np.broadcast_to(edge, shape).ravel().astype(np.float32),
            np.full(count, part, dtype=np.int32), np.full(count, material, dtype=np.uint8))


def join(parts):
    return tuple(np.concatenate(group, axis=0) for group in zip(*parts))


@lru_cache(maxsize=72)
def petals(seed, stage):
    """Separate cupped shells with seeded angular spacing and a wrapped bud pose."""
    rng = np.random.default_rng(seed)
    opened = stage / 24
    u, v = np.meshgrid(np.linspace(0, 1, 24), np.linspace(-1, 1, 36), indexing="ij")
    parts = []
    for tier, count in enumerate((3, 4, 5, 5, 6)):
        outer = (.27, .43, .62, .81, 1.00)[tier]
        root = (.022, .075, .13, .22, .32)[tier]
        height = (.64, .49, .34, .24, .16)[tier]
        apert = smooth(opened * 1.28 - .065*(4-tier))
        for index in range(count):
            phase = tau*(index + .44*tier)/count + rng.uniform(-.14, .14)
            deviation = rng.uniform(.92, 1.07)
            skew = rng.uniform(-.12, .12)
            fan = .19 + .81*np.sin(u*np.pi*.59)**.86
            theta = phase + v*tau/count*.86*fan + (u-.35)*(.51-.075*tier+skew)
            uneven = 1 - .12*np.abs(v)**3 + .022*np.sin(6*v+2*phase)*u**4
            open_radius = root*(1-u) + u*outer*deviation*uneven
            bud_radius = root*.53 + (.115 + .029*tier)*np.sin(u*np.pi*.85)*uneven
            radius = bud_radius*(1-apert) + open_radius*apert
            curl = (.052 + .017*tier)*smooth((u-.80)/.20)
            shoulder = .093*np.abs(v)**1.8*np.sin(np.pi*u*.83)
            open_z = -.22 + (height+.22)*np.sin(u*np.pi*.53) + shoulder - curl
            bud_z = -.27 + (.87-.075*tier)*u + shoulder*.20
            z = bud_z*(1-apert) + open_z*apert
            vein = np.sin(v*28 + 2*u+phase) * .016
            rolled = np.exp(-((u-.86)/.145)**2)
            pigment = np.clip(.07+.36*smooth(u)+.16*(1-v*v)+.33*rolled-.10*tier/4+vein, 0, 1)
            margin = smooth((u-.72)/.22) * (.60+.40*(1-v*v))
            parts.append(surface(radius*np.cos(theta), radius*np.sin(theta), z,
                                 pigment, margin, len(parts), PETAL))
    return join(parts)


def stem(x, y, z, part):
    t, a = np.meshgrid(np.linspace(0, 1, 145), np.linspace(0, tau, 15), indexing="ij")
    path = t**1.22
    radius = .044 - .023*t
    return surface(x*path + .16*np.sin(t*np.pi) + radius*np.cos(a),
                   -.04 + (y-.16)*t, z*path-.37 + radius*np.sin(a),
                   .38+.25*np.cos(a), .05, part, STEM)


def leaf(root, end, width, roll, part):
    u, v = np.meshgrid(np.linspace(0, 1, 69), np.linspace(-1, 1, 24), indexing="ij")
    a, b, c = np.asarray(end) - root
    direction = unit(np.array((-b, a)))
    spread = np.sin(np.pi*u)**.83*width*v*(.88+.12*np.cos(37*u))
    x, y, z = root
    return surface(x+u*a+spread*direction[0], y+u*b+spread*direction[1],
                   z+u*c+.21*np.sin(np.pi*u)+roll*v*u-.22*v*v*np.sin(np.pi*u),
                   .42+.27*(1-v*v)+.23*(np.abs(v)<.07), .32*np.abs(v)**6, part, LEAF)


def wrapping():
    a, t = np.meshgrid(np.linspace(-np.pi, np.pi, 212), np.linspace(0, 1, 82), indexing="ij")
    radius = .22+1.36*t**1.29
    flute = .10*np.sin(11*a+1.8*t)+.042*np.sin(19*a)
    lift = .41*np.sin(a+.20)+.19*np.cos(3*a)
    parts = [surface((radius+flute*t)*np.cos(a), -.09+2.42*t+lift*t*t,
                     .54*(radius+flute*t)*np.sin(a)-.31+.19*t, .30+.14*np.cos(11*a)+.10*t,
                     smooth((t-.91)/.09)*.55, 850, PAPER)]
    u, v = np.meshgrid(np.linspace(0, 1, 112), np.linspace(-1, 1, 20), indexing="ij")
    for side in (-1, 1):
        b = np.sin(np.pi*u)
        width = .16+.07*b
        parts.append(surface(side*(.09+.83*b+.095*v*np.sin(tau*u)),
                             .41+(.46 if side > 0 else .40)*np.sin(tau*u)*.58+width*v,
                             .62+.23*b+.20*v*np.cos(tau*u),
                             .53+.22*np.sin(tau*u)+.21*(1-v*v), .48*v*v, 852+side, BOW))
        parts.append(surface(side*(.10+.44*u+.10*np.sin(4*u))+.12*v,
                             .42-.94*u+u*v*.21, .60+.17*u*np.cos(4*u)+.10*v,
                             .41+.38*(1-v*v), .41*v*v, 855+side, BOW))
    a, b = np.meshgrid(np.linspace(-np.pi, np.pi, 48), np.linspace(-np.pi/2, np.pi/2, 28))
    parts.append(surface(.24*np.cos(a)*np.cos(b), .40+.16*np.sin(b),
                         .69+.16*np.sin(a)*np.cos(b), .68+.17*np.cos(b), .25, 857, BOW))
    return join(parts)


class Bouquet:
    def __init__(self, layout):
        self.layout = layout
        stems = [stem(x, y, z, 650+i) for i, (x, y, z, *_) in enumerate(layout)]
        leaves = (
            ((-.38, 2.10, .12), (-1.85, 2.80, .24), .30, -.17),
            ((-.66, 3.19, -.16), (-1.98, 3.82, -.05), .22, -.09),
            ((.46, 2.08, .08), (1.71, 2.71, .56), .37, .06),
            ((.72, 3.22, .14), (2.06, 3.64, .16), .27, .20),
            ((-.25, 3.70, -.32), (-.66, 4.91, -.35), .23, -.14),
            ((.29, 3.74, -.37), (.69, 4.79, .08), .19, .11),
            ((-.28, 1.78, .42), (-1.54, 2.40, .69), .26, -.06),
            ((.54, 2.74, .19), (1.38, 3.18, 1.04), .22, .14),
        )
        self.greens = join((*stems, *(leaf(*data, 680+i) for i, data in enumerate(leaves))))
        self.wrap = wrapping()
        self.falls = np.random.default_rng(712).uniform(0, 1, (10, 7))
        u, v = np.meshgrid(np.linspace(0, 1, 26), np.linspace(-1, 1, 21), indexing="ij")
        self.fragment = surface(u*.26, v*.15*np.sin(np.pi*u)**.65, .052*np.sin(np.pi*u)+.035*v*v,
                                .59, .65*u**3, 0, PETAL)

    def evaluate(self, t):
        green_xyz, _, _, _, green_parts, _ = self.greens
        visible = green_xyz[:, 1] < -.06+5.65*smooth((t-.14)/4.56)
        for i, (_, y, _, _, _, _, born) in enumerate(self.layout):
            branch = green_parts == 650+i
            limit = -.04+(y-.16)*smooth((t-.12)/(born-.12))
            visible[branch] = green_xyz[branch, 1] <= limit
        batches = [tuple(field[visible] for field in self.greens)]
        for i, (x, y, z, scale, pitch, yaw, born) in enumerate(self.layout):
            if t <= born:
                continue
            appear = smooth((t-born)/1.28)
            bloom = smooth((t-born-.63)/3.85)
            progress = bloom*24
            lower = int(progress)
            p, n, tone, edge, owner, mat = petals(72+23*i, lower)
            if progress > lower:
                high_p, high_n, *_ = petals(72+23*i, lower+1)
                blend = np.float32(progress-lower)
                p = p+(high_p-p)*blend
                n = unit(n+(high_n-n)*blend)
            rot = pose(pitch+.045*np.sin(.91*t+i), yaw+.044*np.cos(.62*t+i))
            centre = np.array((x, y-.18*(1-appear), z-.28*(1-appear)), dtype=np.float32)
            batches.append((p@rot.T*scale*(.27+.73*appear)+centre, n@rot.T,
                            tone*(.94+.06*np.cos(i*2.06)), edge, owner+25*i, mat))
        if t > 3.28:
            p, _, _, _, _, mat = self.wrap
            reveal = smooth((t-3.28)/2.35)
            bow = smooth((t-5.20)/.73)
            show = np.where(mat == BOW, np.abs(p[:, 0]) < 1.35*bow, (p[:, 1]-.43*p[:, 0]) < -.05+3.85*reveal)
            batches.append(tuple(field[show] for field in self.wrap))
        for i, (offset, noise, phase, side, lane, drop, tint) in enumerate(self.falls):
            age = t-(9.0+i*1.02+offset*.60)
            if not 0 < age < 4.1:
                continue
            d = age/4.1
            p, n, tone, edge, owner, mat = self.fragment
            drift = (2*int(side>.5)-1)*(1.25+.46*lane+.24*d)
            rot = pose(phase*tau+age*(2.1+noise), drop*tau+age)
            centre = np.array((drift+.29*np.sin(age*2+phase*tau), 3.21+lane-5*d, .87+.7*noise+.23*d),
                              dtype=np.float32)
            batches.append((p@rot.T+centre, n@rot.T, tone*(.85+.2*tint), edge, owner+910+i, mat))
        return join(batches)
