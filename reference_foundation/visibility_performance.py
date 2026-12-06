"""Replay real cell collisions and benchmark equivalent candidate rendering."""

import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np

from ascii_engine.visibility import far_to_near, stamp_ordered
from .camera_performance import measure
from .launcher import CANDIDATE, init_headless, load_artwork, pygame
from .regression import PHASES
from .selection_performance import draw_timings
from .visibility_review import POINT_SCENES


def sample_inputs(name, function):
    artwork = load_artwork(name, CANDIDATE)
    renderer = artwork.Renderer()
    retained = {}

    def returned(frame, event, _):
        if event == "return" and "order" in frame.f_locals:
            retained.update(frame.f_locals)

    def trace(frame, event, _):
        if event == "call" and frame.f_code.co_filename == artwork.__file__ and frame.f_code.co_name == function:
            return returned

    previous = sys.gettrace()
    sys.settrace(trace)
    try:
        renderer.draw(PHASES[name][2][0])
    finally:
        sys.settrace(previous)
    return retained


def point_replay(name, flat):
    sample = sample_inputs(name, "bodies")
    sx, sy, z, ok = (sample[key] for key in ("sx", "sy", "z", "ok"))
    rows, cols = sample["rows"], sample["cols"]
    depths = z[ok]
    shape = rows * cols if flat else (rows, cols)

    def flat_cell_indices():
        return sy[ok].astype(int) * cols + sx[ok].astype(int)

    flat_cells = flat_cell_indices()

    def grid_indices(source):
        return sy[source].astype(int), sx[source].astype(int)

    def positions(order):
        if flat:
            return flat_cells[order]
        return grid_indices(ok[order])

    expected_order = np.argsort(-depths)
    ordered = positions(expected_order)
    original_buffer, candidate_buffer = (np.full(shape, -1) for _ in range(2))
    source_indices = ok[expected_order]

    def original_stamp():
        original_buffer[ordered] = source_indices
        return original_buffer

    def candidate_stamp():
        stamp_ordered(candidate_buffer, ordered, source_indices)
        return candidate_buffer

    def original_visibility():
        if flat:
            indices = flat_cell_indices()
            order = np.argsort(-z[ok])
            destination = np.full(rows * cols, -1)
            destination[indices[order]] = ok[order]
        else:
            order = ok[np.argsort(-z[ok])]
            destination = np.full((rows, cols), -1)
            destination[sy[order].astype(int), sx[order].astype(int)] = order
        return destination

    def candidate_visibility():
        if flat:
            indices = flat_cell_indices()
            order = far_to_near(z[ok])
            destination = np.full(rows * cols, -1)
            stamp_ordered(destination, indices[order], ok[order])
        else:
            order = ok[far_to_near(z[ok])]
            destination = np.full((rows, cols), -1)
            stamp_ordered(destination, (sy[order].astype(int), sx[order].astype(int)), order)
        return destination

    winner = original_visibility().reshape(rows, cols)
    gathered = lambda: np.where((winner >= 0)[..., None], sample["rgb"][np.maximum(winner, 0)], 0.)
    index_control = flat_cell_indices if flat else lambda: grid_indices(source_indices)
    operations = {
        "depth_sort": (lambda: np.argsort(-depths), lambda: far_to_near(depths)),
        "cell_index_construction_control": (index_control, index_control),
        "ownership_stamp": (original_stamp, candidate_stamp),
        "color_gather_control": (gathered, gathered),
        "complete_ownership_after_filter": (original_visibility, candidate_visibility),
    }
    results = {key: measure(functions, 15) for key, functions in operations.items()}
    collisions = np.bincount(flat_cells, minlength=rows * cols)
    rejected = {}
    occupied = winner >= 0
    for label, alternate in (("stable_negated", np.argsort(-depths, kind="stable")),
                             ("reverse_ascending", np.argsort(depths)[::-1])):
        other = np.full(shape, -1)
        other[positions(alternate)] = ok[alternate]
        other = other.reshape(rows, cols)
        rejected[label] = {"different_winners": int(np.count_nonzero(other != winner)),
                           "different_depth_cells": int(np.count_nonzero(z[other[occupied]] != z[winner[occupied]]))}
    return {"input_points": len(z), "filtered_points": len(ok), "depth_dtype": z.dtype.str,
            "collision_cells": int(np.count_nonzero(collisions > 1)), "peak_multiplicity": int(collisions.max()),
            "operations": results, "rejected_sort_rewrites": rejected}


def rose_attribute_replay():
    d = sample_inputs("ROSE-BOUQUET", "frame")
    o, ix, iy = d["o"], d["ix"], d["iy"]
    shape = d["rows"], d["cols"]

    def authored():
        part, depth, lum, tag = np.full(shape, -1), np.full(shape, 99.), np.zeros(shape), np.zeros(shape, int)
        tint = np.zeros((*shape, 3), np.float32)
        part[iy, ix], depth[iy, ix], lum[iy, ix], tag[iy, ix], tint[iy, ix] = (
            d["K"][o], d["z"][o], d["shade"][o], d["T"][o], d["rgb"][o])
        return part, depth, lum, tag, tint

    return {"filtered_points": len(o), "unchanged_attribute_stamp": measure((authored, authored), 10)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default="4d04ba3")
    parser.add_argument("--artwork", nargs="+", choices=POINT_SCENES, default=POINT_SCENES)
    parser.add_argument("--output", type=Path, default=Path("captures/v2/r2.6a/visibility-performance.json"))
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        report = {"baseline": args.baseline,
                  "replay": {"BETTA-FISH": point_replay("BETTA-FISH", flat=True),
                             "DUO-OWL": point_replay("DUO-OWL", flat=False),
                             "ROSE-BOUQUET": rose_attribute_replay()}, "artwork_draw": {}}
        for name in args.artwork:
            report["artwork_draw"][name] = [draw_timings(name, args.baseline) for _ in range(3)]
            print(f"{name}: three paired draw runs", flush=True)
    finally:
        pygame.quit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
