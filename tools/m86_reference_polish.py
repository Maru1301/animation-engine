"""Reproduce independent M8.6-R glow, finite flare, and material-light studies."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image, ImageDraw

from terminal_animation.animations import christmas_m4_geometry as christmas_ink
from terminal_animation.animations import rose_geometry as rose_ink
from terminal_animation.animations.m8_vibrancy import sweep
from terminal_animation.animations.rose_m8_petals import PETAL_LIP
from terminal_animation.animations.sparkle_effects import BLUSH, GOLD, HONEY, HighlightSweep, Timing
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from tools import m84_review
from tools.m8_baseline import GRID, sheet, to_ansi
from tools.m86_review import BOLD, PORTRAIT, SCENES


REFERENCE = "_m86_production"
BASELINE = "61b9917"
VARIANTS = {"a": ("baseline", "single", "tight", "dual"),
            "b": ("baseline", "finite"), "c": ("baseline", "local")}
LABELS = {"baseline": "M8.6 / zero glow", "single": "M8.6 / existing single scale",
          "tight": "Selected emitters / tight", "dual": "Selected emitters / tight + wide",
          "finite": "Finite star flares / zero glow", "local": "Local material highlights / zero glow"}
WINDOWS = {"christmas": (5.12, 6.27, 8.77, 14.96), "rose": (4.52, 10.56, 7.91, 15.78)}
SEQUENCE_STARTS = {"christmas": (4.63, 5.58, 8.12), "rose": (4.02, 9.95, 7.22)}
LENGTHS = {"christmas": 25, "rose": 18}


def region_points(part):
    return np.arange(part.start, part.stop)


def material_study(scene, key):
    """Build trial sweeps over the existing sampled surface and stable material IDs."""
    work = scene._work
    regions = scene._regions
    ids = work.material_ids
    if key == "christmas":
        motif = (
            (region_points(regions["star"]), Timing(5.79, .91, 5.30), 1.10, HONEY, .36),
            (np.flatnonzero(ids == christmas_ink.BAUBLE), Timing(5.67, 1.35, 6.86), .91, (1., .38, .31), .23),
            (scene._garland, Timing(8.23, 1.12, 7.51), 1.04, GOLD, .25),
        )
        for index in range(len([name for name in regions if isinstance(name, int)])):
            candidates = region_points(regions[index])
            face = candidates[np.isin(ids[candidates], (christmas_ink.FACE, christmas_ink.BEVEL))]
            if len(face):
                motif += ((face, Timing(5.65 + .082 * index, .70, 6.86), .66, HONEY, .35),)
    else:
        lips = np.concatenate([region_points(regions[i]) for i in range(len(scene._rigs))])
        lips = lips[ids[lips] == PETAL_LIP]
        local = work.source.positions[lips]
        lips = lips[(local[:, 2] > np.percentile(local[:, 2], 64)) &
                    (local[:, 1] > np.percentile(local[:, 1], 35))]
        ribbon = region_points(regions["ribbon"])
        ribbon = ribbon[ids[ribbon] == rose_ink.RIBBON]
        title = region_points(regions["title"])
        title = title[np.isin(ids[title], (rose_ink.GOLD, rose_ink.EDGE))]
        motif = ((lips, Timing(7.28, 1.28, 5.45), 1.10, BLUSH, .20),
                 (ribbon, Timing(7.30, 1.17, 5.48), 1.38, BLUSH, .21),
                 (title, Timing(7.39, 1.05, 7.87), .69, HONEY, .19))
    glints = [sweep(work, points, timing, peak, color=color, width=width)
              for points, timing, peak, color, width in motif if len(points)]
    if key == "rose":
        for i, anchor in enumerate(scene._anchors):
            part = region_points(regions[i])
            distance = np.linalg.norm(work.source.positions[part] - work.source.positions[anchor], axis=1)
            dew = part[(ids[part] == PETAL_LIP) & (distance < .052)]
            glints.append(HighlightSweep(dew, np.full(len(dew), .5), Timing(7.53 + .13 * i, .47, 5.71),
                                         (.96, .60, .70), .50, 1.68))
    return glints


def install_material_study(scene, key):
    render = scene._renderer.render
    glints = material_study(scene, key)

    def highlighted(work, *args, seconds=0, **kwargs):
        active = [glint for glint in glints if 0 < glint.timing.age(seconds) < glint.timing.life]
        originals = [(glint.indices, work.colors[glint.indices].copy()) for glint in active]
        try:
            for glint in active:
                glint.apply(work, seconds)
            return render(work, *args, seconds=seconds, **kwargs)
        finally:
            for indices, colors in originals:
                work.colors[indices] = colors

    scene._renderer.render = highlighted
    return scene


def scene_for(key, variant):
    options = {"quality": "high", "finite_flares": variant == "finite"}
    if key == "christmas":
        options["adaptive"] = False
    scene = SCENES[key](**options)
    return install_material_study(scene, key) if variant == "local" else scene


def selected_emitters(scene, frame, key):
    """Select visible bright cores from actual depth winners. A hidden emitter contributes nothing."""
    work, regions = scene._work, scene._regions
    part = regions["luminous"]
    owners = scene._renderer._owners
    cores = np.asarray(scene._sparkles.star_slots) + part.start
    mask = np.isin(owners, cores)
    if key == "christmas":
        bulbs = regions["bulb"]
        mask |= (owners >= bulbs.start) & (owners < bulbs.stop)
        crown = regions["star"]
        crown_cells = np.flatnonzero((owners >= crown.start) & (owners < crown.stop))
        for cell in crown_cells:
            point = work.positions[owners[cell]]
            if point[1] > 6.05 and abs(point[0]) < .17:
                mask[cell] = True
    selected = {}
    for index in np.flatnonzero(mask):
        row, column = divmod(int(index), frame.width)
        char, color = frame.get(column, row)[:2]
        if char == " " or max(color) < 152:
            continue
        owner = owners[index]
        energy = float(work.colors[owner].max())
        if energy > .24:
            selected[(column, row)] = min(1., (energy - .24) * 1.9)
    return selected


def painter_for(variant):
    gain = {"single": .50, "tight": .76, "dual": .76}.get(variant, 0)
    return GlyphImage(12, font=BOLD, glow=gain)


def present(scene, frame, painter, key, variant):
    if variant in ("tight", "dual"):
        emitters = selected_emitters(scene, frame, key)
        return painter.render(frame, PORTRAIT, emissive=emitters, wide_glow=.62 if variant == "dual" else 0)
    return painter.render(frame, PORTRAIT)


def specimen_metrics(frame, scene, key):
    owners = scene._renderer._owners
    valid = np.flatnonzero(owners < len(scene._work.positions))
    group = scene._regions["luminous"]
    owners = owners[valid]
    mat = scene._work.material_ids[owners]
    ink = [frame.get(int(cell % frame.width), int(cell // frame.width)) for cell in valid]
    chars = np.asarray([entry[0] for entry in ink])
    rgb = np.asarray([entry[1] or (0, 0, 0) for entry in ink]).reshape(-1, 3)
    effect = (owners >= group.start) & (owners < group.stop) & (chars != " ")
    if key == "christmas":
        targets = {"crown": (christmas_ink.STAR,), "decorations": (christmas_ink.GARLAND, christmas_ink.BAUBLE),
                   "greeting": (christmas_ink.FACE, christmas_ink.BEVEL, christmas_ink.SIDE)}
    else:
        targets = {"petals": (PETAL_LIP,), "ribbon": (rose_ink.RIBBON,),
                   "greeting": (rose_ink.GOLD, rose_ink.EDGE)}
    scores = {}
    luminance = rgb @ np.array((.2126, .7152, .0722))
    for label, materials in targets.items():
        mask = np.isin(mat, materials) & (chars != " ")
        scores[label] = dict(cells=int(mask.sum()), white=int(np.count_nonzero(mask & (rgb.min(axis=1) >= 250))),
                             luma_p90=float(np.percentile(luminance[mask], 90)) if mask.any() else None)
    return dict(visible_effect_cells=int(effect.sum()), rays=int(np.count_nonzero(effect & np.isin(chars, ("|", "-")))),
                selected_emitters=len(selected_emitters(scene, frame, key)), **scores)


def capture(output):
    results = {}
    with ZipFile(output / "native-ansi.zip", "w", ZIP_DEFLATED) as archive:
        for key, moments in WINDOWS.items():
            for experiment, variants in VARIANTS.items():
                scenes = [scene_for(key, variant) for variant in variants]
                painters = [painter_for(variant) for variant in variants]
                panels, crops = [], []
                for t in moments:
                    baseline_ansi, base_image = None, None
                    for scene, painter, variant in zip(scenes, painters, variants):
                        frame = Framebuffer(*painter.grid_size(*PORTRAIT))
                        scene.render_at(frame, t)
                        image = present(scene, frame, painter, key, variant)
                        native = Framebuffer(*GRID)
                        metrics = specimen_metrics(frame, scene, key)
                        scene.render_at(native, t)
                        ansi = to_ansi(native)
                        baseline_ansi = ansi if variant == "baseline" else baseline_ansi
                        if experiment == "a":
                            assert ansi == baseline_ansi
                        archive.writestr(f"{key}/{experiment}/{t:.2f}-{variant}.ans", ansi)
                        path = f"{key}-{experiment}-{t:.2f}-{variant}"
                        image.save(output / f"{path}.png")
                        panels.append((f"{t:.2f}s | {LABELS[variant]}",
                                       image.resize((324, 576), Image.Resampling.LANCZOS)))
                        if variant == "baseline":
                            base_image = np.asarray(image, dtype=np.int16)
                        delta = np.asarray(image, dtype=np.int16) - base_image
                        changed = np.abs(delta).max(axis=2)
                        if variant != "baseline":
                            focus = np.where(changed > 5)
                            if len(focus[0]):
                                y, x = (int(np.median(axis)) for axis in focus)
                                x, y = min(900, max(180, x)), min(1760, max(160, y))
                                box = (x-180, y-160, x+180, y+160)
                                for detail, ink in (("Baseline", Image.fromarray(base_image.astype(np.uint8))),
                                                    (variant, image)):
                                    crops.append((f"{t:.2f}s | {detail}",
                                                  ink.crop(box).resize((432, 384), Image.Resampling.NEAREST)))
                        metrics["pixel_change_over_5"] = int(np.count_nonzero(changed > 5))
                        metrics["max_pixel_increase"] = int(delta.max())
                        results[path] = metrics
                sheet(panels, output / f"{key}-{experiment}-reduced.jpg", len(variants))
                if crops:
                    sheet(crops, output / f"{key}-{experiment}-detail.png", 2)
    aligned = []
    for key, seconds, box in (("christmas", 6.27, (445, 427, 645, 627)),
                              ("rose", 10.56, (30, 574, 230, 774))):
        for variant in VARIANTS["a"]:
            with Image.open(output / f"{key}-a-{seconds:.2f}-{variant}.png") as image:
                crop = image.crop(box).resize((244, 244), Image.Resampling.NEAREST)
                aligned.append((f"{key} | {variant}", crop))
    sheet(aligned, output / "a-aligned-emitter-crops.png", 4)
    return results


def motion(output, ffmpeg):
    stages = {}
    tile = 324, 576
    for key in SCENES:
        for experiment, variants in VARIANTS.items():
            painters = [painter_for(name) for name in variants]
            scenes = [scene_for(key, name) for name in variants]
            frames = [Framebuffer(*p.grid_size(*PORTRAIT)) for p in painters]
            image = Image.new("RGB", (tile[0]*len(scenes), tile[1]+28), "#191d23")
            label = ImageDraw.Draw(image)
            for i, name in enumerate(variants):
                label.text((i*tile[0]+8, 6), LABELS[name], fill="white")
            # Two 24 fps windows show a quiet passage and this experiment's strongest event.
            begin = SEQUENCE_STARTS[key][0], SEQUENCE_STARTS[key][2 if experiment == "c" else 1]
            path = output / f"{key}-{experiment}-motion.mp4"
            cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", f"{image.width}x{image.height}", "-r", "24", "-i", "pipe:0",
                   "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", str(path)]
            with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
                for start in begin:
                    for index in range(32):
                        t = start + index / 24
                        for column, (variant, scene, frame, painter) in enumerate(zip(variants, scenes, frames, painters)):
                            scene.render_at(frame, t)
                            src = present(scene, frame, painter, key, variant)
                            image.paste(src.resize(tile, Image.Resampling.LANCZOS), (column*tile[0], 28))
                        encoder.stdin.write(image.tobytes())
                encoder.stdin.close()
                if encoder.wait():
                    raise RuntimeError(f"Could not encode {path}")
            verified = subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(path),
                                       "-progress", "pipe:1", "-f", "null", "-"],
                                      capture_output=True, text=True, check=True)
            count = int(re.findall(r"^frame=(\d+)$", verified.stdout, re.MULTILINE)[-1])
            assert count == 64
            scenesamples = []
            for index in (8, 24, 42, 51, 62):
                data = subprocess.check_output([ffmpeg, "-v", "error", "-i", str(path), "-vf",
                                                f"select=eq(n\\,{index})", "-frames:v", "1",
                                                "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
                scenesamples.append((f"Decoded frame {index}", Image.frombytes("RGB", image.size, data)))
            sheet(scenesamples, output / f"{key}-{experiment}-motion-frames.jpg", 1)
            stages[path.name] = dict(windows=begin, frames=count, fps=24, tile=tile)
    return stages


def benchmark():
    results = {}
    for key in SCENES:
        for experiment, variants in VARIANTS.items():
            scenes = [scene_for(key, name) for name in variants]
            painters = [painter_for(name) for name in variants]
            frames = [Framebuffer(*p.grid_size(*PORTRAIT)) for p in painters]
            trials = {name: [] for name in variants}
            with ExitStack() as stack:
                clocks = [[0] for _ in scenes]
                for scene, clock in zip(scenes, clocks):
                    renderer = scene._renderer.render

                    def timed(*args, call=renderer, timer=clock, **kwargs):
                        start = perf_counter_ns()
                        call(*args, **kwargs)
                        timer[0] = perf_counter_ns() - start

                    stack.enter_context(patch.object(scene._renderer, "render", timed))
                for repeat in range(3):
                    order = list(range(len(variants)))
                    if repeat % 2:
                        order.reverse()
                    for index in order:
                        name, scene, painter, frame = variants[index], scenes[index], painters[index], frames[index]
                        samples = []
                        for i in range(-3, 20):
                            anchor = WINDOWS[key][0 if i % 2 == 0 else (2 if experiment == "c" else 1)]
                            t = anchor + (max(i, 0)//2 - 4)/24
                            started = perf_counter_ns()
                            scene.render_at(frame, t)
                            middle = perf_counter_ns()
                            present(scene, frame, painter, key, name)
                            end = perf_counter_ns()
                            if i >= 0:
                                render = clocks[index][0]
                                samples.append(((middle-started-render)/1e6, render/1e6, (end-middle)/1e6,
                                                (end-started)/1e6))
                        stages = ("scene_geometry_and_effects_ms", "renderer_and_material_study_ms",
                                  "presentation_ms", "total_ms")
                        trials[name].append({stage: np.percentile(col, (50, 95)).round(3).tolist()
                                             for stage, col in zip(stages, zip(*samples))})
            results[f"{key}-{experiment}"] = trials
    return results


def timeline(output, reference):
    checks = {}
    for key in SCENES:
        names = "baseline", "finite", "local"
        for name in names:
            for size in (GRID, painter_for("baseline").grid_size(*PORTRAIT)):
                old = m84_review.make_scene(key, "high", reference)
                scene = scene_for(key, name)
                reference_frame, frame = Framebuffer(*size), Framebuffer(*size)
                captures = {}
                title = old._regions["title"] if key == "rose" else slice(
                    old._regions[0].start, max(part.stop for label, part in old._regions.items()
                                              if isinstance(label, int)))
                title_differences, peak_changes, peak_index = 0, 0, 0
                geometry = old._regions["luminous"].start
                # Include the complete timeline at 24 fps on the native ANSI grid and
                # distributed portrait checks plus explicit early/late seeks.
                stride = 1 if size == GRID else 12
                for index in range(0, LENGTHS[key]*24, stride):
                    seconds = index / 24
                    old.render_at(reference_frame, seconds)
                    scene.render_at(frame, seconds)
                    if name == "baseline":
                        assert to_ansi(reference_frame) == to_ansi(frame), (key, size, index)
                    np.testing.assert_array_equal(old._work.positions[:geometry], scene._work.positions[:geometry])
                    np.testing.assert_array_equal(old._work.normals[:geometry], scene._work.normals[:geometry])
                    before, after = old._renderer._owners, scene._renderer._owners
                    title_cell = (before >= title.start) & (before < title.stop)
                    changed = int(np.count_nonzero(title_cell & (before != after)))
                    title_differences += changed
                    if changed > peak_changes:
                        peak_changes, peak_index = changed, index
                    if name == "local":
                        np.testing.assert_array_equal(before, after)
                    if index in (0, 24, 120, 144, 240, 300, 360):
                        captures[index] = sha256(to_ansi(frame)).hexdigest()
                for index in reversed(captures):
                    scene.render_at(frame, index / 24)
                    assert sha256(to_ansi(frame)).hexdigest() == captures[index], (key, name, size, index)
                checks[f"{key}-{name}-{size[0]}x{size[1]}"] = dict(step_frames=stride, seek_hashes=captures,
                    frames_checked=len(range(0, LENGTHS[key]*24, stride)), original_geometry_matches=True,
                    title_winner_changes=title_differences, max_title_changes_per_frame=peak_changes,
                    max_title_changes_seconds=peak_index / 24)
                if peak_changes and size == GRID:
                    painter = painter_for("baseline")
                    canvas = (size[0] * painter.cell_width, size[1] * painter.cell_height)
                    seconds = peak_index / 24
                    old.render_at(reference_frame, seconds)
                    scene.render_at(frame, seconds)
                    sheet([(f"{seconds:.3f}s | {label}", painter.render(cells, canvas))
                           for label, cells in (("M8.6", reference_frame), (LABELS[name], frame))],
                          output / f"{key}-{name}-native-title-depth.png", 1)
        phases = [1., 3., 5., 7., 9., 11., 13., 15., 17.]
        if key == "christmas":
            phases.extend((19., 21., 23., 24.5))
        painter = painter_for("baseline")
        panels = []
        scenes = [scene_for(key, name) for name in names]
        for t in phases:
            for name, scene in zip(names, scenes):
                frame = Framebuffer(*painter.grid_size(*PORTRAIT))
                scene.render_at(frame, t)
                image = present(scene, frame, painter, key, "baseline")
                panels.append((f"{t:.1f}s | {LABELS[name]}", image.resize((225, 400), Image.Resampling.LANCZOS)))
        sheet(panels, output / f"{key}-timeline.jpg", 6)
    return {"reference": BASELINE, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stills", "motion", "performance", "timeline", "regression"))
    parser.add_argument("--output", type=Path, default=Path("captures/m8.6-reference-polish"))
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    options = parser.parse_args()
    options.output.mkdir(parents=True, exist_ok=True)
    if options.mode in ("timeline", "regression"):
        if not options.reference or not (options.reference / REFERENCE).is_dir():
            parser.error(f"A reference directory containing {REFERENCE} is required")
        sys.path.insert(0, str(options.reference))
    if options.mode == "stills":
        report = capture(options.output)
    elif options.mode == "motion":
        report = motion(options.output, options.ffmpeg)
    elif options.mode == "performance":
        report = benchmark()
    elif options.mode == "timeline":
        report = timeline(options.output, REFERENCE)
    else:
        report = m84_review.controls(options.output, REFERENCE)
    (options.output / f"{options.mode}.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
