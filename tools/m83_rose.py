"""Capture Rose M8 comparisons and interleaved point-renderer timings."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

import numpy as np
from PIL import Image

from terminal_animation.animations.rose_bouquet import EYE, TARGET, RoseBouquet
from terminal_animation.animations.rose_geometry import GOLD
from terminal_animation.animations.rose_m8 import HERO_TIME, RoseBouquetM8, rose_materials
from terminal_animation.animations.rose_m8_petals import PetalWorkspace, rose_rig
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.graphics3d.ascii import RAMP
from terminal_animation.graphics3d.deform import PointWorkspace, Transform
from terminal_animation.graphics3d.math3d import Camera3D, Mat3, Vec3
from terminal_animation.graphics3d.points import PointLighting, PointRenderer
from tools.m8_baseline import preview, sheet, to_ansi
from tools.m81_lighting_materials import capture_lighting, light_metrics


GRIDS = ((80, 28), (144, 44), (240, 80))
PHASES = (("Stems and leaves", .55, 1.38), ("Closed buds", 1.80, 2.64),
          ("Unfolding", 3.40, 3.72), ("Complete bouquet before title", 2.69, 5.64),
          ("Title entrance", 2.78, 6.32), ("Mature bouquet", 6.25, HERO_TIME),
          ("Falling petals", 8.20, 8.65), ("Later motion", 10.1, 11.30))


def flower_study(output, painter):
    rig = rose_rig("high", "carmine", 517)
    work = PointWorkspace(rig.cloud)
    petals = PetalWorkspace(len(rig.delay))
    renderer = PointRenderer(rose_materials(RAMP), lighting=PointLighting(
        ambient=(.37, .32, .35), directional=(1, .89, .82), to_light=(-.59, .72, .49)))
    frame = Framebuffer(68, 32)
    views = (("Front", Vec3(0, 1.33, 4.3)), ("Oblique", Vec3(2.25, 2.45, 3.6)),
             ("Side", Vec3(4.3, 1.1, .12)))
    panels = []
    for label, eye in views:
        camera = Camera3D(eye, Vec3(0, .37, 0), 68, 32, 28, 2)
        for phase, age in (("Bud", 0), ("Unfolding", 1.65), ("Open", 4.1)):
            petals.evaluate(rig, age, Transform.from_pose(), work, slice(None))
            renderer.render(work, camera, frame)
            panels.append((f"{label} | {phase}", preview(painter, frame)))
    sheet(panels, output / "rose-study.png", 3)
    camera = Camera3D(views[1][1], Vec3(0, .37, 0), 68, 32, 28, 2)
    frames = []
    for i in range(4):
        age = 1.65 + i / 30
        petals.evaluate(rig, age, Transform.from_pose(rotation=Mat3.yaw_pitch(.06)), work, slice(None))
        renderer.render(work, camera, frame)
        frames.append((f"{age:.3f} s", preview(painter, frame).crop((112, 99, 432, 405))))
    sheet(frames, output / "rose-unfolding-motion.png", 4)


def comparison(output, painter, scenes):
    frame = Framebuffer(144, 44)
    panels = []
    for label, old, new in PHASES:
        for (name, scene), time in zip(scenes.items(), (old, new)):
            scene.render_at(frame, time)
            panels.append((f"{name} | {label} | {time:.2f}s", preview(painter, frame)))
    sheet(panels[:8], output / "growth-comparison.png", 2)
    sheet(panels[8:], output / "mature-comparison.png", 2)
    for grid in GRIDS:
        frame = Framebuffer(*grid)
        stem = f"{grid[0]}x{grid[1]}"
        panels = []
        for (name, scene), t in zip(scenes.items(), (6.25, HERO_TIME)):
            scene.render_at(frame, t)
            (output / f"{name}-{stem}.ans").write_bytes(to_ansi(frame))
            panels.append((f"{name} | {t:.2f}s", preview(painter, frame)))
        sheet(panels, output / f"comparison-{stem}.png", 2)

    frame = Framebuffer(144, 44)
    camera = Camera3D(EYE, TARGET, 144, 44, 31.2, 2)
    panels, details = [], []
    for (name, scene), time in zip(scenes.items(), (6.25, HERO_TIME)):
        scene._camera = camera
        if name == "M8":
            scene._fit = 1
        for t in (3.38, HERO_TIME):
            scene.render_at(frame, t)
            panels.append((f"{name} | fixed camera | {t:.2f}s", preview(painter, frame)))
        scene._camera = None
        scene.render_at(frame, time)
        image = preview(painter, frame)
        for label, box in (("head and lip", (336, 61, 812, 345)),
                           ("paper and ribbon", (384, 348, 768, 578))):
            crop = image.crop(box)
            details.append((f"{name} | {label}", crop.resize((crop.width * 2, crop.height * 2),
                                                            Image.Resampling.NEAREST)))
    sheet(panels, output / "fixed-camera.png", 2)
    sheet([details[i] for i in (0, 2, 1, 3)], output / "detail.png", 2)

    for label, times in (("title-motion", (2.68, 5.93)), ("falling-petal-motion", (8.18, 8.54))):
        panels = []
        for (name, scene), time in zip(scenes.items(), times):
            for i in range(4):
                t = time + i / 30
                scene.render_at(frame, t)
                image = preview(painter, frame)
                crop = (255, 367, 897, 704) if label == "title-motion" else (228, 179, 924, 642)
                panels.append((f"{name} | {t:.3f}s", image.crop(crop)))
        sheet(panels, output / f"{label}.png", 4)


def timings(scenes, grid, starts):
    frame = Framebuffer(*grid)
    modes = tuple(zip(scenes.items(), starts))
    stages, render_ms = {name: [] for name in scenes}, {}

    def measure(name, renderer):
        call = renderer.render

        def time(*args, **kwargs):
            began = perf_counter_ns()
            call(*args, **kwargs)
            render_ms[name] = (perf_counter_ns() - began) / 1e6

        return patch.object(renderer, "render", time)

    with measure("baseline", scenes["baseline"]._renderer), measure("M8", scenes["M8"]._renderer):
        for i in range(-6, 24):
            for (name, scene), start in modes[::1 if i % 2 == 0 else -1]:
                began = perf_counter_ns()
                scene.render_at(frame, start + max(i, 0) / 30)
                rendered = perf_counter_ns()
                to_ansi(frame)
                done = perf_counter_ns()
                if i >= 0:
                    elapsed = render_ms[name]
                    stages[name].append(((rendered - began) / 1e6 - elapsed, elapsed,
                                         (done - rendered) / 1e6, (done - began) / 1e6))
    return {name: {key: np.round(np.percentile(vals, (50, 95)), 3).tolist()
                   for key, vals in zip(("geometry", "renderer", "presentation", "total"), zip(*samples))}
            for name, samples in stages.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    painter = GlyphImage(15, font=args.font)
    scenes = {"baseline": RoseBouquet(), "M8": RoseBouquetM8()}
    report = {"font": painter._font.getname(), "phases": PHASES,
              "points": {name: len(scene._work.positions) for name, scene in scenes.items()},
              "rose_points": {name: sum(region.stop - region.start for key, region in scene._regions.items()
                                       if isinstance(key, int) or str(key).startswith("rose"))
                              for name, scene in scenes.items()},
              "m8_points_by_group": {str(name): region.stop - region.start
                                     for name, region in scenes["M8"]._regions.items()},
              "ms_p50_p95": {}, "title_face": {}}
    for grid, phase, times in [(grid, "mature", (6.25, 7.65)) for grid in GRIDS] + [
            ((144, 44), "bloom", (1.8, 3.10))]:
        block = f"{grid[0]}x{grid[1]} {phase}"
        print(block, flush=True)
        report["ms_p50_p95"][block] = timings(scenes, grid, times)
    frame = Framebuffer(144, 44)
    for (name, scene), time in zip(scenes.items(), (6.25, HERO_TIME)):
        raw, mapped, ids = capture_lighting(scene, frame, time)
        report["title_face"][name] = light_metrics(raw[ids == GOLD], mapped[ids == GOLD])
    flower_study(args.output, painter)
    comparison(args.output, painter, scenes)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
