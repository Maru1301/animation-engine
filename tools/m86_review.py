"""Reproduce the M8.6 color, effect, playback, and regression evidence."""

import argparse
import io
import json
import os
import platform
import subprocess
import sys
import warnings
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from terminal_animation.animations.christmas_m8 import ChristmasSceneM8
from terminal_animation.animations.rose_m8 import RoseBouquetM8
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.renderer import TerminalRenderer
from tools import m84_review
from tools.m8_baseline import GRID, preview, sheet, to_ansi
from tools.m85_integration import measurements, paint_frame, thumbnail

REFERENCE = "_m85_production"
PORTRAIT = (1080, 1920)
LANDSCAPE = (1440, 720)
SCENES = {"christmas": ChristmasSceneM8, "rose": RoseBouquetM8}
PHASES = {
    "christmas": ((.75, "Early growth"), (2.90, "Mid-growth"), (6.27, "Foreground text and burst"),
                  (8.79, "Mature and burst"), (14.95, "Rear pass"), (24.25, "Late motion")),
    "rose": ((1.26, "Early buds"), (3.78, "Mid-bloom and burst"), (6.18, "FOR YOU entrance"),
             (7.84, "Mature typography"), (10.53, "Mature bloom and burst"), (17.50, "Late motion")),
}
HERO = {"christmas": 6.27, "rose": 10.53}
MOTION = {"christmas": 5.22, "rose": 2.84}
BRIGHTNESS = {"baseline": "M8.5 production", "bright": "Bright and saturated",
              "radiant": "Radiant and luminous", "high-impact": "High-impact magical"}
PROFILES = ("subtle", "balanced", "magical")
COLORS = ("baseline", "bright", "radiant", "high-impact")
BOLD = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "consolab.ttf"


def production_painter():
    return GlyphImage(12, font=BOLD)


def measured_ink(scene, frame, key):
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "Mean of empty slice")
        warnings.filterwarnings("ignore", "invalid value encountered in scalar divide")
        data = measurements(scene, frame, key)
    banding = data["subject_horizontal_same_glyph_fraction"]
    if not np.isfinite(banding):
        data["subject_horizontal_same_glyph_fraction"] = None
    return data


def study_scene(key, **options):
    if key == "christmas":
        options["adaptive"] = False
    return SCENES[key](quality="high", **options)


class AccentGlowStudy(GlyphImage):
    """Study a small halo limited to very bright, warm/pink glyph ink."""

    def _apply_glow(self, image, light):
        pixels = np.asarray(light, dtype=np.float32)
        red, green, blue = np.moveaxis(pixels, 2, 0)
        weight = np.clip((red - 219.) / 36., 0., 1.) * (red > (green + 11.)) * (red > blue)
        lit = Image.fromarray((pixels * weight[..., None]).astype(np.uint8))
        blur = lit.filter(ImageFilter.GaussianBlur(self.cell_width * .34))
        return Image.blend(image, ImageChops.add(image, blur), self.glow * .60)


def glow_study(key, scene, output):
    painters = [("Regular, glow 0", GlyphImage(12)),
                ("Regular, broad glow .24", GlyphImage(12, glow=.24)),
                ("Regular, broad glow .55", GlyphImage(12, glow=.55)),
                ("Regular, tight accent glow .55", AccentGlowStudy(12, glow=.55))]
    if BOLD.is_file():
        painters.insert(1, ("Bold, glow 0", production_painter()))
    panels, crops, stats = [], [], {}
    box = (160, 510, 570, 850) if key == "christmas" else (125, 490, 535, 830)
    for label, painter in painters:
        frame, image = paint_frame(scene, painter, PORTRAIT, HERO[key])
        glyphs = [char for row in frame.rows() for char, _, _ in row if char != " "]
        coverage = {char: float(np.asarray(painter._mask(char)).mean() / 255) for char in set(glyphs)}
        stats[label] = {"grid": [frame.width, frame.height],
                        "cell_pixels": [painter.cell_width, painter.cell_height],
                        "mean_ink_fraction": float(np.mean([coverage[glyph] for glyph in glyphs]))}
        panels.append((label, thumbnail(image, (351, 624))))
        crops.append((label, image.crop(box).resize((492, 408), Image.Resampling.NEAREST)))
    sheet(panels, output / f"{key}-font-glow.jpg", len(panels))
    sheet(crops, output / f"{key}-font-glow-detail.png", 3)
    return stats


def detail(image, scene, output):
    work, region, owners = scene._work, scene._regions["luminous"], scene._renderer._owners
    owner_grid = owners.reshape(scene._camera.height, scene._camera.width)
    ys, xs = np.nonzero((owner_grid >= region.start) & (owner_grid < region.stop) &
                        (work.material_ids[np.minimum(owner_grid, len(work.positions) - 1)] >
                         len(scene._renderer.materials) - 4))
    if len(xs):
        rank = np.argsort(xs)
        indices = (rank[0], rank[-1])
    else:
        ys, xs = np.asarray([62, 75]), np.asarray([38, 97])
        indices = (0, 1)
    painter = production_painter()
    tiles = []
    for i in indices:
        x = image.width % painter.cell_width // 2 + (xs[i] + .5) * painter.cell_width
        y = image.height % painter.cell_height // 2 + (ys[i] + .5) * painter.cell_height
        left = max(0, min(round(x-132), image.width - 264))
        top = max(0, min(round(y-104), image.height - 208))
        box = (left, top, left+264, top+208)
        tiles.append((f"Foreground detail at cell {xs[i]}, {ys[i]}",
                      image.crop(box).resize((528, 416), Image.Resampling.NEAREST)))
    sheet(tiles, output, 2)


def stills(output, reference):
    painter = production_painter()
    report = {}
    with ZipFile(output / "native-ansi.zip", "w", ZIP_DEFLATED) as archive:
        for key, times in PHASES.items():
            old = m84_review.make_scene(key, "high", reference)
            looks = {label: study_scene(key, brightness=label, effects=None) for label in COLORS}
            profiles = {label: study_scene(key, effects=label) for label in PROFILES}
            final = study_scene(key)
            effects_only = study_scene(key, brightness="baseline", effects=final._effects)
            report[key] = {"brightness": {}, "profiles": {}, "phases": {}}
            for group, trials in (("brightness", looks), ("profiles", profiles)):
                panels = []
                for label, scene in trials.items():
                    frame, image = paint_frame(scene, painter, PORTRAIT, HERO[key])
                    name = BRIGHTNESS[label] if group == "brightness" else label.capitalize()
                    panels.append((name, thumbnail(image, (405, 720))))
                    report[key][group][label] = measured_ink(scene, frame, key)
                    native = Framebuffer(*GRID)
                    scene.render_at(native, HERO[key])
                    archive.writestr(f"{key}/{group}/{label}-native.ans", to_ansi(native))
                sheet(panels, output / f"{key}-{group}.jpg", len(trials))
            trials = (("M8.5 baseline", old), ("Brightness only", looks["radiant"]),
                      ("Effects only", effects_only), ("Combined", final))
            panels = []
            for sec, phase in times:
                geo = {}
                for label, scene in trials:
                    portrait, image = paint_frame(scene, painter, PORTRAIT, sec)
                    panels.append((f"{label} | {sec:.2f}s | {phase}", thumbnail(image, (351, 624))))
                    for grid_label, frame in (("portrait", portrait), ("native", Framebuffer(*GRID))):
                        if grid_label == "native":
                            scene.render_at(frame, sec)
                        archive.writestr(f"{key}/phases/{sec:.2f}-{label}-{grid_label}.ans", to_ansi(frame))
                    if label in ("M8.5 baseline", "Combined"):
                        geo[label] = scene
                        report[key]["phases"].setdefault(str(sec), {})[label] = measured_ink(scene, frame, key)
                a, b = geo.values()
                samples = len(a._work.positions)
                if not (np.array_equal(a._work.positions, b._work.positions[:samples]) and
                        np.array_equal(a._work.normals, b._work.normals[:samples])):
                    raise AssertionError(f"{key} modified baseline geometry at {sec}s")
            sheet(panels, output / f"{key}-phase-comparison.jpg", 4)
            report[key]["font_and_glow"] = glow_study(key, final, output)
            report[key]["geometry_and_normals_match_m85"] = len(times)
            _, image = paint_frame(final, painter, PORTRAIT, HERO[key])
            image.save(output / f"{key}-portrait.png")
            detail(image, final, output / f"{key}-sparkle-detail.png")
            _, landscape = paint_frame(final, painter, LANDSCAPE, HERO[key])
            landscape.save(output / f"{key}-landscape.png")
            native = Framebuffer(*GRID)
            final.render_at(native, HERO[key])
            preview(painter, native).save(output / f"{key}-native.png")
            a = to_ansi(native)
            final.render_at(native, .1)
            final.render_at(native, HERO[key])
            assert a == to_ansi(native)
            report[key]["same_time_after_seek"] = True
    return report


def motion(output, ffmpeg):
    painter = production_painter()
    canvas, fps, count = (720, 960), 24, 72
    report = {}
    for key in SCENES:
        scenes = [study_scene(key, effects=label) for label in PROFILES]
        frames = [Framebuffer(*painter.grid_size(*canvas)) for scene in scenes]
        width, height = canvas[0] * len(scenes), canvas[1] + 26
        from PIL import ImageDraw

        path = output / f"{key}-profiles-motion.mp4"
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pixel_format",
               "rgb24", "-video_size", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0",
               "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(path)]
        tiles = Image.new("RGB", (width, height), (14, 17, 22))
        for i, name in enumerate(PROFILES):
            ImageDraw.Draw(tiles).text((12 + i * canvas[0], 6), name.capitalize(), fill="white")
        phases = []
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for index in range(count):
                seconds = MOTION[key] + index / fps
                for i, (scene, frame) in enumerate(zip(scenes, frames)):
                    scene.render_at(frame, seconds)
                    tiles.paste(painter.render(frame, canvas), (i * canvas[0], 26))
                proc.stdin.write(tiles.tobytes())
                if index in (3, 23, 37, 55, 69):
                    phases.append((f"{seconds:.3f}s | Subtle / Balanced / Magical",
                                   thumbnail(tiles, (1296, 592))))
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError(f"Could not encode {path}")
        subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"], check=True)
        sheet(phases, output / f"{key}-profiles-motion-frames.jpg", 1)
        report[key] = dict(fps=fps, frames=count, duration_seconds=count/fps, first_second=MOTION[key],
                           pixels=[width, height])
    return report


def benchmark(key, reference):
    records = []
    for grid, canvas, quality in ((GRID, None, "medium"), (GlyphImage(12).grid_size(*PORTRAIT), PORTRAIT, "high")):
        before = m84_review.make_scene(key, quality, reference)
        after = SCENES[key](quality=quality)
        painter = production_painter()
        counters = [m84_review.ByteCounter(), m84_review.ByteCounter()]
        terminals = [TerminalRenderer(counter, "truecolor") for counter in counters]
        clocks = [{}, {}]
        results = {"m85": [], "m86": []}
        scenes = (before, after)
        frames = [Framebuffer(*grid) for _ in scenes]

        def timed(method, clock, name):
            def call(*args, **kwargs):
                start = perf_counter_ns()
                method(*args, **kwargs)
                clock[name] = perf_counter_ns() - start
            return call

        with ExitStack() as stack:
            for scene, clock in zip(scenes, clocks):
                stack.enter_context(patch.object(scene._renderer, "render", timed(scene._renderer.render, clock, "renderer")))
            stack.enter_context(patch.object(after, "_update_luminous", timed(after._update_luminous, clocks[1], "effects")))
            for repeat in range(3):
                for index in (repeat % 2, 1 - repeat % 2):
                    scene, frame, clock = scenes[index], frames[index], clocks[index]
                    rows = []
                    for i in range(-3, 20):
                        t = HERO[key] - .39 + max(0, i) / 24
                        bytes_before = counters[index].total
                        start = perf_counter_ns()
                        scene.render_at(frame, t)
                        rendered = perf_counter_ns()
                        if canvas is None:
                            terminals[index].render(frame)
                        else:
                            painter.render(frame, canvas)
                        end = perf_counter_ns()
                        if i < 0:
                            continue
                        effect = clock.get("effects", 0)
                        renderer = clock["renderer"]
                        primary = len(scene._work.positions)
                        if index:
                            primary -= scene._sparkles.count
                        owners = scene._renderer._owners
                        occupied = (owners >= primary) & (owners < len(scene._work.positions))
                        ink = [cell[0] != " " for row in frame.rows() for cell in row]
                        output_bytes = (counters[index].total - bytes_before if canvas is None else len(to_ansi(frame)))
                        rows.append(((rendered-start-renderer-effect)/1e6, effect/1e6, renderer/1e6,
                                     (end-rendered)/1e6, (end-start)/1e6, sum(ink), output_bytes,
                                     scene._sparkles.active_samples if index else 0,
                                     np.count_nonzero(occupied & ink)))
                    names = ("geometry_ms", "effects_ms", "renderer_ms", "presentation_ms", "total_ms",
                             "ink_cells", "ansi_bytes", "active_effect_samples", "effect_ink_cells")
                    results[("m85", "m86")[index]].append({
                        name: np.percentile(col, (50, 95)).round(3).tolist()
                        for name, col in zip(names, zip(*rows))})
        records.append(dict(grid=grid, quality=quality, presentation="Pillow" if canvas else "ANSI headless",
                            repeats=3, timed_frames=20, samples=[len(scene._work.positions) for scene in scenes],
                            effect_slots=after._sparkles.count, **results))
    return records


def decoded_motion(output, ffmpeg):
    windows = {
        "christmas": ((147, "Crown and foreground burst"), (207, "Right burst"), (355, "Rear occlusion")),
        "rose": ((88, "Petal opening"), (146, "Title entrance"), (249, "Flank glints and drifting petals")),
    }
    for key, takes in windows.items():
        panels = []
        for start, phase in takes:
            # FFmpeg decodes six successive, unmodified frames beginning at this time.
            command = [ffmpeg, "-v", "error", "-xerror", "-i", str(output / f"{key}-portrait.mp4"),
                       "-frames:v", "6", "-fps_mode", "passthrough",
                       "-vf", f"select=between(n\\,{start}\\,{start + 5}),scale=270:480",
                       "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
            raw = io.BytesIO(subprocess.check_output(command))
            for offset in range(6):
                image = Image.frombytes("RGB", (270, 480), raw.read(270 * 480 * 3))
                panels.append((f"{start + offset:03d} | {phase}", image))
        sheet(panels, output / f"{key}-decoded-motion.jpg", 6)
    return {"fps": 24, "windows": windows, "consecutive_frames_per_window": 6}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stills", "motion", "performance", "regression", "exports", "decoded-motion"))
    parser.add_argument("--output", type=Path, default=Path("captures/m8.6"))
    parser.add_argument("--reference", type=Path, help=f"parent of the archived {REFERENCE} package")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--scene", choices=tuple(SCENES))
    args = parser.parse_args()
    if args.mode in ("stills", "performance", "regression"):
        if not args.reference or not (args.reference / REFERENCE).is_dir():
            parser.error(f"--reference must contain {REFERENCE}")
        sys.path.insert(0, str(args.reference.resolve()))
    args.output.mkdir(parents=True, exist_ok=True)
    if args.mode == "stills":
        report = stills(args.output, REFERENCE)
    elif args.mode == "motion":
        report = motion(args.output, args.ffmpeg)
    elif args.mode == "performance":
        report = {"python": platform.python_version(), "numpy": np.__version__,
                  **{key: benchmark(key, REFERENCE) for key in SCENES}}
    elif args.mode == "regression":
        report = m84_review.controls(args.output, REFERENCE)
    elif args.mode == "decoded-motion":
        report = decoded_motion(args.output, args.ffmpeg)
    else:
        indices = {"christmas": (0, 18, 69, 124, 150, 211, 258, 359, 581, 599),
                   "rose": (0, 30, 68, 91, 148, 188, 246, 253, 371, 431)}
        requested = {key: (m84_review.VIDEO_FRAMES[key][0], frames) for key, frames in indices.items()}
        with patch.object(m84_review, "VIDEO_FRAMES", requested):
            report = m84_review.verify_exports(args.output, args.ffmpeg, args.scene, ("--font", str(BOLD)))
    name = f"exports-{args.scene}" if args.mode == "exports" and args.scene else args.mode
    (args.output / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
