"""Benchmark the contour extraction on actual projected cell buffers."""

import argparse
import json
import os
from pathlib import Path

import numpy as np

from ascii_engine.visibility.contours import beyond_depth_gap, occupied_other_part, outline_letter, part_depth_neighbor
from .camera_performance import measure
from .launcher import init_headless, load_artwork, pygame
from .selection_performance import draw_timings
from .visibility_performance import POINT_SCENES, sample_inputs


def replay():
    fish = load_artwork("BETTA-FISH")
    state = sample_inputs("BETTA-FISH", "bodies")
    part, depth, solid, pp, pd = (state[key] for key in ("prt", "dep", "solid", "pp", "pd"))
    rows, cols = part.shape
    neighbor, farther = pp[1:rows + 1, 2:cols + 2], pd[1:rows + 1, 2:cols + 2]
    gx, gy = state["gx"], state["gy"]
    occupancy = lambda: neighbor < 0
    padding = lambda: (np.pad(part, 1, constant_values=-1), np.pad(depth, 1, constant_values=np.inf))
    original_neighbor = lambda: (pp[1:rows + 1, 2:cols + 2], pd[1:rows + 1, 2:cols + 2])
    original_compare = lambda: ((neighbor >= 0) & (neighbor != part), farther > depth + .035)
    candidate_compare = lambda: (occupied_other_part(neighbor, part), beyond_depth_gap(farther, depth, .035))
    cover = lambda: np.clip(np.bincount(state["cell"], weights=state["area"][state["ok"]],
                                        minlength=rows * cols), 0, 1).reshape(rows, cols)

    def original():
        p, d = padding()
        edge = np.zeros_like(solid)
        x, y = np.zeros(part.shape), np.zeros(part.shape)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                nb, nz = p[1 + dy:rows + 1 + dy, 1 + dx:cols + 1 + dx], d[
                    1 + dy:rows + 1 + dy, 1 + dx:cols + 1 + dx]
                other = (nb >= 0) & (nb != part)
                seam = fish.HARD[np.maximum(part, 0)] & other & fish.HARD[np.maximum(nb, 0)] & (part < nb)
                out = solid & ((nb < 0) | (other & (nz > depth + .035)) | seam)
                x += dx * out
                y += dy * out
                if dx == 0 or dy == 0:
                    edge |= out
        return edge, fish.outline_letter(x, y)

    def candidate():
        p, d = padding()
        edge = np.zeros_like(solid)
        x, y = np.zeros(part.shape), np.zeros(part.shape)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                nb, nz = part_depth_neighbor(p, d, rows, cols, dy, dx)
                other = occupied_other_part(nb, part)
                seam = fish.HARD[np.maximum(part, 0)] & other & fish.HARD[np.maximum(nb, 0)] & (part < nb)
                out = solid & ((nb < 0) | (other & beyond_depth_gap(nz, depth, .035)) | seam)
                x += dx * out
                y += dy * out
                if dx == 0 or dy == 0:
                    edge |= out
        return edge, outline_letter(x, y)

    operations = {
        "unchanged_padding": (padding, padding),
        "neighbor_views": (original_neighbor, lambda: part_depth_neighbor(pp, pd, rows, cols, 0, 1)),
        "unchanged_occupancy_test": (occupancy, occupancy),
        "part_and_depth_masks": (original_compare, candidate_compare),
        "directional_glyph_masks": (lambda: fish.outline_letter(gx, gy), lambda: outline_letter(gx, gy)),
        "unchanged_weighted_coverage": (cover, cover),
        "complete_contour": (original, candidate),
    }
    weighted = cover()
    counted = np.clip(np.bincount(state["cell"], minlength=rows * cols), 0, 1).reshape(rows, cols)
    border = np.arange(12).reshape(3, 4)
    padded = np.pad(border, 1, constant_values=-1)
    expected, _ = part_depth_neighbor(padded, padded, 3, 4, 0, 1)
    return {"grid": [rows, cols], "eligible_points": len(state["cell"]),
            "rejected_rewrites": {"count_instead_of_area_changed_cells": int(np.count_nonzero(weighted != counted)),
                                  "wrapping_shift_changed_border_cells": int(np.count_nonzero(
                                      expected != np.roll(border, -1, axis=1)))},
            "operations": {name: measure(functions, 10) for name, functions in operations.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default="70d1fcb")
    parser.add_argument("--artwork", nargs="+", choices=POINT_SCENES, default=POINT_SCENES)
    parser.add_argument("--output", type=Path, default=Path("captures/v2/r2.6b/contour-performance.json"))
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        report = {"baseline": args.baseline, "replay": replay(), "artwork_draw": {}}
        for name in args.artwork:
            report["artwork_draw"][name] = [draw_timings(name, args.baseline) for _ in range(3)]
            print(f"{name}: three interleaved draw runs", flush=True)
    finally:
        pygame.quit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
