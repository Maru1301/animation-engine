"""Compare the actual glow stages of pinned and extracted renderers."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from .launcher import ARTWORKS, CANDIDATE, init_headless, load_artwork, pygame
from .regression import PHASES


BENCHMARK_BASELINE = "8562f9e0171ac279300f892a685ec3aeecf98b8e"


@dataclass(frozen=True)
class Pixels:
    size: tuple
    bits: int
    pitch: int
    masks: tuple
    flags: int
    rgba: bytes

    @classmethod
    def read(cls, surface):
        return cls(surface.get_size(), surface.get_bitsize(), surface.get_pitch(), surface.get_masks(),
                   surface.get_flags(), pygame.image.tobytes(surface, "RGBA"))

    def report(self):
        return {"size": self.size, "bits": self.bits, "pitch": self.pitch, "masks": self.masks,
                "flags": self.flags, "rgba_sha256": sha256(self.rgba).hexdigest()}

    def image(self):
        return Image.frombytes("RGBA", self.size, self.rgba)


def glow_method(name):
    return "bloom" if name == "POOLROOMS" else "glow"


@contextmanager
def gaussian(enabled):
    transform = pygame.transform
    original = getattr(transform, "gaussian_blur", None)
    if not enabled and original is not None:
        del transform.gaussian_blur
    try:
        yield
    finally:
        if not enabled and original is not None:
            transform.gaussian_blur = original


def trace_method(renderer, name, method, args):
    """Observe the real Pygame calls around a scene's glow method only."""
    source = renderer.art if name == "SNOW-GLOBE" else args[0]
    stages = {"input": Pixels.read(source), "destination_before": Pixels.read(renderer.out)}
    resize = pygame.transform.smoothscale
    blur = getattr(pygame.transform, "gaussian_blur", None)
    layers = []
    scales = ("tight_downsampled", "wide_downsampled", "tight_upsampled", "wide_upsampled")
    blur_names = ("tight_blurred", "wide_blurred")
    history = []
    radii = []

    def scaled(surface, size):
        index = len(history)
        label = scales[index]
        history.append(label)
        if index == 1:
            stages["wide_input"] = Pixels.read(surface)
        result = resize(surface, size)
        stages[label] = Pixels.read(result)
        if index >= 2:
            layers.append(result)
        return result

    def blurred(surface, radius):
        label = blur_names[len(radii)]
        radii.append(radius)
        result = blur(surface, radius)
        stages[label] = Pixels.read(result)
        return result

    with patch.object(pygame.transform, "smoothscale", new=scaled):
        if blur is None:
            method(*args)
        else:
            with patch.object(pygame.transform, "gaussian_blur", new=blurred):
                method(*args)
    if len(history) != 4 or len(radii) != (0 if blur is None else 2):
        raise RuntimeError(f"{name}: unexpected glow operation sequence")
    stages["tight_weighted"] = Pixels.read(layers[0])
    stages["wide_weighted"] = Pixels.read(layers[1])
    stages["after_glow"] = Pixels.read(renderer.out)
    return {"source_is_destination": source is renderer.out, "gaussian_radii": radii,
            "stages": stages}


def capture_phase(artwork, name, timestamp):
    method_name = glow_method(name)
    renderer = artwork.Renderer()
    for tick in range(6, 0, -1):
        renderer.draw(max(0, timestamp - tick/30))
    method = getattr(renderer, method_name)
    trace = {}

    def trace_glow(*args):
        trace.update(trace_method(renderer, name, method, args))

    with patch.object(renderer, method_name, new=trace_glow):
        rendered = renderer.draw(timestamp)
    trace["stages"]["final_frame"] = Pixels.read(rendered)
    return trace


def save_evidence(path, original, candidate):
    path.mkdir(parents=True, exist_ok=True)
    width, height = 254, 290
    stages = list(original["stages"])
    panel = Image.new("RGB", (4*width, ((len(stages)+3)//4)*height), "#161820")
    draw = ImageDraw.Draw(panel)
    for i, label in enumerate(stages):
        x, y = i % 4 * width, i // 4 * height
        draw.text((x+4, y+4), label, fill="white")
        for side, (name, captures) in enumerate((("Original", original), ("Candidate", candidate))):
            native = captures["stages"][label].image()
            native.save(path / f"{label}-{name.lower()}.png")
            native.thumbnail((width//2-5, height-44))
            left = x + side*(width//2)
            panel.paste(native.convert("RGB"), (left+3, y+36))
            draw.text((left+3, y+20), name, fill="#b6b9c5")
    panel.save(path / "comparison.jpg", quality=93)


def compare(original, candidate, context):
    if original != candidate:
        differences = [key for key, value in original["stages"].items() if candidate["stages"].get(key) != value]
        raise RuntimeError(f"{context}: glow trace differs at {differences or 'ownership/radii'}")


def small_case(artwork, name):
    """Run the authored glow method on an odd tiny canvas without scene geometry."""
    size = {"POOLROOMS": (13, 15), "SNOW-GLOBE": (11, 13)}.get(name, (9, 11))
    dest = pygame.Surface(size)
    for y in range(size[1]):
        for x in range(size[0]):
            dest.set_at((x, y), ((x*47+y*15)%256, (y*36+x*7)%256, 250))
    source = dest.copy() if name == "SNOW-GLOBE" else dest
    renderer = SimpleNamespace(art=source, out=dest, w=size[0], h=size[1],
                               blur=getattr(artwork.Renderer, "blur", None))
    method = getattr(artwork.Renderer, glow_method(name))
    return trace_method(renderer, name, lambda *args: method(renderer, *args),
                        () if name == "SNOW-GLOBE" else (source,))


def describe(trace):
    return {**trace, "stages": {key: snap.report() for key, snap in trace["stages"].items()}}


def check_artwork(name, output):
    original = load_artwork(name)
    candidate = load_artwork(name, CANDIDATE)
    phases = PHASES[name]
    results = {}
    native_pairs = 0
    measured_small_pairs = 0
    modes = (True, False) if hasattr(pygame.transform, "gaussian_blur") else (False,)
    for enabled in modes:
        records = []
        with gaussian(enabled):
            for index, (at, label) in enumerate(phases):
                before = capture_phase(original, name, at)
                after = capture_phase(candidate, name, at)
                compare(before, after, f"{name}, {at}s, Gaussian={enabled}")
                native_pairs += len(before["stages"])
                records.append({"time": at, "phase": label, "original": describe(before), "candidate": describe(after)})
                if enabled == modes[0] and index == 3:
                    save_evidence(output / "surfaces" / name.lower(), before, after)
            small_before, small_after = small_case(original, name), small_case(candidate, name)
            compare(small_before, small_after, f"{name}, small, Gaussian={enabled}")
            measured_small_pairs += len(small_before["stages"])
            records.append({"phase": "small odd canvas", "original": describe(small_before),
                            "candidate": describe(small_after)})
        results["gaussian" if enabled else "smoothscale_only"] = records
    # The original branch calls the same transforms with the same pixel storage.
    peak = results["gaussian" if "gaussian" in results else "smoothscale_only"][3]["original"]["stages"]
    allocations = [key for key in peak if key.endswith(("_downsampled", "_blurred", "_upsampled"))]
    return {"native_surface_pairs_exact": native_pairs, "small_surface_pairs_exact": measured_small_pairs,
            "surface_allocations_per_pass": len(allocations),
            "allocated_surface_pixel_bytes_per_pass": sum(peak[key]["pitch"]*peak[key]["size"][1] for key in allocations),
            "modes": results}


def load_benchmark_baseline(name):
    source = CANDIDATE / ARTWORKS[name]
    path = source.relative_to(CANDIDATE.parent.parent).as_posix()
    code = subprocess.check_output(["git", "show", f"{BENCHMARK_BASELINE}:{path}"],
                                   cwd=CANDIDATE.parent.parent)
    artwork = ModuleType(f"baseline_{name}")
    artwork.__file__ = str(source)
    exec(compile(code, str(source), "exec"), vars(artwork))
    return artwork


def time_artwork(name):
    artworks = (load_benchmark_baseline(name), load_artwork(name, CANDIDATE))
    renderers = [artwork.Renderer() for artwork in artworks]
    width, height = renderers[0].w, renderers[0].h
    canvas = width, height
    resize = pygame.transform.smoothscale
    blur = getattr(pygame.transform, "gaussian_blur", None)
    phase = PHASES[name][2][0]
    samples = [{}, {}]

    def run(renderer, timestamp, stats):
        name_of_method = glow_method(name)
        method = getattr(renderer, name_of_method)
        totals = dict(downsample=0, gaussian=0, upsample=0, multiply_and_add=0)
        weighted_at = None

        def timed_scale(surface, size):
            nonlocal weighted_at
            start = perf_counter_ns()
            if weighted_at is not None:
                totals["multiply_and_add"] += start-weighted_at
            result = resize(surface, size)
            end = perf_counter_ns()
            stage = "upsample" if size == canvas else "downsample"
            totals[stage] += end-start
            weighted_at = end if stage == "upsample" else None
            return result

        def timed_blur(surface, radius):
            start = perf_counter_ns()
            result = blur(surface, radius)
            totals["gaussian"] += perf_counter_ns()-start
            return result

        def timed_glow(*args):
            with patch.object(pygame.transform, "smoothscale", new=timed_scale):
                if blur is None:
                    start = perf_counter_ns()
                    method(*args)
                    end = perf_counter_ns()
                else:
                    with patch.object(pygame.transform, "gaussian_blur", new=timed_blur):
                        start = perf_counter_ns()
                        method(*args)
                        end = perf_counter_ns()
            totals["multiply_and_add"] += end-weighted_at
            totals["complete_glow"] = end-start

        with patch.object(renderer, name_of_method, new=timed_glow):
            renderer.draw(timestamp)
        if stats is not None:
            for key, elapsed in totals.items():
                stats.setdefault(key, []).append(elapsed/1e6)

    for trial in range(36):
        for side in (trial % 2, 1 - trial % 2):
            run(renderers[side], phase + trial/30, samples[side] if trial >= 6 else None)
    # Measure scene draws again without probes or patches.
    renderers = [artwork.Renderer() for artwork in artworks]
    for trial in range(36):
        for side in (trial % 2, 1 - trial % 2):
            start = perf_counter_ns()
            renderers[side].draw(phase + trial/30)
            if trial >= 6:
                samples[side].setdefault("artwork_draw", []).append((perf_counter_ns()-start)/1e6)
    return {"baseline": BENCHMARK_BASELINE, "canvas": canvas, "frames_per_path": 30,
            "ms_p50_p95": dict(zip(("original", "candidate"),
            [{key: np.percentile(values, (50, 95)).round(4).tolist() for key, values in path.items()}
             for path in samples]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artwork", action="append", choices=tuple(ARTWORKS))
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.3a"))
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    init_headless()
    try:
        records = {}
        for name in args.artwork or ARTWORKS:
            records[name] = time_artwork(name) if args.performance else check_artwork(name, args.output_dir)
            print(f"{name}: {'measured' if args.performance else 'exact'}", flush=True)
        filename = "compositing-performance.json" if args.performance else "intermediate-surfaces.json"
        (args.output_dir / filename).write_text(json.dumps(records, indent=2)+"\n", encoding="utf8")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
