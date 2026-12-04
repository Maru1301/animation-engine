"""Reproduce M8.4 diagnostics, comparisons, and interleaved headless timings."""

import argparse
import importlib
import json
import platform
import re
import subprocess
import sys
from collections import Counter
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image, __version__ as pillow_version

from benchmarks.benchmark import ByteCounter
from terminal_animation.animations import ANIMATIONS
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.graphics3d.math3d import Vec3
from terminal_animation.renderer import TerminalRenderer
from tools.m8_baseline import GRID, WINDOWS, preview, scene_options, sheet, snapshot, to_ansi
from tools.m81_coverage import cloud as torus_cloud, viewport_samples


PORTRAIT = (1080, 1920)
FONTS = (15, 12, 10, 8)
GRIDS = ((80, 28), GRID, (240, 80))
SCENES = {
    "christmas": ("christmas-m8", "christmas-m4", "christmas_m8", 6.30, 2705),
    "rose": ("rose-bouquet-m8", "rose-bouquet", "rose_m8", 7.65, 517),
}
DIAGNOSTIC_PHASES = {"christmas": (2.70, 6.30), "rose": (3.40, 7.65)}
REGRESSION_PHASES = {
    "christmas": ((.55, "Opening"), (2.70, "Growth"), (5.05, "Greeting entry"),
                  (6.30, "Front"), (8.17, "Atmosphere"), (15.30, "Rear orbit")),
    "rose": ((.55, "Opening"), (2.70, "Buds"), (3.40, "Bloom"), (6.12, "Greeting entry"),
             (7.65, "Mature"), (8.20, "Falling petals")),
}
MOTION = {"christmas": (2.57, 5.00, 6.13, 7.99, 15.13), "rose": (3.23, 5.90, 7.49, 8.03)}
VIDEO_FRAMES = {"christmas": (600, (0, 18, 65, 114, 151, 158, 196, 367, 583, 599)),
                "rose": (432, (0, 32, 64, 84, 137, 151, 184, 198, 272, 431))}
MATERIAL_PALETTE = np.array([
    (40, 181, 121), (95, 230, 171), (164, 105, 58), (255, 203, 64), (233, 76, 116),
    (250, 251, 168), (120, 108, 224), (248, 147, 117), (255, 237, 205),
    (255, 159, 40), (133, 96, 55), (76, 87, 102), (219, 241, 255), (181, 138, 255),
    (69, 184, 234),
], dtype=np.uint8)


def make_scene(key, quality="high", package="terminal_animation"):
    name, _, _, _, seed = SCENES[key]
    animations = importlib.import_module(f"{package}.animations").ANIMATIONS
    options = {"adaptive": False} if key == "christmas" else {}
    return animations[name](quality=quality, seed=seed, **options)


@contextmanager
def fixed_portrait(key, reference_grid, package):
    """Hold pose, fit and orbit packing constant while resizing the projection."""
    module = importlib.import_module(f"{package}.animations.{SCENES[key][2]}")
    camera, fit = module.framing(*reference_grid)
    with ExitStack() as stack:
        stack.enter_context(patch.object(module, "framing", lambda w, h: (replace(camera, width=w, height=h), fit)))
        if key == "christmas":
            angles = module.reading_offsets(camera, fit)
            stack.enter_context(patch.object(module, "reading_offsets", return_value=angles))
        yield


def sample_cells(scene):
    renderer, work = scene._renderer, scene._work
    cells = np.flatnonzero(renderer._owners < len(work.positions))
    owners = renderer._owners[cells]
    materials = work.material_ids[owners]
    linear = renderer._shade(work, owners, materials, scene._camera, work.positions, None)
    return cells, owners, materials, linear


def rgb(linear):
    return np.rint(np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - .055) * 255).astype(np.uint8)


def geometry_preview(scene, seconds):
    """Resolve original samples on square pixels before character quantization."""
    work = scene._work
    camera = replace(scene._camera, width=540, height=960, pixel_aspect=1)
    x, y, z = camera.project_points(work.positions).T
    valid = ((x >= 0) & (x < camera.width) & (y >= 0) & (y < camera.height)
             & (work.reveal_times <= seconds) & scene._renderer._opaque[work.material_ids])
    cells = y[valid].astype(int) * camera.width + x[valid].astype(int)
    order = np.argsort(-z[valid], kind="stable")
    image = np.zeros((camera.width * camera.height, 3), dtype=np.uint8)
    image[cells[order]] = rgb(work.colors[valid][order])
    return Image.fromarray(image.reshape(camera.height, camera.width, 3))


def cell_statistics(scene, frame):
    cells, owners, materials, linear = sample_cells(scene)
    width, height = frame.width, frame.height
    glyphs = np.array([ord(cell[0]) for row in frame.rows() for cell in row], dtype=np.uint8)
    ink = glyphs != 32
    owned = np.zeros(len(glyphs), dtype=bool)
    owned[cells] = True
    interior = np.ones((height - 2, width - 2), dtype=bool)
    mask = owned.reshape(height, width)
    for neighbor in (mask[:-2, 1:-1], mask[2:, 1:-1], mask[1:-1, :-2], mask[1:-1, 2:]):
        interior &= neighbor
    selected = {}
    for group in np.unique(materials):
        group_ink = np.zeros(len(glyphs), dtype=bool)
        group_cells = cells[materials == group]
        group_ink[group_cells] = ink[group_cells]
        a = group_ink.reshape(height, width)
        g = glyphs.reshape(height, width)
        horizontal = a[:, 1:] & a[:, :-1]
        vertical = a[1:, :] & a[:-1, :]
        selected[int(group)] = {
            "owned": len(group_cells), "glyphs": Counter(map(chr, glyphs[group_cells])).most_common(),
            "horizontal_pairs": int(horizontal.sum()),
            "horizontal_same": int(np.count_nonzero(horizontal & (g[:, 1:] == g[:, :-1]))),
            "vertical_pairs": int(vertical.sum()),
            "vertical_same": int(np.count_nonzero(vertical & (g[1:, :] == g[:-1, :]))),
            "luminance_p10_p90": np.percentile(linear[materials == group] @ (.2126, .7152, .0722), (10, 90)).round(4).tolist(),
        }
    return {"samples": len(scene._work.positions), "owned": len(owners), "ink": int(ink.sum()),
            "unowned_four_neighbor_holes": int(np.count_nonzero(interior & ~mask[1:-1, 1:-1])),
            "blank_owned": int(np.count_nonzero(owned & ~ink)), "materials": selected}


def diagnostics(scene, frame, painter, seconds, destination):
    cells, owners, materials, linear = sample_cells(scene)
    normals = scene._work.normals[owners]
    camera = scene._camera
    basis = [(axis.x, axis.y, axis.z) for axis in (camera.right, camera.up, camera.forward * -1)]
    normal_rgb = np.rint(np.clip((normals @ np.array(basis).T + 1) * 127.5, 0, 255)).astype(np.uint8)
    depth = scene._renderer._depth[cells]
    near, far = np.percentile(depth, (2, 98))
    depth_rgb = np.rint(255 - 205 * np.clip((depth - near) / max(far - near, .001), 0, 1)).astype(np.uint8)
    luminance = linear @ np.array((.2126, .7152, .0722))
    panels = [("Source points / square-pixel projection", geometry_preview(scene, seconds))]
    for caption, colors in (("Camera-space normals", normal_rgb), ("Depth / nearer is lighter", depth_rgb[:, None]),
                            ("Material IDs", MATERIAL_PALETTE[materials]), ("Shaded grayscale cells", rgb(luminance)[:, None])):
        pixels = np.zeros((frame.width * frame.height, 3), dtype=np.uint8)
        pixels[cells] = colors
        image = Image.fromarray(pixels.reshape(frame.height, frame.width, 3)).resize((540, 960), Image.Resampling.NEAREST)
        panels.append((caption, image))
    solid = Framebuffer(frame.width, frame.height)
    solid.clear(background=scene._renderer.background)
    rows, columns = np.divmod(cells, frame.width)
    solid._write_visible(rows, columns, "x" * len(cells), rgb(linear).tolist(), scene._renderer.background)
    for caption, target in (("Uniform x / shaded RGB", solid), ("Production ASCII", frame)):
        panels.append((caption, painter.render(target, PORTRAIT).resize((540, 960), Image.Resampling.LANCZOS)))
    sheet(panels, destination, 4)


def resolution(output, package):
    reference_grid = GlyphImage(FONTS[0]).grid_size(*PORTRAIT)
    report = {"canvas": PORTRAIT, "reference_grid": reference_grid, "font": GlyphImage(15)._font.getname(), "scenes": {}}
    for key, (_, _, _, hero, _) in SCENES.items():
        sizes = []
        panels = []
        with fixed_portrait(key, reference_grid, package):
            scene = make_scene(key, package=package)
            for size in FONTS:
                painter = GlyphImage(size)
                grid = painter.grid_size(*PORTRAIT)
                frame = Framebuffer(*grid)
                scene.render_at(frame, hero)
                timings = []
                for index in range(7):
                    started = perf_counter_ns()
                    scene.render_at(frame, hero + (index - 6) / 24)
                    image = painter.render(frame, PORTRAIT)
                    timings.append((perf_counter_ns() - started) / 1e6)
                image.save(output / f"{key}-font-{size}.png")
                panels.append((f"{size} px | {grid[0]} x {grid[1]}", image.resize((405, 720), Image.Resampling.LANCZOS)))
                sizes.append(dict(font_size=size, grid=grid, cell_pixels=(painter.cell_width, painter.cell_height),
                                  frame_to_pixels_p50_ms=round(median(timings), 2), **cell_statistics(scene, frame)))
                if size == 15:
                    for seconds in DIAGNOSTIC_PHASES[key]:
                        scene.render_at(frame, seconds)
                        diagnostics(scene, frame, painter, seconds, output / f"{key}-diagnostics-{seconds:.2f}.jpg")
            painter = GlyphImage(8)
            denser = make_scene(key, "ultra", package)
            frame = Framebuffer(*painter.grid_size(*PORTRAIT))
            denser.render_at(frame, hero)
            image = painter.render(frame, PORTRAIT)
            image.save(output / f"{key}-font-8-ultra.png")
            sheet([panels[-1], ("8 px | ultra sampling", image.resize((405, 720), Image.Resampling.LANCZOS))],
                  output / f"{key}-sampling.jpg", 2)
        report["scenes"][key] = {"hero_seconds": hero, "high": sizes, "ultra_at_8px": cell_statistics(denser, frame)}
        sheet(panels, output / f"{key}-resolution.jpg", 4)
    size = GlyphImage(8).grid_size(*PORTRAIT)
    torus = ANIMATIONS["torus-3d"]()
    frame = Framebuffer(*size)
    panels = []
    for sampling in ("production", "A2"):
        if sampling == "A2":
            torus._cloud = torus_cloud(viewport_samples(torus._camera))
        torus.render_at(frame, 1.75)
        image = GlyphImage(8).render(frame, PORTRAIT)
        panels.append((f"{sampling} | {len(torus._cloud.positions)} samples", image.resize((405, 720), Image.Resampling.LANCZOS)))
    sheet(panels, output / "torus-a2-reference.jpg", 2)
    return report


def comparison_still(scene, painter, size, seconds):
    frame = Framebuffer(*painter.grid_size(*size))
    scene.render_at(frame, seconds)
    return painter.render(frame, size)


def comparison(output, key, reference):
    name, historical, module_name, hero, _ = SCENES[key]
    old = make_scene(key, package=reference)
    new = make_scene(key)
    options = {**scene_options(historical), "quality": "high"}
    baseline = ANIMATIONS[historical](**options)
    old_hero = 4.8 if key == "christmas" else 6.25
    versions = ((historical, baseline, old_hero), ("Pre-polish M8", old, hero), ("Final M8", new, hero))
    painter = GlyphImage(15)
    portrait_painter = GlyphImage(12)
    for layout, size, magnification, glyph_image in (("landscape", (1280, 720), (640, 360), painter),
                                                      ("portrait", PORTRAIT, (405, 720), portrait_painter)):
        panels = []
        for label, scene, seconds in versions:
            image = comparison_still(scene, glyph_image, size, seconds)
            panels.append((f"{label} | {seconds:.2f}s", image.resize(magnification, Image.Resampling.LANCZOS)))
            if scene is new:
                image.save(output / f"{key}-{layout}.png")
        sheet(panels, output / f"{key}-composition-{layout}.jpg", 3)

    for grid in GRIDS:
        frame = Framebuffer(*grid)
        panels = []
        for label, scene, seconds in versions:
            scene.render_at(frame, seconds)
            if grid != GRIDS[-1]:
                panels.append((f"{label} | {seconds:.2f}s", preview(painter, frame)))
            prefix = {baseline: "historical", old: "before", new: "final"}[scene]
            (output / f"{key}-{prefix}-{grid[0]}x{grid[1]}.ans").write_bytes(to_ansi(frame))
        if panels:
            sheet(panels, output / f"{key}-{grid[0]}x{grid[1]}.jpg", 1 if grid == GRID else 3)

    frame = Framebuffer(*GRID)
    old.render_at(frame, hero)
    eye, target = old._camera.eye, old._camera.target
    lock = replace(new._camera, eye=Vec3(eye.x, eye.y, eye.z), target=Vec3(target.x, target.y, target.z),
                   width=frame.width, height=frame.height, fov=old._camera.fov)
    fixed = make_scene(key)
    fixed._camera, fixed._fit = lock, old._fit
    if key == "christmas":
        module = importlib.import_module(f"terminal_animation.animations.{module_name}")
        fixed._orbit_angles = module.reading_offsets(lock, old._fit)
    fixed.render_at(frame, hero)
    final_image = preview(painter, frame)
    after_metrics = cell_statistics(fixed, frame)
    old.render_at(frame, hero)
    before_image = preview(painter, frame)
    before_metrics = cell_statistics(old, frame)
    baseline._camera = lock
    baseline.render_at(frame, old_hero)
    historical_image = preview(painter, frame)
    sheet([(f"{historical} | {old_hero:.2f}s | locked camera", historical_image),
           (f"Pre-polish | {hero:.2f}s | same camera", before_image),
           (f"Final | {hero:.2f}s | same camera", final_image)],
          output / f"{key}-fixed-camera.jpg", 1)
    regions = {"christmas": ((.18, .08, .82, .71), (.15, .58, .85, .89)),
               "rose": ((.16, .09, .84, .58), (.17, .55, .83, .93))}
    crops = []
    for index, region in enumerate(regions[key], start=1):
        box = tuple(round(fraction * extent) for fraction, extent in zip(region, before_image.size * 2))
        for label, image in (("Before", before_image), ("Final", final_image)):
            crop = image.crop(box)
            crops.append((f"{label} | {'subject' if index == 1 else 'greeting and base'}", crop.resize(
                (round(crop.width * 1.25), round(crop.height * 1.25)), Image.Resampling.NEAREST)))
    sheet(crops, output / f"{key}-details.jpg", 2)

    panels = []
    records = []
    with ZipFile(output / f"{key}-motion-ansi.zip", "w", compression=ZIP_DEFLATED) as archive:
        for label, scene in (("before", old), ("final", new)):
            for seconds, phase in REGRESSION_PHASES[key]:
                glyphs, _ = snapshot(scene, frame, seconds)
                ansi = to_ansi(frame)
                archive.writestr(f"{label}/phases/{seconds:.2f}.ans", ansi)
                records.append(dict(version=label, time=seconds, phase=phase, ink=int(np.count_nonzero(glyphs != 32)),
                                    sha256=sha256(ansi).hexdigest()))
                if label == "final":
                    panels.append((f"{phase} | {seconds:.2f}s", preview(painter, frame).resize((576, 352), Image.Resampling.LANCZOS)))
            for window, start in enumerate(MOTION[key]):
                sequence = []
                for i in range(16):
                    seconds = start + i / 30
                    scene.render_at(frame, seconds)
                    archive.writestr(f"{label}/take-{window + 1}/frame-{i:03}.ans", to_ansi(frame))
                    if i in (0, 1, 2, 15):
                        sample = preview(painter, frame).resize((576, 352), Image.Resampling.LANCZOS)
                        sequence.append((f"{label} | {seconds:.3f}s", sample))
                sheet(sequence, output / f"{key}-{label}-take-{window + 1}.jpg", 4)
    sheet(panels, output / f"{key}-phases.jpg", 3)
    new.render_at(frame, hero)
    first = to_ansi(frame)
    new.render_at(Framebuffer(*GRIDS[-1]), hero + 2)
    new.render_at(frame, .5)
    new.render_at(frame, hero)
    if first != to_ansi(frame):
        raise AssertionError(f"{name} capture changed after out-of-order seek and resize")
    return {"phases": records, "fixed_camera_hero_before": before_metrics, "fixed_camera_hero_final": after_metrics}


def controls(output, reference):
    manifest = json.loads(Path("captures/m8-baseline/manifest.json").read_text(encoding="utf-8"))
    historical = importlib.import_module(f"{reference}.animations").ANIMATIONS
    records = []
    panels = []
    motion = []
    painter = GlyphImage(15)
    with ZipFile(output / "controls-and-baselines-ansi.zip", "w", compression=ZIP_DEFLATED) as archive:
        for entry in manifest["phases"]:
            name, seconds = entry["scene"], entry["seconds"]
            frame = Framebuffer(*entry["grid"])
            options = scene_options(name)
            ANIMATIONS[name](**options).render_at(frame, seconds)
            current = to_ansi(frame)
            if name.startswith(("torus", "m3-")) and tuple(entry["grid"]) == GRID:
                panel = preview(painter, frame).resize((576, 352), Image.Resampling.LANCZOS)
                panels.append((f"{name} | {entry['label']} | {seconds:.2f}s", panel))
            historical[name](**options).render_at(frame, seconds)
            if current != to_ansi(frame):
                raise AssertionError(f"Historical scene changed from pre-polish checkout at {name} {seconds}s")
            capture = Path("captures/m8-baseline") / entry["ansi"]
            if sha256(capture.read_bytes()).hexdigest() != entry["sha256"]:
                raise AssertionError(f"Stored baseline changed at {capture}")
            records.append(dict(path=entry["ansi"], matches_manifest=sha256(current).hexdigest() == entry["sha256"]))
            archive.writestr(entry["ansi"], current)
        for name in ("torus-3d", "m3-growth", "m3-bloom"):
            start, label = WINDOWS[name][0]
            scenes = ANIMATIONS[name](), historical[name]()
            frames = Framebuffer(*GRID), Framebuffer(*GRID)
            for index in range(16):
                seconds = start + index / 30
                for scene, frame in zip(scenes, frames):
                    scene.render_at(frame, seconds)
                current = to_ansi(frames[0])
                if current != to_ansi(frames[1]):
                    raise AssertionError(f"Control motion changed at {name} {seconds}s")
                archive.writestr(f"motion/{name}/frame-{index:03}.ans", current)
                if index in (0, 1, 2, 15):
                    panel = preview(painter, frames[0]).resize((576, 352), Image.Resampling.LANCZOS)
                    motion.append((f"{name} | {label} | {seconds:.3f}s", panel))
    sheet(panels, output / "controls.jpg", 3)
    sheet(motion, output / "controls-motion.jpg", 4)
    return {"stills": records, "consecutive_motion_frames_matching_reference": 48}


def benchmark(key, reference):
    report = []
    phases = (2.65, 6.18) if key == "christmas" else (3.25, 7.47)
    for grid in GRIDS:
        for quality in ("medium", "high"):
            for start in phases:
                scenes = (make_scene(key, quality, reference), make_scene(key, quality))
                frames = [Framebuffer(*grid) for _ in scenes]
                counters = [ByteCounter() for _ in scenes]
                terminals = [TerminalRenderer(counter, "truecolor") for counter in counters]
                versions = [[], []]
                with ExitStack() as stack:
                    clocks = [[0], [0]]
                    for scene, clock in zip(scenes, clocks):
                        render = scene._renderer.render

                        def timed(*args, renderer=render, timer=clock, **kwargs):
                            begin = perf_counter_ns()
                            renderer(*args, **kwargs)
                            timer[0] = perf_counter_ns() - begin

                        stack.enter_context(patch.object(scene._renderer, "render", timed))
                    for repeat in range(3):
                        for group in (repeat % 2, 1 - repeat % 2):
                            scene, frame, terminal, counter = scenes[group], frames[group], terminals[group], counters[group]
                            samples = []
                            for i in range(-4, 24):
                                seconds = start + max(i, 0) / 30
                                initial_bytes = counter.total
                                begin = perf_counter_ns()
                                scene.render_at(frame, seconds)
                                rendered = perf_counter_ns()
                                terminal.render(frame)
                                end = perf_counter_ns()
                                if i >= 0:
                                    ink = sum(cell[0] != " " for row in frame.rows() for cell in row)
                                    renderer_ns = clocks[group][0]
                                    samples.append(((rendered - begin - renderer_ns) / 1e6, renderer_ns / 1e6,
                                                    (end - rendered) / 1e6, (end - begin) / 1e6,
                                                    ink, counter.total - initial_bytes))
                            stats = {name: np.percentile(column, (50, 95)).round(3).tolist()
                                     for name, column in zip(("geometry_ms", "renderer_ms", "ansi_presentation_ms",
                                                               "total_ms", "ink_cells", "ansi_bytes"), zip(*samples))}
                            versions[group].append(stats)
                report.append(dict(grid=grid, quality=quality, time=start, frames_per_repeat=24,
                                   samples=[len(scene._work.positions) for scene in scenes],
                                   before=versions[0], final=versions[1]))
    return report


def verify_exports(output, ffmpeg, scene_filter, presentation=()):
    version = subprocess.check_output([ffmpeg, "-version"], text=True).splitlines()[0]
    report = {"ffmpeg_version": version, "fps": 24, "canvas": PORTRAIT, "font_size": 12, "quality": "high", "videos": {}}
    for key, (count, indices) in VIDEO_FRAMES.items():
        if scene_filter is not None and key != scene_filter:
            continue
        video = output / f"{key}-portrait.mp4"
        command = ["-m", "terminal_animation", SCENES[key][0], "--quality", "high", "--fps", "24", "--frames", str(count),
                   "--time", "0", "--width", "1080", "--height", "1920", "--font-size", "12", *presentation, "--export", str(video),
                   "--ffmpeg", ffmpeg]
        started = perf_counter_ns()
        subprocess.run([sys.executable, *command], check=True)
        export_seconds = (perf_counter_ns() - started) / 1e9
        decode = ["-hide_banner", "-nostdin", "-v", "info", "-xerror", "-i", str(video),
                  "-map", "0:v:0", "-progress", "pipe:1", "-f", "null", "-"]
        outcome = subprocess.run([ffmpeg, *decode], check=True, capture_output=True, text=True)
        frames = int(re.findall(r"^frame=(\d+)$", outcome.stdout, re.MULTILINE)[-1])
        duration = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", outcome.stderr)
        stream = next(line for line in outcome.stderr.splitlines() if "Video: h264" in line)
        hours, minutes, seconds = map(float, duration.groups())
        duration_seconds = 3600 * hours + 60 * minutes + seconds
        if (frames != count or duration_seconds != count / 24 or "1080x1920" not in stream or "24 fps" not in stream):
            raise AssertionError((video, frames, duration_seconds, stream))
        panels = []
        for index in indices:
            image = output / f"{key}-decoded-{index:03}.jpg"
            subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", str(video),
                            "-vf", f"select=eq(n\\,{index})", "-frames:v", "1", "-q:v", "2", str(image)], check=True)
            with Image.open(image) as decoded:
                panels.append((f"Frame {index} | {index / 24:.3f}s", decoded.resize((324, 576), Image.Resampling.LANCZOS)))
        sheet(panels, output / f"{key}-decoded.jpg", 5)
        report["videos"][key] = dict(export=["python", *command[:-1], "<ffmpeg>"], decode=["ffmpeg", *decode], frames=frames,
                                     duration_seconds=duration_seconds, stream=stream.strip(),
                                     export_seconds=round(export_seconds, 2), bytes=video.stat().st_size,
                                     decoded_indices=indices, sha256=sha256(video.read_bytes()).hexdigest())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("mode", choices=("diagnostics", "regression", "performance", "exports"))
    parser.add_argument("--reference", type=Path, help="parent of _m84_before, the unmodified Python package")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="path to FFmpeg with libx264")
    parser.add_argument("--scene", choices=tuple(SCENES), help="validate only this scene in exports mode")
    args = parser.parse_args()
    if args.mode in ("regression", "performance") and (args.reference is None or not (args.reference / "_m84_before").is_dir()):
        parser.error("regression and performance require a --reference directory containing _m84_before")
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"python": platform.python_version(), "numpy": np.__version__, "pillow": pillow_version}
    if args.reference is not None:
        sys.path.insert(0, str(args.reference.resolve()))
    if args.mode == "diagnostics":
        filename = "resolution.json"
        report.update(resolution(args.output, "_m84_before" if args.reference else "terminal_animation"))
    elif args.mode == "exports":
        filename = "exports.json"
        previous_path = args.output / filename
        old_videos = {}
        if args.scene is not None and previous_path.is_file():
            old_videos = json.loads(previous_path.read_text(encoding="utf-8"))["videos"]
        report.update(verify_exports(args.output, args.ffmpeg, args.scene))
        report["videos"] = {**old_videos, **report["videos"]}
    else:
        filename = f"{args.mode}.json"
        if args.mode == "regression":
            report["scenes"] = {key: comparison(args.output, key, "_m84_before") for key in SCENES}
            report["controls_and_baselines"] = controls(args.output, "_m84_before")
        else:
            report["scenes"] = {key: benchmark(key, "_m84_before") for key in SCENES}
    (args.output / filename).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
