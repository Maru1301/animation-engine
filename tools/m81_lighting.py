"""Capture controlled material and highlight comparisons for M8.1-C."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import numpy as np
from PIL import Image

from terminal_animation.animations import ANIMATIONS
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from tools.m8_baseline import GRID, preview, scene_options, sheet, to_ansi
from tools.m81_lighting_materials import (
    LUMA, MATERIAL_NAMES, MATERIAL_TRIALS, TORUS_SPECULAR, capture_lighting, hue_shift,
    light_metrics, material_tables, trace_shader, use_tables,
)

# The first phase in each case gets the terminal capture, native PNG comparison,
# enlarged crop and diagnostic map. Additional phases are compared numerically.
PHASES = {
    "torus-3d": ((1.75, 0., 3.5), 1.65, (312, 240, 840, 448)),
    "m3-growth": ((3.5,), 1.75, (336, 256, 816, 464)),
    "m3-bloom": ((3.5,), 1.75, (392, 256, 848, 464)),
    "christmas-m4": ((4.8, 7.4, 13.8), 4.77, (368, 352, 928, 576)),
    "rose-bouquet": ((6.25, 3.4), 6.07, (280, 448, 880, 656)),
}


def read_glyphs(frame):
    return np.fromiter((ord(cell[0]) for row in frame.rows() for cell in row), dtype=np.uint8)


def metric_row(raw, mapped, glyphs):
    result = light_metrics(raw, mapped)
    result["glyphs"] = dict(Counter(map(chr, glyphs)))
    result["ink_cells"] = int(np.count_nonzero(glyphs != 32))
    return result


def by_material(name, raw, mapped, glyphs, ids):
    result = {}
    for index in np.unique(ids):
        selected = ids == index
        labels = MATERIAL_NAMES.get(name, ("surface",))
        result[labels[index]] = metric_row(raw[selected], mapped[selected], glyphs[selected])
    return result


def color_map(width, height, occupied, raw, mapped):
    field = np.full((width * height, 3), (4, 7, 10), dtype=np.uint8)
    # Use square-root lightness for diagnostic legibility at low intensities.
    gray = (np.sqrt(mapped @ LUMA) * 220).astype(np.uint8)
    field[occupied] = gray[:, None]
    clipped = (raw > 1).any(axis=1)
    ceiling = (mapped >= 1).any(axis=1)
    indices = np.flatnonzero(occupied)
    field[indices[clipped & ceiling]] = (242, 112, 44)
    field[indices[clipped & ~ceiling]] = (35, 174, 201)
    return Image.fromarray(field.reshape(height, width, 3)).resize(
        (width * 4, height * 8), Image.Resampling.NEAREST)


def motion_stats(scene, frame, time, painter, crop, name):
    stills = []
    peak, shadow, clipped, churn = [], [], [], []
    previous = None
    for index in range(16):
        seconds = time + index / 30
        raw, mapped, _ = capture_lighting(scene, frame, seconds, shoulder=name == "C2")
        levels = np.percentile(mapped @ LUMA, (10, 99))
        shadow.append(float(levels[0]))
        peak.append(float(levels[1]))
        clipped.append(int(np.count_nonzero((mapped >= 1).any(axis=1))))
        glyphs = read_glyphs(frame)
        owners = scene._renderer._owners.copy()
        if previous is not None:
            before, old_owners = previous
            comparable = (owners == old_owners) & (before != 32) & (glyphs != 32)
            churn.append(int(np.count_nonzero(comparable & (before != glyphs))))
        previous = glyphs, owners
        if painter and index in (5, 6, 7, 8):
            stills.append((f"{name} | {seconds:.3f} s", preview(painter, frame).crop(crop)))
    return {"linear_luma_p99_by_frame": peak, "linear_luma_p10_by_frame": shadow,
            "ceiling_cells_by_frame": clipped,
            "median_same_owner_glyph_changes": median(churn)}, stills


def benchmark(scene, frame, variants, start):
    """Rotate order; give every mode the same diagnostic-seam overhead."""
    renderer = scene._renderer
    original_render = renderer.render
    measured_ns = 0

    def measured_render(*args, **kwargs):
        nonlocal measured_ns
        t0 = perf_counter_ns()
        original_render(*args, **kwargs)
        measured_ns = perf_counter_ns() - t0

    results = {mode: [] for mode in variants}
    modes = tuple(variants)
    with patch.object(renderer, "render", measured_render):
        for index in range(-5, 24):
            seconds = start + max(0, index) / 30
            order = index % len(modes)
            for name in modes[order:] + modes[:order]:
                use_tables(renderer, variants[name])
                scope, _ = trace_shader(renderer, shoulder=name == "C2")
                with scope:
                    t0 = perf_counter_ns()
                    scene.render_at(frame, seconds)
                    t1 = perf_counter_ns()
                    to_ansi(frame)
                    t2 = perf_counter_ns()
                if index >= 0:
                    results[name].append(((t1 - t0 - measured_ns) / 1e6, measured_ns / 1e6,
                                          (t2 - t1) / 1e6, (t2 - t0) / 1e6))
    return {mode: {stage: np.round(np.percentile(samples, (50, 95)), 3).tolist()
                   for stage, samples in zip(("geometry_ms", "renderer_ms", "ansi_ms", "total_ms"),
                                             zip(*values))}
            for mode, values in results.items()}


def compare_phase(scene, frame, timestamp, variants, baseline_sha, output_path, painter, name, crop):
    renderer = scene._renderer
    native, detail, diagnostic = [], [], []
    result = {}
    for mode, tables in variants.items():
        use_tables(renderer, tables)
        raw, mapped, ids = capture_lighting(scene, frame, timestamp, shoulder=mode == "C2")
        glyphs = read_glyphs(frame)
        occupied = np.isfinite(renderer._depth)
        ansi = to_ansi(frame)
        if mode == "baseline":
            if sha256(ansi).hexdigest() != baseline_sha:
                raise RuntimeError(f"M8.0 baseline changed for {name} at {timestamp}")
            baseline = raw.copy(), mapped.copy(), ids.copy(), renderer._depth.copy(), renderer._owners.copy(), glyphs
        else:
            np.testing.assert_array_equal(baseline[2], ids)
            np.testing.assert_array_equal(baseline[3], renderer._depth)
            np.testing.assert_array_equal(baseline[4], renderer._owners)
            if mode == "C2":
                np.testing.assert_array_equal(baseline[0], raw)
        measured = metric_row(raw, mapped, glyphs[occupied])
        measured["materials"] = by_material(name, raw, mapped, glyphs[occupied], ids)
        measured["glyph_changes_vs_baseline"] = int(np.count_nonzero(baseline[5] != glyphs))
        measured["visible_mask_changes_vs_baseline"] = int(np.count_nonzero((baseline[5] != 32) ^ (glyphs != 32)))
        measured["mapped_hue_delta_vs_baseline_p50_p95"] = list(hue_shift(baseline[1], mapped))
        measured["owners_and_depth_verified"] = True
        result[mode] = measured
        if output_path:
            (output_path / f"{name}-{mode}.ans").write_bytes(ansi)
            image = preview(painter, frame)
            native.append((mode, image))
            enlarged = image.crop(crop)
            detail.append((mode, enlarged.resize((enlarged.width * 2, enlarged.height * 2),
                                                  Image.Resampling.NEAREST)))
            diagnostic.append((mode, color_map(frame.width, frame.height, occupied, raw, mapped)))
    if output_path:
        columns = len(variants)
        sheet(native, output_path / f"{name}.png", columns)
        sheet(detail, output_path / f"{name}-detail.png", columns)
        if name in ("torus-3d", "christmas-m4", "rose-bouquet"):
            sheet(diagnostic, output_path / f"{name}-highlight-map.png", columns)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    base = json.loads(Path("captures/m8-baseline/manifest.json").read_text(encoding="utf-8"))
    hashes = {(entry["scene"], entry["seconds"]): entry["sha256"]
              for entry in base["phases"] if tuple(entry["grid"]) == GRID}
    painter = GlyphImage(15, font=args.font)
    report = {"grid": GRID, "font": painter._font.getname(), "cell_pixels": [painter.cell_width, painter.cell_height],
              "glow": 0, "shoulder_knee": .82, "scenes": {}}
    for name, (phases, start, crop) in PHASES.items():
        print(f"Measuring {name}", flush=True)
        scene = ANIMATIONS[name](**scene_options(name))
        renderer = scene._renderer
        frame = Framebuffer(*GRID)
        variants = {"baseline": material_tables(renderer, {})}
        if name == "torus-3d":
            variants["C1-specular"] = material_tables(renderer, TORUS_SPECULAR)
        variants["C1"] = material_tables(renderer, MATERIAL_TRIALS[name])
        variants["C2"] = variants["baseline"]
        block = report["scenes"][name] = {"capture_settings": scene_options(name), "phases": {}, "motion": {}}
        block["timings"] = benchmark(scene, frame, variants, start)
        for index, timestamp in enumerate(phases):
            path = args.output if index == 0 else None
            block["phases"][str(timestamp)] = compare_phase(scene, frame, timestamp, variants,
                                                           hashes[name, timestamp], path, painter, name, crop)
        panels = []
        for mode, materials in variants.items():
            use_tables(renderer, materials)
            presentation = painter if name in ("torus-3d", "christmas-m4", "rose-bouquet") else None
            stats, stills = motion_stats(scene, frame, start, presentation, crop, mode)
            block["motion"][mode] = stats
            panels.extend(stills)
            capture_lighting(scene, frame, phases[0], shoulder=mode == "C2")
            reference = (args.output / f"{name}-{mode}.ans").read_bytes()
            if to_ansi(frame) != reference:
                raise RuntimeError(f"Absolute-time replay changed output for {name} ({mode})")
        if panels:
            sheet(panels, args.output / f"{name}-motion.png", 4)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
