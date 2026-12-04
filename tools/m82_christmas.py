"""Deterministic M8.2 comparisons for terminal and graphical glyph output."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

import numpy as np
from PIL import Image

from terminal_animation.animations.christmas_m4 import ChristmasSceneM4, _materials
from terminal_animation.animations.christmas_m4_geometry import NEEDLE, PINE, WOOD, scene_geometry
from terminal_animation.animations.christmas_m8 import HERO_TIME, ChristmasSceneM8, reading_offsets
from terminal_animation.animations.christmas_m8_geometry import canopy_geometry
from terminal_animation.animations.christmas_v3 import EYE, TARGET
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.graphics3d.ascii import RAMP
from terminal_animation.graphics3d.math3d import Camera3D, Mat3
from terminal_animation.graphics3d.pointcloud import PointCloud
from terminal_animation.graphics3d.points import PointLighting, PointRenderer
from tools.m8_baseline import preview, sheet, to_ansi

GRIDS = ((80, 28), (144, 44), (240, 80))
PHASES = (("Early trunk", .75, .75), ("Bough growth", 2.70, 2.70),
          ("Completed canopy", 4.80, 4.48), ("Foreground greeting", 4.80, HERO_TIME),
          ("Oblique greeting", 7.40, 8.66), ("Rear pass", 13.80, 15.30),
          ("Spark activity", 7.40, 8.48), ("Mature composition", 9.80, 11.60))


def _trees():
    old = scene_geometry(2705, "high")[0][0][1]
    keep = np.isin(old.material_ids, (WOOD, PINE, NEEDLE))
    original = PointCloud(old.positions[keep], old.normals[keep], old.colors[keep],
                          old.material_ids[keep], reveal_times=old.reveal_times[keep],
                          attributes={"tangent": old.attributes["tangent"][keep]})
    return original, canopy_geometry(2705, "high")[0]


def canopy_comparison(path, painter):
    renderer = PointRenderer(_materials(RAMP), lighting=PointLighting(
        ambient=(.37, .38, .40), directional=(1, .92, .76), to_light=(-.53, .70, .49)))
    camera = Camera3D(EYE, TARGET, 144, 44, 28.2, 2)
    frame = Framebuffer(camera.width, camera.height)
    panels = []
    trees = _trees()
    for label, tree in zip(("M4", "M8"), trees):
        for time, yaw in ((2.1, -.20), (6.0, -.36), (6.0, 1.21)):
            renderer.render(tree, camera, frame, seconds=time, rotation=Mat3.yaw_pitch(yaw))
            panels.append((f"{label} | {time:.1f}s | yaw {yaw:.2f}", preview(painter, frame).crop((225, 26, 927, 675))))
    sheet(panels, path / "canopy-fixed-camera.png", 3)
    return [len(tree.positions) for tree in trees]


def comparison(path, painter, old, new):
    pair = (("M4", old), ("M8", new))
    frame = Framebuffer(144, 44)
    panels = []
    for title, left, right in PHASES:
        for (name, scene), t in zip(pair, (left, right)):
            scene.render_at(frame, t)
            panels.append((f"{name} | {title} | {t:.2f}s", preview(painter, frame)))
    sheet(panels[:8], path / "progression.png", 2)
    sheet(panels[8:], path / "orbit-and-atmosphere.png", 2)
    crops = []
    for name, scene in pair:
        scene.render_at(frame, 4.8 if name == "M4" else HERO_TIME)
        area = preview(painter, frame).crop((275, 355, 875, 660))
        crops.append((name, area.resize((area.width * 2, area.height * 2), Image.Resampling.NEAREST)))
    sheet(crops, path / "detail.png", 2)

    for grid in GRIDS:
        frame = Framebuffer(*grid)
        rows = []
        for name, scene in pair:
            t = 4.8 if name == "M4" else HERO_TIME
            scene.render_at(frame, t)
            label = f"{grid[0]}x{grid[1]}"
            (path / f"{name.lower()}-{label}.ans").write_bytes(to_ansi(frame))
            rows.append((f"{name} | foreground | {t:.2f}s", preview(painter, frame)))
        sheet(rows, path / f"comparison-{label}.png", 2)

    # Native composition, then a locked camera/time pair for depth and scale comparison.
    frame = Framebuffer(144, 44)
    common = Camera3D(EYE, TARGET, 144, 44, 28.2, 2)
    fixed = []
    for name, scene in pair:
        scene._camera = common
        if name == "M8":
            scene._fit = 1.0
            scene._orbit_angles = reading_offsets(common, 1.0)
        for t in (2.7, HERO_TIME):
            scene.render_at(frame, t)
            fixed.append((f"{name} | fixed camera | {t:.2f}s", preview(painter, frame)))
        scene._camera = None
    sheet(fixed, path / "scene-fixed-camera.png", 2)
    for title, old_t, new_t in (("foreground-motion", 4.74, 6.22), ("spark-motion", 7.38, 8.36)):
        motion = []
        for (name, scene), t in zip(pair, (old_t, new_t)):
            for i in range(4):
                seconds = t + i / 30
                scene.render_at(frame, seconds)
                motion.append((f"{name} | {seconds:.3f}s", preview(painter, frame).crop((248, 96, 904, 668))))
        sheet(motion, path / f"{title}.png", 4)


def benchmark(old, new, grid):
    frame = Framebuffer(*grid)
    scenes = (("M4", old, 4.70), ("M8", new, 6.20))
    stats = {name: [] for name, _, _ in scenes}
    render_ms = {}

    def measured(name, renderer):
        render = renderer.render

        def timed(*args, **kwargs):
            began = perf_counter_ns()
            render(*args, **kwargs)
            render_ms[name] = (perf_counter_ns() - began) / 1e6

        return patch.object(renderer, "render", timed)

    with measured("M4", old._renderer), measured("M8", new._renderer):
        for i in range(-6, 24):
            for name, scene, start in scenes[::1 if i % 2 == 0 else -1]:
                began = perf_counter_ns()
                scene.render_at(frame, start + max(i, 0) / 30)
                drawn = perf_counter_ns()
                to_ansi(frame)
                end = perf_counter_ns()
                if i >= 0:
                    render = render_ms[name]
                    stats[name].append(((drawn - began) / 1e6 - render, render,
                                        (end - drawn) / 1e6, (end - began) / 1e6))
    return {name: {key: np.round(np.percentile(column, (50, 95)), 3).tolist()
                   for key, column in zip(("geometry", "renderer", "ansi", "total"), zip(*values))}
            for name, values in stats.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--font", type=Path)
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    painter = GlyphImage(15, font=args.font)
    old, new = ChristmasSceneM4(quality="high", adaptive=False), ChristmasSceneM8(quality="high", adaptive=False)
    report = {"font": painter._font.getname(), "cells": [painter.cell_width, painter.cell_height],
              "phases": PHASES, "total_points": {"M4": len(old._work.positions), "M8": len(new._work.positions)},
              "canopy_points": dict(zip(("M4", "M8"), canopy_comparison(args.output, painter))),
              "m8_points_by_group": {str(key): region.stop - region.start for key, region in new._regions.items()},
              "headless_ms_p50_p95": {}}
    for grid in GRIDS:
        print(f"Benchmark {grid}", flush=True)
        report["headless_ms_p50_p95"][f"{grid[0]}x{grid[1]}"] = benchmark(old, new, grid)
    comparison(args.output, painter, old, new)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
