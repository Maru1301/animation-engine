"""Reproduce the M8.1-A torus coverage comparisons and baseline guard."""

import argparse
import json
from functools import lru_cache
from hashlib import sha256
from math import ceil, tau
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

import numpy as np
from PIL import Image

from terminal_animation.animations import ANIMATIONS
from terminal_animation.animations.torus3d import Torus3D
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.graphics3d.geometry import torus
from terminal_animation.graphics3d.math3d import Mat3
from tools.m8_baseline import preview, scene_options, sheet, snapshot, to_ansi


GRIDS = ((80, 28), (144, 44), (240, 80))
ANGLES = (0, 1.75, 3.5)
COLOR = (0.045, 0.45, 0.71)
MAJOR, MINOR = 1.52, 0.62
BASE = (192, 96)


def viewport_samples(camera):
    """Select a bucket from projected size, independent of angle and time."""
    if camera.focal <= 77:  # 44 visible rows at the reference camera's FOV
        return BASE
    # Counts per radian of projected arc, fitted to the high-resolution test.
    horizontal = camera.focal * camera.pixel_aspect
    return (min(512, max(BASE[0], 8 * ceil(horizontal * 1.025 / 8))),
            min(224, max(BASE[1], 8 * ceil(horizontal * 0.40 / 8))))


@lru_cache(maxsize=24)
def cloud(samples, layout="regular"):
    if layout == "regular":
        return torus(MAJOR, MINOR, samples, color=COLOR)

    # The two A1 distributions are isolated from the production generator.
    from terminal_animation.graphics3d.pointcloud import PointCloud

    u, v = np.meshgrid(np.linspace(0, tau, samples[0], endpoint=False),
                       np.linspace(0, tau, samples[1], endpoint=False), indexing="ij")
    if layout == "staggered":
        v += (np.arange(samples[0]) % 2)[:, None] * np.pi / samples[1]
    else:
        # Invert the torus area integral: v + (minor / major) sin(v).
        target = v.copy()
        ratio = MINOR / MAJOR
        for _ in range(6):
            v -= (v + ratio * np.sin(v) - target) / (1 + ratio * np.cos(v))
    ring = MAJOR + MINOR * np.cos(v)
    positions = np.stack((ring * np.cos(u), MINOR * np.sin(v), ring * np.sin(u)), axis=-1).reshape(-1, 3)
    normals = np.stack((np.cos(v) * np.cos(u), np.sin(v), np.cos(v) * np.sin(u)), axis=-1).reshape(-1, 3)
    return PointCloud(positions, normals, np.broadcast_to(COLOR, positions.shape),
                      np.zeros(len(positions), dtype=np.int32))


def repeat_render(scene, frame, geometry, seconds):
    scene._cloud = geometry
    scene.render_at(frame, seconds)
    return scene._renderer._depth.reshape(frame.height, frame.width).copy()


def neighbors(mask):
    padded = np.pad(mask, 1)
    return (padded[:-2, 1:-1] & padded[2:, 1:-1] &
            padded[1:-1, :-2] & padded[1:-1, 2:])


def compare_depth(depth, reference):
    occupied = np.isfinite(depth)
    reference_ink = np.isfinite(reference)
    interior = neighbors(reference_ink)
    edge = reference_ink & ~interior
    # Compare only finite, adjacent reference samples for depth jumps.
    discontinuity = np.zeros_like(reference_ink)
    for axis in range(2):
        pairs = np.isfinite(reference.take(range(reference.shape[axis] - 1), axis=axis))
        before = [slice(None)] * 2
        after = before.copy()
        before[axis], after[axis] = slice(None, -1), slice(1, None)
        before, after = tuple(before), tuple(after)
        pairs &= np.isfinite(reference[after])
        jump = np.zeros_like(pairs, dtype=np.float32)
        np.subtract(reference[before], reference[after], out=jump, where=pairs)
        jump = np.abs(jump) > .25
        discontinuity[before] |= jump
        discontinuity[after] |= jump
    shared = occupied & reference_ink
    shift = np.zeros_like(reference)
    np.subtract(depth, reference, out=shift, where=shared)
    count = np.count_nonzero
    stats = {
        "occupied": int(count(occupied)),
        "reference_occupied": int(count(reference_ink)),
        "unowned_four_neighbor_gaps": int(count(~occupied & neighbors(occupied))),
        "reference_interior_missed": int(count(interior & ~occupied)),
        "reference_boundary_missed": int(count(edge & ~occupied)),
        "outside_reference": int(count(occupied & ~reference_ink)),
        "near_depth_jump_missed": int(count(discontinuity & ~occupied)),
        "deeper_than_reference_near_jump": int(count(discontinuity & (shift > .25))),
        "deeper_than_reference": int(count(shift > .25)),
        "center_blank": bool(not occupied[depth.shape[0] // 2, depth.shape[1] // 2]),
    }
    return stats, (occupied, reference_ink, interior, discontinuity, shift)


def diagnostic(depth, layers):
    occupied, reference, interior, discontinuity, shift = layers
    pixels = np.full(depth.shape + (3,), (8, 12, 17), dtype=np.uint8)
    near, far = depth[occupied].min(), depth[occupied].max()
    bright = (30 + 145 * (far - depth[occupied]) / (far - near)).astype(np.uint8)
    pixels[occupied] = np.column_stack((bright // 3, bright, bright))
    pixels[reference & ~occupied] = (115, 59, 24)
    pixels[interior & ~occupied] = (235, 62, 59)
    pixels[discontinuity & (shift > .25)] = (215, 63, 200)
    pixels[occupied & ~reference] = (250, 216, 119)
    image = Image.fromarray(pixels)
    return image.resize((image.width * 4, image.height * 8), Image.Resampling.NEAREST)


def sample_count_visible(geometry, camera, seconds):
    basis = Mat3.yaw_pitch(0.25 + (seconds * .74) % tau, .94 + (seconds * .82) % tau)
    rotation = np.asarray([(v.x, v.y, v.z) for v in (basis.x, basis.y, basis.z)], dtype=np.float32)
    x, y, _ = camera.project_points(geometry.positions @ rotation).T
    return int(np.count_nonzero((0 <= x) & (x < camera.width) & (0 <= y) & (y < camera.height)))


def benchmark(scene, frame, geometries):
    # Alternate baseline and candidate within each sample to reduce runner drift.
    original = scene._renderer.render
    renderer_ms = 0.0

    def measure(*args, **kwargs):
        nonlocal renderer_ms
        start = perf_counter_ns()
        original(*args, **kwargs)
        renderer_ms = (perf_counter_ns() - start) / 1e6

    scene._renderer.render = measure
    result = {name: [] for name in geometries}
    try:
        items = list(geometries.items())
        for index in range(-6, 36):
            seconds = 1.40 + max(index, 0) / 30
            for name, geometry in items[::1 if index % 2 == 0 else -1]:
                start = perf_counter_ns()
                scene._cloud = geometry
                scene.render_at(frame, seconds)
                rendered = perf_counter_ns()
                to_ansi(frame)
                done = perf_counter_ns()
                if index >= 0:
                    update_ms = (rendered - start) / 1e6
                    result[name].append((update_ms - renderer_ms, renderer_ms,
                                         (done - rendered) / 1e6, (done - start) / 1e6))
    finally:
        scene._renderer.render = original
    return {name: {stage: [round(float(value), 3) for value in np.percentile(values, (50, 95))]
                   for stage, values in zip(("geometry_ms", "renderer_ms", "ansi_ms", "total_ms"), zip(*samples))}
            for name, samples in result.items()}


def verify_other_scenes():
    old = json.loads(Path("captures/m8-baseline/manifest.json").read_text(encoding="utf-8"))
    matched = {}
    for phase in old["phases"]:
        name = phase["scene"]
        if name == "torus-3d":
            continue
        frame = Framebuffer(*phase["grid"])
        scene = ANIMATIONS[name](**scene_options(name))
        scene.render_at(frame, phase["seconds"])
        if sha256(to_ansi(frame)).hexdigest() != phase["sha256"]:
            raise RuntimeError(f"Unexpected output change in {name} at {phase['seconds']}")
        matched[name] = matched.get(name, 0) + 1
    return matched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    painter = GlyphImage(15, font=args.font)
    report = {"font": painter._font.getname(), "cell_pixels": [painter.cell_width, painter.cell_height],
              "grids": {}, "unchanged_baseline_frames": verify_other_scenes()}
    detail, motion, depths = [], [], []
    for grid in GRIDS:
        print(f"Measuring {grid[0]} x {grid[1]}", flush=True)
        width, height = grid
        frame = Framebuffer(*grid)
        scene = Torus3D()
        repeat_render(scene, frame, cloud(BASE), 0)
        candidates = {"baseline": cloud(BASE), "A1 aspect": cloud((216, 85)),
                      "A1 staggered": cloud(BASE, "staggered"),
                      "A1 area-weighted": cloud(BASE, "area-weighted"),
                      "A2 viewport": cloud(viewport_samples(scene._camera))}
        timings = benchmark(scene, frame, candidates)
        results = report["grids"][f"{width}x{height}"] = {"samples": {}, "motion": {}, "timings": timings}
        for seconds in ANGLES:
            reference = repeat_render(scene, frame, cloud((768, 384)), seconds)
            native = []
            for name, geometry in candidates.items():
                depth = repeat_render(scene, frame, geometry, seconds)
                metrics, layers = compare_depth(depth, reference)
                metrics["total_samples"] = len(geometry.positions)
                metrics["projected_samples"] = sample_count_visible(geometry, scene._camera, seconds)
                results["samples"].setdefault(name, {})[str(seconds)] = metrics
                if name in ("baseline", "A2 viewport"):
                    image = preview(painter, frame)
                    native.append((f"{name} | {seconds:.2f}s | {width}x{height}", image))
                    if grid == (240, 80) and seconds == 0:
                        image.save(args.output / f"native-{name.split()[0].lower()}.png")
                        (args.output / f"native-{name.split()[0].lower()}.ans").write_bytes(to_ansi(frame))
                        box = (72 * painter.cell_width, 12 * painter.cell_height,
                               148 * painter.cell_width, 31 * painter.cell_height)
                        crop = image.crop(box)
                        detail.append((name, crop.resize((crop.width * 2, crop.height * 2),
                                                         Image.Resampling.NEAREST)))
                        depths.append((name, diagnostic(depth, layers)))
            if seconds == 0:
                sheet(native, args.output / f"comparison-{width}x{height}.png", 2)
        for name, geometry in candidates.items():
            scene._cloud = geometry
            changes, occupancy, gaps, same_owner_changes = [], [], [], []
            previous = None
            for index in range(31):
                seconds = 1.40 + index / 30
                glyphs, owners = snapshot(scene, frame, seconds)
                depth = scene._renderer._depth.reshape(height, width)
                ink = np.isfinite(depth)
                gaps.append(int(np.count_nonzero(~ink & neighbors(ink))))
                if previous is not None:
                    old, old_owners, old_ink = previous
                    both = (old != 32) & (glyphs != 32)
                    changed = both & (old != glyphs)
                    changes.append(int(np.count_nonzero(changed)))
                    same_owner_changes.append(int(np.count_nonzero(changed & (owners == old_owners))))
                    occupancy.append(int(np.count_nonzero(ink ^ old_ink)))
                previous = glyphs, owners, ink
                if grid == (240, 80) and name in ("baseline", "A2 viewport") and index in range(10, 14):
                    # Crop symmetrically to the central band. Preserve the original glyph pixels.
                    image = preview(painter, frame)
                    motion.append((f"{name} | {seconds:.3f}s", image.crop((456, 384, 1464, 912))))
            results["motion"][name] = {
                "mean_four_neighbor_gaps": round(mean(gaps), 2),
                "median_occupancy_changes": median(occupancy),
                "median_glyph_changes_both_visible": median(changes),
                "median_glyph_changes_same_owner": median(same_owner_changes),
            }
    sheet(detail, args.output / "detail.png", 2)
    sheet(depths, args.output / "depth-diagnostic.png", 2)
    sheet(motion, args.output / "motion.png", 4)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
