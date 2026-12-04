"""Run reviewed reference modules without entering their interactive main loops."""

import argparse
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np
from PIL import Image, ImageDraw
import pygame


SHA = "be7ed4f59ac7ddd52b300139ce182c2d853de380"
PHASES = {
    "BETTA-FISH": (1.5, 4.65, 9.0, 16.8),
    "CAPYBARA": (1.8, 7.0, 12.8, 15.15),
    "DUO-OWL": (2.4, 6.6, 10.8, 16.7),
    "EIFFEL-TOWER": (2.4, 6.4, 11.5, 16.6),
    "HEART": (2.6, 6.6, 10.3, 15.5),
    "POOLROOMS": (0.0, 5.2, 9.05, 15.5),
    "ROSE-BOUQUET": (2.8, 6.7, 13.6, 15.3),
    "SNOW-GLOBE": (3.0, 7.0, 11.9, 16.1),
    "UNIVERSE": (2.4, 7.1, 17.0, 27.1),
}
MATCH = (88, 74, 9, 14, 15)


def summary(values):
    return np.percentile(values, (50, 95)).round(3).tolist()


def working_set():
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in
            ("peak", "current", "peak_pool", "pool", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile")
        ]

    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    api = ctypes.windll.psapi.GetProcessMemoryInfo
    api.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    info = Counters()
    if api(kernel.GetCurrentProcess(), ctypes.byref(info), ctypes.sizeof(info)):
        return [round(value / (1024 * 1024), 1) for value in (info.current, info.peak)]
    return None


def instrument(owner, name, log, stage, *, glyphs=False, extract=lambda result: result[0]):
    method = getattr(owner, name)

    def invoke(*args, **kwargs):
        begin = perf_counter_ns()
        result = method(*args, **kwargs)
        log[stage] = log.get(stage, 0) + perf_counter_ns() - begin
        if glyphs:
            log["glyphs"] = extract(result)
        return result

    setattr(owner, name, invoke)
    return method


def save_sheet(images, phases, path):
    width, height = images[0].size
    sheet = Image.new("RGB", (width * 2, (height + 22) * 2), "#11141a")
    draw = ImageDraw.Draw(sheet)
    for i, (frame, seconds) in enumerate(zip(images, phases)):
        x, y = i % 2 * width, i // 2 * (height + 22)
        draw.text((x + 8, y + 4), f"@dwcminh.ascii | {seconds:g} s", fill="white")
        sheet.paste(frame, (x, y + 22))
    sheet.save(path)


def run(ref, artwork, out, ffmpeg, measure_only=False):
    if subprocess.check_output(["git", "-C", str(ref), "rev-parse", "HEAD"], text=True).strip() != SHA:
        raise ValueError("Use the reviewed commit")
    if subprocess.check_output(["git", "-C", str(ref), "status", "--porcelain"], text=True).strip():
        raise ValueError("The reviewed checkout must be clean")
    phases = PHASES[artwork]
    src, = (ref / artwork).glob("*.py")
    spec = importlib.util.spec_from_file_location("reviewed_artwork", src)
    module = importlib.util.module_from_spec(spec)
    pygame.init()
    pygame.display.set_mode((1, 1))
    start = perf_counter_ns()
    spec.loader.exec_module(module)
    report = {"source": f"{artwork}/{src.name}", "reference": SHA, "phases": phases,
              "numpy": np.__version__, "pygame": pygame.version.ver,
              "font": pygame.font.match_font(module.MONO, bold=artwork == "HEART"),
              "module_import_ms": round((perf_counter_ns()-start)/1e6, 3),
              "reference_launcher_target_fps": 30}
    if artwork in ("CAPYBARA", "DUO-OWL", "EIFFEL-TOWER", "SNOW-GLOBE"):
        array = {"CAPYBARA": "CAPY_P", "DUO-OWL": "POS", "EIFFEL-TOWER": "CEN", "SNOW-GLOBE": "POS"}[artwork]
        report["cached_primary_model_points"] = len(getattr(module, array))
    native = module.COLS, module.ROWS, module.CW, module.CH, module.FONT_PX
    for label, settings in (("native", native), ("matched", MATCH)):
        cols, rows, cw, ch, px = settings
        renderer = module.Renderer(*settings, hint=False)
        clock = {}
        if artwork == "HEART":
            restore = (renderer, "scene", instrument(renderer, "scene", clock, "cells", glyphs=True,
                                                    extract=lambda result: result.char if hasattr(result, "char") else result[0].char))
            curve = renderer.curve_cells

            def count_segments(*args):
                result = curve(*args)
                clock["samples"] = result[-1] - 1
                return result

            renderer.curve_cells = count_segments
        elif artwork == "POOLROOMS":
            instrument(renderer, "draw_scene", clock, "painting")
            instrument(renderer, "letters", clock, "cells", glyphs=True)
            restore = None
        else:
            restore = (module, "frame", instrument(module, "frame", clock, "cells", glyphs=True))
        scene = getattr(module, "scene", None)
        if scene:
            def count_points(*args, **kwargs):
                result = scene(*args, **kwargs)
                bundle = result[0]
                if isinstance(bundle[0], np.ndarray):
                    clock["samples"] = len(bundle[0])
                return result
            module.scene = count_points
        warmup, samples, total = 3, 16, []
        for repeat in range(3):
            for i in range(-warmup, samples):
                t = phases[(max(i, 0) + repeat) % 4] + max(i, 0) // 4 / 24
                clock.clear()
                start = perf_counter_ns()
                renderer.draw(t)
                elapsed = perf_counter_ns()-start
                if i < 0:
                    continue
                cells = clock["cells"]
                paint = clock.get("painting", 0)
                glyphs = clock["glyphs"]
                total.append((cells/1e6, paint/1e6, (elapsed-cells-paint)/1e6, elapsed/1e6,
                              np.count_nonzero((glyphs != 32) & (glyphs != 0)) / (cols*rows),
                              clock.get("samples", 0)))
        report[label] = dict(grid=[cols, rows], cell=[cw, ch], font_px=px, canvas=[cols*cw, rows*ch],
                             frames_per_repeat=samples, repeats=3, working_set_mib=working_set(),
                             **dict(zip(("cell_generation_ms", "pixel_paint_ms", "presentation_ms",
                                         "draw_ms", "nonblank_cell_fraction", "submitted_surface_samples"),
                                        map(summary, zip(*total)))))
        if scene:
            module.scene = scene
        if restore:
            setattr(*restore)
        if label == "matched" and artwork in ("ROSE-BOUQUET", "SNOW-GLOBE"):
            matched = module.Renderer(*settings, hint=False)
            for tick in range(6, -1, -1):
                matched_frame = matched.draw(phases[-1]-tick/24)
            pygame.image.save(matched_frame, str(out / f"{artwork.lower()}-matched.png"))
        if label != "native" or measure_only:
            continue
        screen = module.Renderer(*settings, hint=False)
        images = []
        slug = artwork.lower()
        for index, phase in enumerate(phases):
            for tick in range(6, -1, -1):
                surface = screen.draw(max(0., phase-tick/24))
            image = Image.frombytes("RGB", surface.get_size(), pygame.image.tobytes(surface, "RGB"))
            image.save(out / f"{slug}-{index+1}.png")
            image.thumbnail((470, 620))
            images.append(image)
        save_sheet(images, phases, out / f"{slug}-phases.jpg")
        if ffmpeg:
            # Two contiguous windows per scene keep each behavior readable in motion.
            cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", f"{cols*cw}x{rows*ch}", "-r", "24", "-i", "pipe:0", "-an",
                   "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                   "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p", str(out / f"{slug}-motion.mp4")]
            with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
                for phase in (phases[1], phases[3]):
                    screen = module.Renderer(*settings, hint=False)
                    for tick in range(-6, 30):
                        surface = screen.draw(max(0., phase+tick/24))
                        if tick >= 0:
                            encoder.stdin.write(pygame.image.tobytes(surface, "RGB"))
                encoder.stdin.close()
                if encoder.wait():
                    raise RuntimeError(f"FFmpeg failed for {artwork}")
            subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(out / f"{slug}-motion.mp4"),
                            "-f", "null", "-"], check=True)
    (out / f"{artwork.lower()}-measurements.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    pygame.quit()


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("reference", type=Path)
    arguments.add_argument("output", type=Path)
    arguments.add_argument("artwork", choices=tuple(PHASES))
    arguments.add_argument("--ffmpeg")
    arguments.add_argument("--measure-only", action="store_true")
    args = arguments.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    run(args.reference, args.artwork, args.output, args.ffmpeg, args.measure_only)


if __name__ == "__main__":
    main()
