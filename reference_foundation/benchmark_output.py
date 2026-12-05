"""Compare R2.1 output with the committed R1.1 launcher on identical reference frames."""

import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np

from ascii_engine.output import encode_video

from . import launcher


BASELINE = "f2bd413996efadb1d566abed9ac791f35646aad7"
SCENES = {"ROSE-BOUQUET": 13.6, "UNIVERSE": 17}
FRAMES = 16
REPEATS = 5


def timed(fn, *args, **kwargs):
    start = perf_counter_ns()
    result = fn(*args, **kwargs)
    return result, (perf_counter_ns() - start) / 1e6


def baseline_launcher():
    file = "reference_foundation/launcher.py"
    contents = subprocess.check_output(["git", "show", f"{BASELINE}:{file}"],
                                       cwd=launcher.ROOT.parent)
    namespace = {"__name__": "r11_benchmark", "__file__": launcher.__file__}
    exec(compile(contents, file, "exec"), namespace)
    return namespace


def benchmark(name, ffmpeg, output, original):
    output = output / name.lower()
    output.mkdir()
    new = launcher.load_artwork(name)
    old = original["load_artwork"](name)
    size = new.COLS * new.CW, new.ROWS * new.CH
    latencies = {"R1.1": {}, "R2.1": {}}

    def record(label, field, value):
        latencies[label].setdefault(field, []).append(value)

    def old_video(frames, path):
        return original["encode"](frames, size, path, ffmpeg)

    def new_video(frames, path):
        return encode_video(frames, path, width=size[0], height=size[1], fps=launcher.FPS,
                            ffmpeg=ffmpeg)

    cases = (
        ("R1.1", lambda: original["create_renderer"](old), launcher.pygame.image.save, old_video),
        ("R2.1", lambda: launcher.create_renderer(new), launcher.save_surface, new_video),
    )
    for repeat in range(REPEATS):
        matching = []
        for label, factory, screenshot, video in cases[repeat % 2:] + cases[:repeat % 2]:
            renderer = factory()

            def frames():
                for i in range(FRAMES):
                    surface, draw = timed(renderer.draw, SCENES[name] + i / launcher.FPS)
                    rgb, convert = timed(launcher.pygame.image.tobytes, surface, "RGB")
                    record(label, "draw_ms", draw)
                    record(label, "rgb_conversion_ms", convert)
                    yield rgb

            raw = list(frames())
            matching.append(raw)
            still = renderer.draw(SCENES[name] + FRAMES / launcher.FPS)
            for i in range(4):
                _, elapsed = timed(screenshot, still, output / f"{label}-{repeat}-{i}.png")
                record(label, "screenshot_ms", elapsed)
            encoded, buffered_wall = timed(video, iter(raw), output / "encode-only.mp4")
            encode_time = encoded["encode_pipeline_seconds"] * 1000
            record(label, "encode_buffered_ms", encode_time)
            record(label, "verify_and_finalize_buffered_ms", buffered_wall - encode_time)
            renderer = factory()
            _, wall = timed(video, frames(), output / "export.mp4")
            record(label, "export_with_decode_ms", wall)
        if matching[0] != matching[1]:
            raise RuntimeError(f"{name} benchmark inputs differed")
    return {"canvas": size, "frames_per_export": FRAMES, "repeats": REPEATS,
            "p50_p95": {label: {key: np.percentile(values, (50, 95)).round(3).tolist()
                                for key, values in fields.items()} for label, fields in latencies.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--output", type=Path, default=Path("captures/v2/r2.1/performance.json"))
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    launcher.init_headless()
    try:
        original = baseline_launcher()
        with TemporaryDirectory() as directory:
            results = {name: benchmark(name, args.ffmpeg, Path(directory), original) for name in SCENES}
    finally:
        launcher.pygame.quit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"baseline": BASELINE, "artworks": results}, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
