"""Measure glyph-selection operations and matched uninstrumented artwork draws."""

import argparse
import gc
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns
import tracemalloc
from types import ModuleType

import numpy as np

from ascii_engine.glyphs.selection import build_pool_table, coordinate_hash, phased_variants, quantize_pool
from .launcher import ARTWORKS, CANDIDATE, init_headless, load_artwork, pygame
from .regression import PHASES


def paired(functions, batches, batch_size):
    samples = [[], []]
    for function in functions:
        function()
    for batch in range(batches):
        for index in (batch % 2, 1 - batch % 2):
            function = functions[index]
            start = perf_counter_ns()
            for _ in range(batch_size):
                function()
            samples[index].append((perf_counter_ns() - start) / batch_size / 1000)
    return {label: dict(zip(("p50_us", "p95_us"), np.percentile(values, (50, 95)).tolist(), strict=True))
            for label, values in zip(("original", "candidate"), samples, strict=True)}


def peak_bytes(function):
    gc.collect()
    tracemalloc.start()
    try:
        result = function()
        current, peak = tracemalloc.get_traced_memory()
        return {"output_bytes": result.nbytes, "retained_traced_bytes": current, "peak_traced_bytes": peak}
    finally:
        tracemalloc.stop()


def replay():
    fish = load_artwork("BETTA-FISH")
    rows, cols, pools = fish.ROWS, fish.COLS, fish.POOLS
    scaled = np.random.default_rng(761).uniform(-2, 6, (rows, cols))
    time = 8.45

    def authored_table():
        return np.array([[fish.C(pool[k % len(pool)]) for k in range(12)] for pool in pools])

    def authored_hash():
        r, c = np.mgrid[0:rows, 0:cols]
        return (r * 7919 + c * 104729) % 9973

    def authored_quantize():
        return np.clip(scaled.astype(int), 0, 3)

    def authored_variant():
        return (hashes + (time * 4 + hashes % 11).astype(int)) % 12

    hashes = authored_hash()
    table, level, variant = authored_table(), authored_quantize(), authored_variant()
    operations = {
        "pool_table": (authored_table, lambda: build_pool_table(pools)),
        "coordinate_grid": (authored_hash, lambda: coordinate_hash(rows, cols)),
        "quantize_scaled_brightness": (authored_quantize, lambda: quantize_pool(scaled)),
        "phased_variant": (authored_variant, lambda: phased_variants(hashes, time, 4)),
        "table_index": (lambda: table[level, variant], lambda: table[level, variant]),
        "combined_fill_with_cached_hash_and_table": (
            lambda: table[np.clip(scaled.astype(int), 0, 3), (hashes + (time * 4 + hashes % 11).astype(int)) % 12],
            lambda: table[quantize_pool(scaled), phased_variants(hashes, time, 4)],
        ),
    }
    results = {}
    for label, functions in operations.items():
        np.testing.assert_array_equal(functions[0](), functions[1]())
        results[label] = paired(functions, 41, 100)
        results[label]["allocation"] = {name: peak_bytes(function) for name, function in
                                        zip(("original", "candidate"), functions, strict=True)}
    return {"grid": [rows, cols], "dtype": scaled.dtype.str, "operations": results}


def baseline_candidate(name, revision):
    path = f"reference_foundation/candidate/{ARTWORKS[name]}"
    module = ModuleType("baseline_" + name)
    module.__file__ = str(Path(path).resolve())
    source = subprocess.check_output(["git", "show", f"{revision}:{path}"])
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def draw_timings(name, revision):
    artwork = baseline_candidate(name, revision)
    candidate = load_artwork(name, CANDIDATE)
    renderers = artwork.Renderer(), candidate.Renderer()
    center = PHASES[name][2][0]
    times = [center + (index - 36) / 30 for index in range(72)]
    for timestamp in times[:18]:
        for renderer in renderers:
            renderer.draw(timestamp)
    functions = tuple((lambda renderer=renderer, timestamps=iter(times[18:]): renderer.draw(next(timestamps)))
                      for renderer in renderers)
    return paired(functions, 53, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default="e727059")
    parser.add_argument("--output", type=Path, default=Path("captures/v2/r2.4/selection-performance.json"))
    parser.add_argument("--artwork", nargs="+", choices=ARTWORKS, default=list(ARTWORKS))
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        data = {"baseline": args.baseline, "replay": replay(), "artwork_draw": {}}
        for name in args.artwork:
            data["artwork_draw"][name] = [draw_timings(name, args.baseline) for _ in range(3)]
            print(f"{name}: three interleaved draw runs", flush=True)
    finally:
        pygame.quit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
