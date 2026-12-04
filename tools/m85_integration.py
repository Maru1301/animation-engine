"""Capture matched M8.5 integration stills, regressions and performance."""

import argparse
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image

from terminal_animation.animations.rose_hybrid_tea import BLOOM_DURATION, HybridTeaWorkspace, hybrid_tea_rig
from terminal_animation.animations.rose_m8 import PETAL_RAMP, RoseBouquetM8
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.graphics3d.deform import PointWorkspace, Transform
from terminal_animation.graphics3d.points import PointRenderer
from tools.m8_baseline import preview, sheet, to_ansi
from tools.m84_review import (GRID, PORTRAIT, MOTION, REGRESSION_PHASES, SCENES, benchmark, controls,
                              make_scene, verify_exports)
from tools.m85_palettes import CHRISTMAS_FAMILIES, LIGHTS, ROSE_FAMILIES, christmas_materials, rose_materials
from tools.m85_petals import flower
from tools.m85_review import HIGH_GRID, camera_for, light_stats


REFERENCE = "_m84_production"
BACKGROUND_MATERIAL = -1
WINDOWS = {"christmas": (*MOTION["christmas"], 23.95), "rose": (*MOTION["rose"], 10.2)}


def thumbnail(image, size):
    return image.resize(size, Image.Resampling.LANCZOS)


def paint_frame(scene, painter, canvas, seconds):
    frame = Framebuffer(*painter.grid_size(*canvas))
    scene.render_at(frame, seconds)
    return frame, painter.render(frame, canvas)


def measurements(scene, frame, key):
    owners, ids = scene._renderer._owners, scene._work.material_ids
    palette = np.full(len(owners), BACKGROUND_MATERIAL, dtype=int)
    valid = owners < len(ids)
    palette[valid] = ids[owners[valid]]
    families = CHRISTMAS_FAMILIES if key == "christmas" else ROSE_FAMILIES
    result = light_stats(frame, palette, families)
    subject = np.isin(palette, families["pine" if key == "christmas" else "petal"])
    glyphs = np.asarray([cell[0] for row in frame.rows() for cell in row]).reshape(frame.height, frame.width)
    mask = subject.reshape(glyphs.shape) & (glyphs != " ")
    pairs = mask[:, :-1] & mask[:, 1:]
    result["subject_horizontal_same_glyph_fraction"] = float(np.mean((glyphs[:, :-1] == glyphs[:, 1:])[pairs]))
    return result


@contextmanager
def omit_bouquet_effects(scene):
    render = scene._renderer.render
    regions = [scene._regions[name] for name in scene._regions
               if isinstance(name, str) and (name in ("title", "stars") or name.startswith("fall"))]

    def render_without_effects(cloud, *args, **kwargs):
        original = [cloud.positions[part].copy() for part in regions]
        for part in regions:
            cloud.positions[part] = 0, 0, 30
        try:
            render(cloud, *args, **kwargs)
        finally:
            for part, points in zip(regions, original):
                cloud.positions[part] = points

    with patch.object(scene._renderer, "render", render_without_effects):
        yield


def brightness_rows(output, key, old, new):
    seconds = SCENES[key][3]
    renderer = new._renderer
    style_a = (christmas_materials if key == "christmas" else rose_materials)(old._renderer.materials, "a")
    base_light = LIGHTS[key]["a"]
    # Separate the paint, ambient light, local material responses, and glyph ramps.
    ambient = (.40, .48, .43) if key == "christmas" else (.48, .46, .47)
    old_ramps = [replace(material, glyphs=base.glyphs) for material, base in zip(renderer.materials, style_a)]
    final_light = replace(base_light, ambient=ambient,
                          directional=(1, .98, .88) if key == "christmas" else (1, .98, .86),
                          to_light=(-.66, .64, .40) if key == "christmas" else (-.69, .65, .38))
    looks = (("Style A response", style_a, base_light),
             ("Ambient fill only", style_a, replace(base_light, ambient=ambient)),
             ("Refined lights, original ramps", old_ramps, final_light),
             ("Final lighting and ramps", None, final_light))
    painter = GlyphImage(12)
    panels, report = [], {}
    with ZipFile(output / f"{key}-brightness-ansi.zip", "w", ZIP_DEFLATED) as archive:
        for name, materials, lighting in looks:
            trial = renderer if materials is None else PointRenderer(materials, lighting=lighting, background=renderer.background)
            with patch.object(new, "_renderer", trial):
                frame, image = paint_frame(new, painter, PORTRAIT, seconds)
                archive.writestr(f"{name}.ans", to_ansi(frame))
                report[name] = measurements(new, frame, key)
                panels.append((name, thumbnail(image, (405, 720))))
                if name == "Style A response":
                    image.save(output / f"{key}-integrated-style-a.png")
    sheet(panels, output / f"{key}-brightness.jpg", 4)

    presentations = [("Consolas 12 px / regular", painter),
                     ("Consolas 12 px / glow .16", GlyphImage(12, glow=.16)),
                     ("Consolas 15 px / regular", GlyphImage(15))]
    bold = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "consolab.ttf"
    if bold.is_file():
        presentations.insert(1, ("Consolas 12 px / bold", GlyphImage(12, font=bold)))
    panels = []
    coverage = {}
    for title, glyph_image in presentations:
        frame, image = paint_frame(new, glyph_image, PORTRAIT, seconds)
        grid = glyph_image.grid_size(*PORTRAIT)
        chars = [cell[0] for row in frame.rows() for cell in row if cell[0] != " "]
        density = {char: float(np.asarray(glyph_image._mask(char)).mean()) / 255 for char in set(chars)}
        coverage[title] = {"grid": grid, "mean_ink_fraction_per_visible_cell": float(np.mean([density[c] for c in chars]))}
        panels.append((f"{title} | {grid[0]} x {grid[1]}", thumbnail(image, (405, 720))))
    sheet(panels, output / f"{key}-presentation.jpg", len(panels))
    report["presentation_coverage"] = coverage
    return report


def isolated_rose(output):
    scene = make_scene("rose")
    painter = GlyphImage(12)
    camera = camera_for("quarter", HIGH_GRID, 2)
    eye = np.array((camera.eye.x, camera.eye.y, camera.eye.z), dtype=np.float32)
    rig = hybrid_tea_rig("high", "scarlet", 517)
    work = PointWorkspace(rig.cloud)
    evaluator = HybridTeaWorkspace(len(rig.cloud.positions))
    panels = []
    for progress, label in ((0., "Closed bud"), (.54, "Opening"), (1., "Mature Hybrid Tea")):
        target = Framebuffer(*HIGH_GRID)
        evaluator.evaluate(rig, progress * BLOOM_DURATION, Transform.from_pose(), work, slice(None), eye)
        scene._renderer.render(work, camera, target)
        image = preview(painter, target)
        if progress == 1:
            image.save(output / "isolated-hybrid-tea.png")
        panels.append((label, thumbnail(image, (405, 495))))
    sheet(panels, output / "isolated-hybrid-tea-stages.jpg", 3)
    with Image.open(Path("captures/m8.5/rose-b-quarter-high.png")) as reference:
        compare = [("Selected M8.5 prototype", thumbnail(reference, (504, 616))),
                   ("Production cache and palette", thumbnail(image, (504, 616)))]
        sheet(compare, output / "hybrid-tea-reference-comparison.jpg", 2)


def rose_ramp_study(output):
    painter = GlyphImage(12)
    panels, rates = [], {}
    ramps = (("Initial", " .,:;irovuxsXz2A3#@"), ("Longer", " .,:;irvcoxtsuXz2S3aAhM#@"),
             ("Selected rounded ramp", PETAL_RAMP), ("Open", " .,:;ilrvx+cotusXz2a3#@"))
    for name, ramp in ramps:
        scene = RoseBouquetM8(quality="high", ramp=ramp)
        frame, image = paint_frame(scene, painter, PORTRAIT, SCENES["rose"][3])
        rates[name] = measurements(scene, frame, "rose")["subject_horizontal_same_glyph_fraction"]
        crop = image.crop((95, 330, 980, 1080))
        panels.append((name, thumbnail(crop, (531, 450))))
    sheet(panels, output / "rose-ramp-detail.jpg", 2)
    return rates


def stills(output):
    metrics = {}
    painter = GlyphImage(12)
    for key, (_, _, _, seconds, _) in SCENES.items():
        old, new = make_scene(key, package=REFERENCE), make_scene(key)
        metrics[key] = brightness_rows(output, key, old, new)
        for layout, canvas in (("portrait", PORTRAIT), ("landscape", (1280, 720))):
            size = (405, 720) if layout == "portrait" else (640, 360)
            _, old_image = paint_frame(old, painter, canvas, seconds)
            _, final_image = paint_frame(new, painter, canvas, seconds)
            final_image.save(output / f"{key}-{layout}.png")
            panels = [("M8.4", thumbnail(old_image, size)), ("Integrated", thumbnail(final_image, size))]
            if key == "rose":
                with omit_bouquet_effects(new):
                    _, clean = paint_frame(new, painter, canvas, seconds)
                clean.save(output / f"rose-flowers-only-{layout}.png")
                panels.append(("Integrated, typography and particles hidden", thumbnail(clean, size)))
            sheet(panels, output / f"{key}-{layout}-comparison.jpg", len(panels))
            if layout == "portrait":
                box = (185, 510, 895, 1120) if key == "christmas" else (118, 355, 962, 925)
                detail = [(name, image.crop(box).resize((840, 664), Image.Resampling.NEAREST))
                          for name, image in (("M8.4", old_image), ("Integrated", final_image))]
                sheet(detail, output / f"{key}-detail.jpg", 2)
    isolated_rose(output)
    metrics["rose_ramp_comparison"] = rose_ramp_study(output)
    return metrics


def morphology():
    positions, angles, timings = [], [], [[], []]
    for seed in (517, 548, 579, 610, 641):
        rig = hybrid_tea_rig("high", "scarlet", seed)
        work = PointWorkspace(rig.cloud)
        workspace = HybridTeaWorkspace(len(rig.cloud.positions))
        eye = np.array((0., 1.2, 4.5), np.float32)
        transform = Transform.from_pose()
        for i in range(25):
            progress = i / 24
            start = perf_counter_ns()
            reference = flower.__wrapped__("b", progress, seed)
            exact, exact_count = reference.cloud, reference.petal_samples
            middle = perf_counter_ns()
            workspace.evaluate(rig, progress * BLOOM_DURATION, transform, work, slice(None), eye)
            end = perf_counter_ns()
            timings[0].append((middle - start) / 1e6)
            timings[1].append((end - middle) / 1e6)
            direct = exact.positions[:exact_count]
            positions.extend(np.linalg.norm(direct - work.positions[:exact_count], axis=1))
            cosine = np.abs(np.einsum("ij,ij->i", exact.normals[:exact_count], work.normals[:exact_count]))
            angles.extend(np.degrees(np.arccos(np.minimum(1, cosine))))
    angles = np.asarray(angles)
    return {"poses_checked": 125, "position_error_p95_max": np.percentile(positions, (95, 100)).tolist(),
            "normal_angle_degrees_p95_max": np.percentile(angles, (95, 100)).tolist(),
            "normal_samples": len(angles), "normals_more_than_ten_degrees": int(np.count_nonzero(angles > 10)),
            "per_head_ms_p50_p95": {name: np.percentile(times, (50, 95)).tolist()
                                    for name, times in zip(("analytical", "cached"), timings)}}


def golden_burst(output):
    scene = make_scene("christmas")
    painter = GlyphImage(12)
    frame = Framebuffer(*painter.grid_size(*PORTRAIT))
    region = scene._regions["spark"]
    peak_count, peak_time = 0, 0.
    for index in range(7 * 24, 10 * 24):
        seconds = index / 24
        scene.render_at(frame, seconds)
        colors = scene._work.colors[region]
        scale = colors[:, :1] / scene._accents.burst_color[0]
        is_gold = (scale[:, 0] > 0) & np.isclose(colors, scale * scene._accents.burst_color, atol=1e-6).all(axis=1)
        indices = region.start + np.flatnonzero(is_gold)
        count = int(np.count_nonzero(np.isin(scene._renderer._owners, indices)))
        if count > peak_count:
            peak_count, peak_time = count, seconds
    if peak_count == 0:
        raise AssertionError("No staged gold sparks owned a cell during the first burst")
    panels = []
    for seconds in (7.5, peak_time, 9.75):
        _, image = paint_frame(scene, painter, PORTRAIT, seconds)
        panels.append((f"{seconds:.3f} s", image.crop((95, 630, 985, 1330)).resize((534, 420), Image.Resampling.LANCZOS)))
    sheet(panels, output / "christmas-gold-burst.jpg", 3)
    return {"peak_time_seconds": peak_time, "visible_gold_burst_cells": peak_count}


def regression(output):
    result = {}
    painter = GlyphImage(15)
    with ZipFile(output / "integrated-native-ansi.zip", "w", ZIP_DEFLATED) as archive:
        for key, (_, _, _, hero, _) in SCENES.items():
            scene = make_scene(key)
            frame = Framebuffer(*GRID)
            panels = []
            scene.render_at(frame, hero)
            expected = to_ansi(frame)
            for seconds, label in REGRESSION_PHASES[key]:
                scene.render_at(frame, seconds)
                panels.append((f"{label} | {seconds:.2f} s", thumbnail(preview(painter, frame), (576, 352))))
                archive.writestr(f"{key}/phase-{seconds:.2f}.ans", to_ansi(frame))
            sheet(panels, output / f"{key}-phases.jpg", 3)
            for window, start in enumerate(WINDOWS[key], 1):
                sequence = []
                for index in range(16):
                    seconds = start + index / 30
                    scene.render_at(frame, seconds)
                    archive.writestr(f"{key}/take-{window}/frame-{index:03}.ans", to_ansi(frame))
                    if index in (0, 1, 2, 15):
                        sequence.append((f"{seconds:.3f} s", thumbnail(preview(painter, frame), (576, 352))))
                sheet(sequence, output / f"{key}-motion-{window}.jpg", 4)
            scene.render_at(Framebuffer(80, 28), .75)
            scene.render_at(frame, hero)
            if to_ansi(frame) != expected:
                raise AssertionError(f"{key} hero differs after resize and seek")
            result[key] = {"hero_sha256": sha256(expected).hexdigest(), "motion_frames": 16 * len(WINDOWS[key])}
    result["historical_controls"] = controls(output, REFERENCE)
    result["golden_burst"] = golden_burst(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("mode", choices=("stills", "regression", "performance", "exports"))
    parser.add_argument("--reference", type=Path, help="parent of _m84_production from revision 0612643")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--scene", choices=tuple(SCENES), help="regenerate a single portrait export")
    args = parser.parse_args()
    if args.mode != "exports":
        if args.reference is None or not (args.reference / REFERENCE).is_dir():
            parser.error("supply --reference with the M8.4 production package")
        sys.path.insert(0, str(args.reference.resolve()))
    args.output.mkdir(parents=True, exist_ok=True)
    if args.mode == "stills":
        result = stills(args.output)
    elif args.mode == "regression":
        result = regression(args.output)
    elif args.mode == "performance":
        result = {"cached_morphology": morphology(), "scenes": {key: benchmark(key, REFERENCE) for key in SCENES}}
    else:
        output_json = args.output / "exports.json"
        prior = json.loads(output_json.read_text(encoding="utf-8"))["videos"] if args.scene and output_json.is_file() else {}
        result = verify_exports(args.output, args.ffmpeg, args.scene)
        result["videos"] = {**prior, **result["videos"]}
    (args.output / f"{args.mode}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
