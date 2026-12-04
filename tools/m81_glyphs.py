"""Run the isolated M8.1-B glyph A/B comparisons at the M8.0 settings."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np
from PIL import Image

from terminal_animation.animations import ANIMATIONS
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from tools.m8_baseline import GRID, preview, scene_options, sheet, to_ansi
from tools.m81_glyph_calibration import (
    ASCII, FontCoverage, LUMA, eligible, encode_srgb, install_tables, palette_model,
    ramp_table,
)

MODES = ("baseline", "B1", "B2")
PHASES = {
    "torus-3d": (1.75, 1.65), "m3-growth": (3.5, 1.75),
    "m3-bloom": (3.5, 1.75), "christmas-m4": (4.8, 4.77),
    "rose-bouquet": (6.25, 6.07),
}
MATERIAL_NAMES = {
    "christmas-m4": ("pine", "needles", "trunk", "garland", "bauble", "star",
                     "gift paper", "gift ribbon", "type face", "type bevel", "type side",
                     "ground", "snow", "spark", "bulb"),
    "rose-bouquet": ("petal", "leaf", "stem", "paper", "ribbon", "type face",
                     "type edge", "fallen petal", "spark"),
}


def install_variants(renderer, profile):
    variants = {}
    for mode in MODES:
        memory = install_tables(renderer, profile, mode)
        variants[mode] = renderer._ramps, renderer._ramp_lengths, memory
    return variants


def apply(renderer, variant):
    renderer._ramps, renderer._ramp_lengths, _ = variant


def sample(scene, frame, timestamp, *, track_materials=False):
    renderer = scene._renderer
    if track_materials:
        shade = renderer._shade

        def record(cloud, chosen, materials, camera, positions, basis):
            material_ids[:] = materials.tolist()
            return shade(cloud, chosen, materials, camera, positions, basis)

        material_ids = []
        renderer._shade = record
        try:
            scene.render_at(frame, timestamp)
        finally:
            del renderer._shade
    else:
        scene.render_at(frame, timestamp)
    cells = [cell for row in frame.rows() for cell in row]
    glyphs = np.fromiter((ord(cell[0]) for cell in cells), dtype=np.uint8)
    owners = renderer._owners.copy()
    if track_materials:
        fg = np.asarray([cell[1] or (0, 0, 0) for cell in cells], dtype=np.uint8)
        identities = np.full(len(cells), -1)
        identities[np.isfinite(renderer._depth)] = material_ids
        return glyphs, owners, fg, identities
    return glyphs, owners


def scene_metrics(profile, scene, sampled, name):
    glyphs, _, fg, material_ids = sampled
    visible = glyphs != 32
    indices = glyphs[visible] - 32
    background = np.array(scene._renderer.background) / 255
    areas = profile.antialiased[indices]
    brightness = profile.brightness(indices, fg[visible] / 255, background)
    materials = {}
    for idx, material in enumerate(scene._renderer.materials):
        mask = material_ids[visible] == idx
        if not mask.any():
            continue
        label = MATERIAL_NAMES.get(name, (str(idx),))[idx]
        materials[label] = {
            "palette": material.glyphs, "directional": material.directions,
            "distribution": dict(Counter(chr(glyph) for glyph in glyphs[visible][mask])),
            "mean_aa_coverage": round(float(areas[mask].mean()), 5),
            "mean_cell_Lstar": round(float(brightness[mask].mean()), 3),
        }
    return {"visible_cells": int(visible.sum()),
            "mean_aa_coverage": round(float(areas.mean()), 5),
            "mean_cell_Lstar": round(float(brightness.mean()), 3),
            "distribution": dict(Counter(chr(glyph) for glyph in glyphs[visible])),
            "materials": materials}


def motion_metrics(scene, frame, start, profile, painter, mode):
    rows, images = [], []
    previous = None
    for index in range(16):
        timestamp = start + index / 30
        glyphs, owners = sample(scene, frame, timestamp)
        if previous is not None:
            old, old_owners = previous
            both = (glyphs != 32) & (old != 32)
            same = both & (owners == old_owners)
            changed = glyphs != old
            delta = np.abs(profile.antialiased[glyphs[both] - 32] - profile.antialiased[old[both] - 32])
            rows.append((same.sum(), (changed & same).sum(), (changed & both & ~same).sum(),
                         float(delta.mean()) if len(delta) else 0))
        previous = glyphs, owners
        if painter and index in (5, 6, 7, 8):
            im = preview(painter, frame)
            images.append((f"{mode} | {timestamp:.3f} s", im.crop((272, 96, 880, 592))))
    names = ("comparable_cells", "same_owner_changes", "different_owner_changes", "mean_coverage_step")
    return dict(zip(names, (round(float(median(col)), 5) for col in zip(*rows)))), images


def timings(scene, frame, variants, start):
    result = {mode: [] for mode in MODES}
    for index in range(-5, 24):
        order = index % len(MODES)
        for mode in MODES[order:] + MODES[:order]:
            apply(scene._renderer, variants[mode])
            t0 = perf_counter_ns()
            scene.render_at(frame, start + max(0, index) / 30)
            t1 = perf_counter_ns()
            to_ansi(frame)
            t2 = perf_counter_ns()
            if index >= 0:
                result[mode].append(((t1 - t0) / 1e6, (t2 - t1) / 1e6, (t2 - t0) / 1e6))
    return {mode: {stage: list(np.round(np.percentile(col, (50, 95)), 3))
                   for stage, col in zip(("scene_render_ms", "ansi_encode_ms", "total_ms"), zip(*samples))}
            for mode, samples in result.items()}


def probes(profile, palette):
    """Test untrained cyan, warm gold and gray over a smooth linear-luma sweep."""
    background = np.array((3, 5, 8)) / 255
    levels = np.linspace(1.0001 / len(palette), 1, 1024)
    indices = profile.glyph_index(palette)
    jitter = np.linspace(.02, .98, 241)[:, None] + .002 * np.sin(np.arange(120) * np.pi / 12)
    output = {}
    for mode in MODES:
        table = np.frombuffer(ramp_table(palette, None, profile, mode, background), dtype=np.uint8)
        slots = np.minimum((levels * len(table)).astype(int), len(table) - 1)
        perturb = table[np.minimum((jitter * len(table)).astype(int), len(table) - 1)]
        record = {"switches_under_small_variation": int(np.count_nonzero(np.diff(perturb, axis=1))),
                  "used_glyphs": "".join(sorted(set(map(chr, table[slots]))))}
        for label, linear in (("gray", (1, 1, 1)), ("cyan", (.09, .62, .95)), ("warm", (1, .51, .1))):
            color = np.asarray(linear)
            # Share a linear luma sweep where the test hue is inside gamut.
            limit = np.sqrt((color @ LUMA) / color.max())
            selected = levels <= limit
            level = levels[selected]
            foreground = encode_srgb(level[:, None] ** 2 * color / (color @ LUMA))
            _, target = palette_model(palette, profile, level, foreground, background)
            actual = profile.brightness(table[slots[selected]] - 32, foreground, background)
            record[f"{label}_lightness_mae"] = round(float(np.abs(actual - target).mean()), 3)
        output[mode] = record
    nominal = np.arange(len(palette))
    toy = np.linspace(.15, .9, 121)[:, None, None]
    bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 15 / 32
    for label, offset in (("flat_base", np.zeros((4, 4))), ("flat_dither", bayer)):
        slots = np.clip((toy * len(palette) + offset).astype(int), 1, len(palette) - 1)
        area = profile.antialiased[indices[nominal[slots]]]
        output[label] = {"levels_with_spatial_texture": int(np.count_nonzero(np.ptp(area, axis=(1, 2)))),
                         "mean_coverage_spread": round(float(area.std(axis=(1, 2)).mean()), 5),
                         "temporal_cell_switches": int(np.count_nonzero(np.diff(slots, axis=0)))}
    return output


def calibration_chart(profile, painter, destination):
    frame = Framebuffer(len(ASCII), 3)
    variants = (ASCII, "".join(sorted(ASCII, key=lambda c: profile.white_linear[ord(c) - 32])),
                "".join(sorted(ASCII, key=lambda c: profile.antialiased[ord(c) - 32])))
    for row, order in enumerate(variants):
        for col, char in enumerate(order):
            frame.put(col, row, char, (222, 222, 222))
    image = preview(painter, frame)
    sheet([("ASCII / integrated linear white / average alpha", image.resize(
        (image.width * 2, image.height * 2), Image.Resampling.NEAREST))], destination, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/consola.ttf"))
    parser.add_argument("--second-font", type=Path, default=Path("C:/Windows/Fonts/lucon.ttf"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    baseline = json.loads(Path("captures/m8-baseline/manifest.json").read_text(encoding="utf-8"))
    checks = {(p["scene"], p["seconds"]): p["sha256"] for p in baseline["phases"] if tuple(p["grid"]) == GRID}
    report = {"grid": GRID, "fonts": {}}
    for label, path in (("primary", args.font), ("secondary", args.second_font)):
        painter = GlyphImage(15, font=path)
        profile = FontCoverage(painter)
        font_report = {"font": profile.name, "cell_pixels": [painter.cell_width, painter.cell_height],
                       "coverage": profile.report(ASCII), "scenes": {}, "probes": {},
                       "mask_bytes": profile.masks.nbytes}
        report["fonts"][label] = font_report
        calibration_chart(profile, painter, args.output / f"{label}-calibration.png")
        names = PHASES if label == "primary" else ("torus-3d",)
        for name in names:
            print(label, name, flush=True)
            phase, start = PHASES[name]
            scene = ANIMATIONS[name](**scene_options(name))
            frame = Framebuffer(*GRID)
            renderer = scene._renderer
            variants = install_variants(renderer, profile)
            info = {"phase_seconds": phase, "motion_start": start, "by_mode": {}}
            font_report["scenes"][name] = info
            stem = f"{label}-{name}"
            native, motion, detail = [], [], []
            for mode in MODES:
                apply(renderer, variants[mode])
                captured = sample(scene, frame, phase, track_materials=True)
                ansi = to_ansi(frame)
                if mode == "baseline":
                    if sha256(ansi).hexdigest() != checks[name, phase]:
                        raise RuntimeError(f"M8.0 baseline changed for {name}")
                    original = captured
                    original_depth = renderer._depth.copy()
                else:
                    for before, after in zip(original[1:], captured[1:]):
                        np.testing.assert_array_equal(before, after)
                    np.testing.assert_array_equal(original[0] == 32, captured[0] == 32)
                    np.testing.assert_array_equal(original_depth, renderer._depth)
                (args.output / f"{stem}-{mode}.ans").write_bytes(ansi)
                image = preview(painter, frame)
                native.append((mode, image))
                if name in ("torus-3d", "christmas-m4", "rose-bouquet") and label == "primary":
                    tile = image.crop((312, 240, 840, 448))
                    detail.append((mode, tile.resize((tile.width * 2, tile.height * 2),
                                                      Image.Resampling.NEAREST)))
                measured = scene_metrics(profile, scene, captured, name)
                measured["table_bytes"] = variants[mode][-1]
                measured["fixed_foreground_and_occupancy_verified"] = True
                motion_stats, images = motion_metrics(scene, frame, start, profile,
                                                       painter if name == "torus-3d" or name == "christmas-m4" else None,
                                                       mode)
                motion.extend(images)
                measured["motion"] = motion_stats
                info["by_mode"][mode] = measured
                again = sample(scene, frame, phase)
                np.testing.assert_array_equal(captured[0], again[0])
            sheet(native, args.output / f"{stem}.png", 3)
            if detail:
                sheet(detail, args.output / f"{stem}-detail.png", 3)
            if motion:
                sheet(motion, args.output / f"{stem}-motion.png", 4)
            if label == "primary":
                info["timings"] = timings(scene, frame, variants, start)
            for mat in renderer.materials:
                if eligible(mat.glyphs, mat.directions) and mat.glyphs not in font_report["probes"]:
                    font_report["probes"][mat.glyphs] = probes(profile, mat.glyphs)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
