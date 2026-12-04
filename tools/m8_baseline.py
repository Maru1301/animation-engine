"""Capture the M8 visual-audit matrix from the current checkout."""

import argparse
import json
import platform
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
from PIL import Image, ImageDraw, __version__ as pillow_version

from terminal_animation.animations import ANIMATIONS
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.renderer import encode_frame

GRID = (144, 44)
FPS = 30
FRAME_COUNT = 16
PHASES = {
    "christmas-m4": ((.55, "Introduction"), (2.70, "Tier growth"),
                     (3.80, "Greeting entry"), (4.80, "Foreground greeting"),
                     (7.40, "Side orbit and atmosphere"), (13.80, "Rear occlusion")),
    "rose-bouquet": ((.55, "Buds"), (1.80, "Early bloom"), (3.40, "Greeting entry"),
                     (5.30, "Late bloom"), (6.25, "Completed bouquet"), (8.20, "Sway and falling petals")),
    "torus-3d": ((0, "Initial tilt"), (1.75, "Turning surface"), (3.50, "Second tilt")),
    "m3-growth": ((.75, "Early reveal"), (1.85, "Mid-growth"), (3.50, "Completed tree")),
    "m3-bloom": ((.75, "Closed"), (1.85, "Opening"), (3.50, "Open")),
}
WINDOWS = {
    "christmas-m4": ((2.57, "Tier growth"), (3.13, "Greeting entrance"), (4.77, "Front orbit"),
                     (7.05, "Sparkles and oblique letters")),
    "rose-bouquet": ((1.67, "Opening petals"), (2.60, "Greeting entrance"), (6.07, "Falling petals and sway")),
    "torus-3d": ((1.65, "Continuous rotation"),),
    "m3-growth": ((3.80, "Cycle reset"),),
    "m3-bloom": ((3.80, "Cycle reset"),),
}


def scene_options(name):
    if name == "christmas-m4":
        return dict(quality="high", adaptive=False, seed=2705)
    if name == "rose-bouquet":
        return dict(quality="medium", seed=517)
    return {}


def to_ansi(frame):
    return ("\x1b[0m" + encode_frame(frame, "truecolor", clear_screen=True) + "\x1b[0m").encode("ascii")


def preview(painter, frame):
    return painter.render(frame, (frame.width * painter.cell_width, frame.height * painter.cell_height))


def sheet(panels, destination, columns):
    w = max(image.width for _, image in panels)
    h = max(image.height for _, image in panels) + 26
    rows = (len(panels) + columns - 1) // columns
    result = Image.new("RGB", (columns * (w + 4) + 4, rows * (h + 4) + 4), (14, 17, 22))
    painter = ImageDraw.Draw(result)
    for i, (caption, image) in enumerate(panels):
        x, y = 4 + i % columns * (w + 4), 4 + i // columns * (h + 4)
        painter.text((x + 8, y + 7), caption, fill=(224, 230, 235))
        result.paste(image, (x + (w - image.width) // 2, y + 26))
    result.save(destination)


def snapshot(scene, frame, seconds):
    frame.clear()
    scene.render_at(frame, seconds)
    glyphs = np.fromiter((ord(cell[0]) for row in frame.rows() for cell in row), dtype=np.uint8)
    return glyphs, scene._renderer._owners.copy()


def frame_diagnostics(scene, frame, glyphs):
    ink = glyphs.reshape(frame.height, frame.width) != 32
    holes = ((~ink[1:-1, 1:-1]) & ink[:-2, 1:-1] & ink[2:, 1:-1]
             & ink[1:-1, :-2] & ink[1:-1, 2:])
    no_depth = np.isinf(scene._renderer._depth.reshape(ink.shape))[1:-1, 1:-1]
    camera = scene._camera
    return {
        "ink_cells": int(np.count_nonzero(ink)),
        "one_cell_holes": int(np.count_nonzero(holes)),
        "one_cell_holes_without_a_depth_sample": int(np.count_nonzero(holes & no_depth)),
        "camera": {
            "eye": [camera.eye.x, camera.eye.y, camera.eye.z],
            "target": [camera.target.x, camera.target.y, camera.target.z],
            "fov": camera.fov,
            "pixel_aspect": camera.pixel_aspect,
        },
    }


def measure_motion(scene, painter, archive, name, label, start, sequence):
    frame = Framebuffer(*GRID)
    panels, recorded = [], []
    previous = None
    for i in range(FRAME_COUNT):
        seconds = start + i / FPS
        glyphs, owners = snapshot(scene, frame, seconds)
        entry = ZipInfo(f"{name}/take-{sequence}/frame-{i:03}.ans")
        archive.writestr(entry, to_ansi(frame), compress_type=ZIP_DEFLATED)
        if previous is not None:
            old, old_owners = previous
            both_ink = (old != 32) & (glyphs != 32)
            same_owner = both_ink & (old_owners == owners)
            recorded.append({
                "to_seconds": round(seconds, 6),
                "occupancy_changes": int(np.count_nonzero((old != 32) ^ (glyphs != 32))),
                "glyph_changes_with_ink_in_both": int(np.count_nonzero(both_ink & (old != glyphs))),
                "glyph_changes_with_same_front_point": int(np.count_nonzero(same_owner & (old != glyphs))),
            })
        if i in (0, 5, 10, 15):
            panels.append((f"{label} | {seconds:.3f}s", preview(painter, frame)))
        previous = glyphs, owners
    return panels, dict(scene=name, label=label, start=start, frames=FRAME_COUNT, changes=recorded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path, help="use the same monospace font as the baseline")
    parser.add_argument("--revision", required=True, help="source commit recorded in the manifest")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    ansi = output / "ansi"
    ansi.mkdir()
    painter = GlyphImage(15, font=args.font)
    manifest = {
        "revision": args.revision, "python": platform.python_version(),
        "numpy": np.__version__, "pillow": pillow_version,
        "font": painter._font.getname(), "font_size": 15,
        "cell_pixels": (painter.cell_width, painter.cell_height),
        "primary_grid": GRID, "motion_fps": FPS, "glow": 0,
        "scene_options": {name: scene_options(name) for name in PHASES},
        "phases": [], "motion_windows": [],
    }
    extra_panels = {80: [], 240: []}
    control_panels = []
    with ZipFile(output / "motion-ansi.zip", "w", compression=ZIP_DEFLATED) as archive:
        for name, phases in PHASES.items():
            scene = ANIMATIONS[name](**scene_options(name))
            frame = Framebuffer(*GRID)
            panels = []
            for i, (seconds, label) in enumerate(phases):
                glyphs, _ = snapshot(scene, frame, seconds)
                raw = to_ansi(frame)
                filename = f"{name}-{i+1:02}.ans"
                (ansi / filename).write_bytes(raw)
                manifest["phases"].append({
                    "scene": name, "label": label, "seconds": seconds, "grid": GRID,
                    "ansi": "ansi/" + filename, "sha256": sha256(raw).hexdigest(),
                    **frame_diagnostics(scene, frame, glyphs),
                    "glyphs": dict(sorted(Counter(chr(n) for n in glyphs if n != 32).items())),
                })
                panels.append((f"{name} | {label} | {seconds:.2f}s", preview(painter, frame)))
            sheet(panels, output / f"{name}.png", 2 if len(panels) > 3 else 3)

            motion_panels = []
            for i, (start, label) in enumerate(WINDOWS[name], 1):
                panels, record = measure_motion(scene, painter, archive, name, label, start, i)
                motion_panels.extend(panels)
                manifest["motion_windows"].append(record)
                middle = record["changes"][7]["to_seconds"]
                print(f"{name} {label}: {middle:.3f}s mid-window", flush=True)
            if len(motion_panels) > 4:
                sheet(motion_panels, output / f"{name}-motion.png", 4)
            else:
                control_panels.extend((f"{name} | {caption}", image) for caption, image in motion_panels)

            if name in ("christmas-m4", "rose-bouquet", "torus-3d"):
                seconds = {"christmas-m4": 4.80, "rose-bouquet": 6.25, "torus-3d": 3.50}[name]
                for columns, rows in ((80, 28), (240, 80)):
                    variant = Framebuffer(columns, rows)
                    glyphs, _ = snapshot(scene, variant, seconds)
                    raw = to_ansi(variant)
                    filename = f"{name}-{columns}x{rows}.ans"
                    (ansi / filename).write_bytes(raw)
                    manifest["phases"].append({
                        "scene": name, "label": "Resolution check", "seconds": seconds,
                        "grid": (columns, rows), "ansi": "ansi/" + filename,
                        "sha256": sha256(raw).hexdigest(), **frame_diagnostics(scene, variant, glyphs),
                    })
                    extra_panels[columns].append((f"{name} | {columns}x{rows} | {seconds:.2f}s",
                                                  preview(painter, variant)))

    sheet(control_panels, output / "controls-motion.png", 4)
    for columns, panels in extra_panels.items():
        sheet(panels, output / f"{columns}-columns.png", 2)
    manifest["motion_archive_sha256"] = sha256((output / "motion-ansi.zip").read_bytes()).hexdigest()
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
