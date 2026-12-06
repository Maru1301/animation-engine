"""Replay measured spatial workloads and benchmark matched uninstrumented draws."""

import argparse
from contextlib import ExitStack
import gc
import json
import os
from pathlib import Path
import tracemalloc
from unittest.mock import patch

import numpy as np

from ascii_engine.camera import camera_basis, project_grid, transform_relative_to_eye, transform_with_eye_offset
from .launcher import ARTWORKS, CANDIDATE, init_headless, load_artwork, pygame
from .regression import PHASES
from .selection_performance import draw_timings, paired


def allocation(function):
    gc.collect()
    tracemalloc.start()
    try:
        value = function()
        _, peak = tracemalloc.get_traced_memory()
        values = value if isinstance(value, tuple) else (value,)
        return {"peak_traced_bytes": peak, "result_array_bytes": sum(value.nbytes for value in values)}
    finally:
        tracemalloc.stop()


def observed_inputs(name, functions):
    module = load_artwork(name, CANDIDATE)
    captured = {}
    with ExitStack() as stack:
        for label in functions:
            actual = getattr(module, label)

            def observe(points, *args, _actual=actual, _label=label, **kwargs):
                if _label not in captured or points.size > captured[_label][0].size:
                    captured[_label] = (points.copy(), args, kwargs)
                return _actual(points, *args, **kwargs)

            stack.enter_context(patch.object(module, label, side_effect=observe))
        module.Renderer().draw(PHASES[name][2][0])
    return captured


def measure(functions, batch_size):
    a, b = (fn() for fn in functions)
    for before, after in zip(a if isinstance(a, tuple) else (a,), b if isinstance(b, tuple) else (b,), strict=True):
        assert (before.dtype, before.shape, before.tobytes()) == (after.dtype, after.shape, after.tobytes())
    return {**paired(functions, 31, batch_size),
            "allocation": {key: allocation(fn) for key, fn in zip(("original", "candidate"), functions, strict=True)}}


def replay():
    fish = load_artwork("BETTA-FISH")
    eye, target = fish.EYE_POS, fish.TARGET
    upstream = observed_inputs("BETTA-FISH", ("transform_with_eye_offset", "project_grid"))
    points, (basis, eye_camera), _ = upstream["transform_with_eye_offset"]
    cam, (cols, rows, aspect, zoom), settings = upstream["project_grid"]
    centre, floor = settings["vertical_center"], settings["depth_floor"]
    other, (cap_eye, cap_basis), _ = observed_inputs("CAPYBARA", ("transform_relative_to_eye",))[
        "transform_relative_to_eye"]

    def original_basis():
        forward = fish.unit(target - eye)
        right = fish.unit(np.cross(forward, [0, 1.0, 0]))
        return np.stack([right, np.cross(right, forward), forward])

    def original_projection(camera_points):
        z = camera_points[..., 2]
        zz = np.maximum(z, floor)
        return ((0.5 + camera_points[..., 0] / zz * zoom * 0.5) * cols,
                (centre - camera_points[..., 1] / zz * zoom * 0.5 * aspect) * rows, z)

    def project(camera_points):
        return project_grid(camera_points, cols, rows, aspect, zoom, **settings)

    sx, sy, z = (value.ravel() for value in original_projection(cam))
    original_mask = lambda: np.flatnonzero((sx >= 0) & (sx < cols) & (sy >= 0) & (sy < rows) & (z > .3))
    inside = original_mask()
    indices = lambda: (sy[inside].astype(int), sx[inside].astype(int))
    # Bounds and index conversion still run at the original artwork call site.
    operations = {
        "basis": (original_basis, lambda: camera_basis(eye, target, [0, 1.0, 0], 1e-12), 50, 1),
        "rotate_then_translate": (lambda: points @ basis.T - eye_camera,
                                  lambda: transform_with_eye_offset(points, basis, eye_camera), 10, points.size // 3),
        "translate_then_rotate": (lambda: (other - cap_eye) @ cap_basis.T,
                                  lambda: transform_relative_to_eye(other, cap_eye, cap_basis), 10, len(other)),
        "perspective": (lambda: original_projection(cam), lambda: project(cam), 15, z.size),
        "authored_bounds_control": (original_mask, original_mask, 15, z.size),
        "authored_integer_control": (indices, indices, 15, len(inside)),
        "complete_projection": (lambda: original_projection(points @ basis.T - eye_camera),
                                lambda: project(transform_with_eye_offset(points, basis, eye_camera)),
                                10, points.size // 3),
    }
    regular = transform_with_eye_offset(points, basis, eye_camera)
    changed = transform_relative_to_eye(points, eye, basis)
    rejected = {"betta_alternative_order_different_scalars": int(np.count_nonzero(
        regular.view(np.uint64) != changed.view(np.uint64)))}
    rose, _, _ = observed_inputs("ROSE-BOUQUET", ("look",))["look"]
    original_rose = load_artwork("ROSE-BOUQUET")
    authored = np.stack(original_rose.look(rose), axis=-1)
    matrix = (rose - original_rose.EYE32) @ np.stack(
        [original_rose._RIGHT, original_rose._UP, original_rose._FWD]).T
    rejected["rose_batched_matrix_different_scalars"] = int(np.count_nonzero(
        authored.view(np.uint32) != matrix.view(np.uint32)))
    rejected["rose_test_points"] = len(rose)
    return ({"operations": {label: {"points": count, **measure((a, b), batch)}
                            for label, (a, b, batch, count) in operations.items()},
             "grid": [cols, rows], "aspect": aspect, "camera_dtype": cam.dtype.str,
             "rejected_rewrites": rejected})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default="67b0af1")
    parser.add_argument("--artwork", nargs="+", choices=ARTWORKS,
                        default=["BETTA-FISH", "DUO-OWL", "EIFFEL-TOWER", "CAPYBARA", "SNOW-GLOBE", "UNIVERSE"])
    parser.add_argument("--output", type=Path, default=Path("captures/v2/r2.5/camera-performance.json"))
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        result = {"baseline": args.baseline, "replay": replay(), "artwork_draw": {}}
        for name in args.artwork:
            result["artwork_draw"][name] = [draw_timings(name, args.baseline) for _ in range(3)]
            print(f"{name}: three interleaved uninstrumented draw runs", flush=True)
    finally:
        pygame.quit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
