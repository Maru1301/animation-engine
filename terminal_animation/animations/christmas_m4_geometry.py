"""Sample the authored Christmas shapes once for the shared point renderer."""

from functools import lru_cache

import numpy as np

from ..graphics3d.deform import PointWorkspace, Transform
from ..graphics3d.geometry import cylinder, merge_point_clouds, sample_surface, sphere
from ..graphics3d.math3d import Mat3, Vec3
from ..graphics3d.pointcloud import PointCloud
from ..graphics3d.raster import Mesh
from .christmas_tree import GIFTS, GOLD, STAR_POSITION, TREE_HEIGHT, Bulb, _BARK, _LIGHTS, _box, _star
from .christmas_v4 import ForegroundGreeting

PINE, NEEDLE, WOOD, GARLAND, BAUBLE, STAR, PAPER, RIBBON, FACE, BEVEL, SIDE, GROUND, SNOW, SPARK, BULB = range(15)
GROWTH_SECONDS = 4.8
GREETING_START = 3.25
DENSITY = {
    "low": ((81, 25), .072, 2300),
    "medium": ((111, 32), .055, 3400),
    "high": ((144, 40), .046, 4700),
    "ultra": ((192, 54), .028, 6700),
}


def xyz(vector):
    return vector.x, vector.y, vector.z


def linear_rgb(value):
    rgb = np.asarray(value, dtype=np.float32) / 255
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def cloud(points, normals, colors, ink, *, reveal=None, tangents=None):
    points = np.asarray(points)
    return PointCloud(points, np.broadcast_to(normals, points.shape), np.broadcast_to(colors, points.shape),
                      np.broadcast_to(ink, (len(points),)), reveal_times=reveal,
                      attributes=None if tangents is None else {"tangent": tangents})


def _triangle(vertices, spacing):
    """Sample by altitude, with enough points to cover each shrinking row."""
    a, b, c = vertices
    ab, ac = b - a, c - a
    edge = np.linalg.norm(ab)
    area = np.linalg.norm(np.cross(ab, ac))
    if area < 1e-10:
        return np.empty((0, 3))
    rows = max(1, int(np.ceil(area / edge / spacing)))
    # Keep the edge probes for thin faces.
    lengths = np.maximum(1, np.ceil(edge * (1 - np.arange(rows + 1) / rows) / spacing)).astype(int)
    row = np.repeat(np.arange(rows + 1), lengths + 1)
    start = np.cumsum(lengths + 1) - lengths - 1
    t = row / rows
    u = (np.arange(len(row)) - start[row]) / lengths[row] * (1 - t)
    return a + u[:, None] * ab + t[:, None] * ac


def _mesh(mesh, spacing, color, ink):
    vertices = np.asarray([xyz(p) for p in mesh.vertices])
    groups = []
    for face in mesh.faces:
        quad = vertices[list(face.indices)]
        _, _, c, d = face.indices
        points = _triangle(quad[:3], spacing)
        if c != d:
            points = np.concatenate((points, _triangle(quad[[0, 2, 3]], spacing)))
        if len(points):
            index = ink(face.normal) if callable(ink) else ink
            groups.append(cloud(points, xyz(face.normal), color, index))
    return merge_point_clouds(*groups)


def _place(source, position, yaw=0):
    work = PointWorkspace(source).evaluate(0, transform=Transform.from_pose(
        translation=xyz(position), rotation=Mat3.yaw_pitch(yaw),
    ))
    return cloud(work.positions, work.normals, work.colors, work.material_ids)


def reveal_at(positions):
    x, y, z = positions.T
    height = np.clip(y / (TREE_HEIGHT + .45), 0, 1)
    radius = np.hypot(x, z)
    outward = radius / (radius + .19)
    stagger = .085 * np.sin(2.8*x + 1.8*z + 1.3*y) * outward
    return np.clip(height * (.82 + .13 * outward) + .12 * outward + stagger, 0, 1) * GROWTH_SECONDS


# Bough skirts overlap at the trunk. Their flared lower rims clear each other
# toward the tips, so the silhouette reads as separate tiers from any angle.
_BANDS = (
    (.58, 1.79, 2.36),
    (1.50, 1.60, 2.05),
    (2.41, 1.44, 1.68),
    (3.29, 1.30, 1.28),
    (4.15, 1.40, .84),
)


def _bough(angle, t, band, phase):
    base, rise, width = band
    face = np.maximum(t, 0)
    edge = (1 - face) ** 2
    lobes = .079 * np.cos(7 * angle + phase) + .053 * np.sin(4 * angle - phase)
    taper = np.where(t < 0, 1 + 2.7 * t, .017 + .983 * (1 - face) ** .93)
    radius = width * taper * (1 + lobes * (.45 + .55 * edge))
    brim = (.105 * np.sin(5 * angle + phase) + .050 * np.cos(9 * angle - phase)) * edge
    return np.stack((radius * np.cos(angle), base + np.where(t < 0, .86 * t, rise * t) + brim, -radius * np.sin(angle)), axis=-1)


def _canopy(samples, seed):
    rng = np.random.default_rng(seed)
    boughs, gold, ornaments, bulbs = [], [], [], []
    for i, band in enumerate(_BANDS):
        phase = rng.uniform(0, 2 * np.pi)
        surface = sample_surface(lambda a, v: _bough(a, v, band, phase),
                                 (0, 2 * np.pi), (-.26, 1), samples, periodic=(True, False))
        angle, height = np.meshgrid(np.linspace(0, 2*np.pi, samples[0], endpoint=False),
                                    np.linspace(-.26, 1, samples[1]), indexing="ij")
        angle, height = angle.ravel(), height.ravel()
        # Keep color consistent within a bough. Tight directional accents on
        # the lip describe the needles without breaking up the lit faces.
        underside = np.where(height < 0, .19, .46 + .54 * np.clip(height / .16, 0, 1) ** .7)
        fold = .94 + .06 * np.cos(7 * angle + phase + 2 * height)
        colors = np.asarray((.019, .287, .125)) * (underside * fold * (1 + .055 * i))[:, None]
        rim = (height > 0) & (height < .08) & (np.cos(23 * angle - phase) > .965)
        ink = np.where(rim, NEEDLE, PINE)
        spread = np.stack((np.cos(angle), -.21 - .18 * np.sin(angle * 7 + phase),
                           -np.sin(angle)), axis=-1)
        boughs.append(cloud(surface.positions, surface.normals, colors, ink, tangents=spread))

        if i in (0, 1, 3):
            strand = np.linspace(0, 2 * np.pi, 180, endpoint=False)
            sag = .24 - .065 * (.5 + .5 * np.cos(4 * strand + phase))
            points = _bough(strand, sag, band, phase)
            outward = np.stack((np.cos(strand), np.full_like(strand, .40), -np.sin(strand)), axis=-1)
            beads = points + outward * np.where(np.arange(len(strand))[:, None] % 5 == 0, .070, .044)
            gold.append(cloud(beads, outward, linear_rgb((212, 158, 65)), GARLAND))

        for j, a in enumerate(phase + np.linspace(0, 2 * np.pi, 7 - i, endpoint=False)):
            a += rng.uniform(-.14, .14)
            radial = Vec3(float(np.cos(a)), 0, float(-np.sin(a)))
            center = Vec3(*_bough(a, rng.uniform(.065, .15), band, phase))
            size = rng.uniform(.080, .118)
            color = (185, 19, 34) if (j + i) % 3 else (237, 176, 76)
            bauble = sphere(size, (13, 8), color=linear_rgb(color), material_id=BAUBLE)
            ornaments.append(_place(bauble, center + radial * .065 + Vec3(0, -.074, 0)))

            lamp_angle = a + .30
            lamp = Vec3(*_bough(lamp_angle, rng.uniform(.31, .42), band, phase))
            lamp += Vec3(.041 * np.cos(lamp_angle), .016, -.041 * np.sin(lamp_angle))
            bulbs.append(Bulb(lamp, _LIGHTS[(j + 2 * i) % len(_LIGHTS)], rng.uniform(0, 2*np.pi),
                              rng.uniform(.9, 2.7)))
    return boughs + ornaments + gold, tuple(bulbs)


def _tree(samples, spacing, seed):
    boughs, bulbs = _canopy(samples, seed)
    trunk = cylinder(.14, TREE_HEIGHT, (20, max(24, int(TREE_HEIGHT / spacing))),
                     capped=False, color=linear_rgb(_BARK.color), material_id=WOOD)
    trunk = _place(trunk, Vec3(0, TREE_HEIGHT / 2, 0))
    points = merge_point_clouds(trunk, *boughs)
    return PointCloud(points.positions, points.normals, points.colors, points.material_ids,
                      reveal_times=reveal_at(points.positions), attributes=points.attributes), bulbs


def _presents(spacing, gifts=GIFTS):
    wrapped = []
    for gift in gifts:
        w, h, d = xyz(gift.size)
        paper = linear_rgb(gift.paper.color)
        ribbon = linear_rgb(gift.ribbon.color)
        parts = [
            _mesh(_box(w, h, d), spacing, paper, PAPER),
            _mesh(_box(w + .036, .070, d + .036, h - .061), spacing, paper * 1.18, PAPER),
            _mesh(_box(w * .24, h + .022, d + .044), spacing, ribbon, RIBBON),
            _mesh(_box(w + .044, h + .025, d * .22), spacing, ribbon, RIBBON),
        ]
        bow = sphere(.049, (11, 6), color=ribbon, material_id=RIBBON)
        parts.append(_place(bow, Vec3(0, h + .05, 0)))
        for side in (-1, 1):
            for a in np.linspace(0, 2 * np.pi, 12, endpoint=False):
                x = side * w * (.115 + .107 * np.cos(a))
                parts.append(_place(bow, Vec3(x, h + .065 + .058 * np.sin(a), .033 * np.sin(a))))
        wrapped.append(_place(merge_point_clouds(*parts), gift.position, gift.yaw))
    return merge_point_clouds(*wrapped)


def _ground(seed, count):
    rng = np.random.default_rng(seed + 11)
    positions = rng.uniform((-10, 0, -9), (10, 0, 11), (count, 3))
    x, _, z = positions.T
    radius = np.hypot(x, z)
    warm = np.exp(-((x / 3) ** 2 + (z / 2.7) ** 2))
    shadow = .44 + .56 * (1 - np.exp(-((radius / 1.6) ** 2)))
    for gift in GIFTS:
        shift_x, _, shift_z = xyz(gift.position)
        shadow *= 1 - .36 * np.exp(-((x - shift_x) ** 2 + (z - shift_z) ** 2) * 4)
    blue = np.asarray((.034, .065, .128))
    amber = np.asarray((.19, .098, .028))
    colors = (blue + warm[:, None] * amber) * (
        shadow * rng.uniform(.30, 1, count)
    )[:, None]
    return cloud(positions, (0, 1, 0), colors, GROUND)


def _text_material(normal):
    return FACE if normal.z > .95 else BEVEL if normal.z > .1 else SIDE


@lru_cache(maxsize=3)
def scene_geometry(seed, quality):
    samples, spacing, ground_count = DENSITY[quality]
    tree, bulbs = _tree(samples, spacing, seed)
    star = _mesh(_star(), spacing * .72, linear_rgb(GOLD.color), STAR)
    # Star points are local. Unveil the crown once the canopy is nearly full.
    star = cloud(star.positions, star.normals, star.colors, STAR,
                 reveal=np.full(len(star.positions), GROWTH_SECONDS - .18))
    greeting = ForegroundGreeting()
    letters = {}
    for char, _, mesh in greeting.letters:
        if char not in letters:
            glyph = _mesh(mesh, spacing * .66, linear_rgb((255, 195, 67)), _text_material)
            x, y, _ = glyph.positions.T
            reflect = .71 + .28 * (.5 + .5 * np.cos(4.2*y + 1.7*x + .14))
            letters[char] = cloud(glyph.positions, glyph.normals, glyph.colors * reflect[:, None],
                                  glyph.material_ids, reveal=np.full(len(x), GREETING_START))
    geometry = [("tree", tree), ("star", star),
                ("ground", _ground(seed, ground_count)), ("gifts", _presents(spacing))]
    geometry.extend((i, letters[char]) for i, (char, _, _) in enumerate(greeting.letters))
    return tuple(geometry), tuple(angle for _, angle, _ in greeting.letters), bulbs, xyz(STAR_POSITION + Vec3(0, .12, 0))
