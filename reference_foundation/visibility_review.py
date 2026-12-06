"""Compare live point-order, ownership, and attribute stamps against upstream."""

import argparse
import ast
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .camera_review import Trace, sequences
from .launcher import ARTWORKS, CANDIDATE, init_headless, pygame
from .regression import PHASES, verify_inputs


POINT_SCENES = ("BETTA-FISH", "DUO-OWL", "CAPYBARA", "EIFFEL-TOWER", "ROSE-BOUQUET", "SNOW-GLOBE")
SCOPES = {"bodies", "frame", "ground_layer", "glass", "dots", "draw"}
ARRAYS = {"sx", "sy", "z", "ok", "order", "o", "ix", "iy", "cell", "gi", "g", "body", "cover",
          "part", "prt", "dep", "depth", "own", "lum", "L", "tag", "tint", "col", "char", "dim",
          "solid", "pp", "pd", "edge", "static", "steady", "moving", "front", "rim", "drawn", "real",
          "depm", "d_depth", "s_depth", "hit", "out"}
ATTRIBUTES = {"part", "rgb", "glyph", "lum", "dim", "area", "shade", "K", "T", "POOL"}


def call(name, *args):
    return ast.Call(ast.Name(name, ast.Load()), list(args), [])


def observed(label, value):
    return call("_visibility_record", ast.Constant(label), value)


def stamp_probe(name, buffer):
    return ast.Expr(call(name, ast.Name(buffer, ast.Load()), call("locals")))


class OwnershipProbe(ast.NodeTransformer):
    def __init__(self):
        self.function = ""

    def visit_FunctionDef(self, node):
        previous, self.function = self.function, node.name
        self.generic_visit(node)
        self.function = previous
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if self.function not in {"bodies", "frame", "ground_layer"} or not node.args:
            return node
        callee = ast.unparse(node.func)
        argument = node.args[0]
        if (callee == "np.argsort" and isinstance(argument, ast.UnaryOp)
                and isinstance(argument.op, ast.USub) and ast.unparse(argument.operand) in {"z", "z[ok]"}):
            argument.operand = observed(f"{self.function}.sort_depth", argument.operand)
            return ast.copy_location(observed(f"{self.function}.sort_indices", node), node)
        if callee == "far_to_near":
            node.args[0] = observed(f"{self.function}.sort_depth", argument)
            return ast.copy_location(observed(f"{self.function}.sort_indices", node), node)
        if callee == "stamp_ordered" and ast.unparse(argument) == "gi":
            node.args[1] = call("_visibility_cells", node.args[1])
            node.args[2] = observed("stamp.source_indices", node.args[2])
        return node

    def visit_Subscript(self, node):
        self.generic_visit(node)
        if (self.function in {"bodies", "frame"} and isinstance(node.ctx, ast.Load)
                and isinstance(node.value, ast.Name) and node.value.id in ATTRIBUTES):
            return ast.copy_location(observed(f"{self.function}.gather.{node.value.id}", node), node)
        return node

    def visit_Expr(self, node):
        self.generic_visit(node)
        if (self.function == "bodies" and isinstance(node.value, ast.Call)
                and ast.unparse(node.value.func) == "stamp_ordered"):
            return [node, stamp_probe("_visibility_winners", "gi")]
        return node

    def visit_Assign(self, node):
        self.generic_visit(node)
        if self.function not in SCOPES:
            return node
        target = node.targets[0]
        if isinstance(target, ast.Subscript) and ast.unparse(target.value) == "gi":
            target.slice = call("_visibility_cells", target.slice)
            node.value = observed("stamp.source_indices", node.value)
            return [node, stamp_probe("_visibility_winners", "gi")]
        if (self.function == "frame" and isinstance(target, ast.Tuple)
                and ast.unparse(target.elts[0]) == "part[iy, ix]"):
            return [node, ast.Expr(call("_visibility_rose", call("locals")))]
        names = dict.fromkeys(item.id for target in node.targets for item in ast.walk(target)
                              if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store) and item.id in ARRAYS)
        return [node, *(ast.Expr(observed(f"{self.function}.{name}", ast.Name(name, ast.Load())))
                        for name in names)]


class OwnershipTrace(Trace):
    def __init__(self, oracle=None):
        super().__init__(oracle)
        self.indices = None
        self.maps = []
        self.collisions = Counter()

    def cells(self, cells):
        self.indices = cells
        return self.record("stamp.ordered_cells", cells)

    def winners(self, winners, locals_):
        rows, cols = locals_["rows"], locals_["cols"]
        flat = self.indices if isinstance(self.indices, np.ndarray) else self.indices[0] * cols + self.indices[1]
        counts = np.bincount(flat, minlength=rows * cols).reshape(rows, cols)
        winners = winners.reshape(rows, cols)
        self.record("stamp.collision_multiplicity", counts)
        self.record("stamp.winners", winners)
        n = int(np.count_nonzero(counts > 1))
        self.collisions.update({"stamps": 1, "points": len(flat), "collision_cells": n,
                                "occupied_cells": int(np.count_nonzero(counts))})
        self.collisions["peak_multiplicity"] = max(self.collisions["peak_multiplicity"], int(counts.max()))
        # Group exact equal-depth collisions by cell and depth. Counting adjacent
        # equal pairs in that order gives one observation per duplicate tie.
        if len(flat):
            ordered = locals_["order"]
            if isinstance(self.indices, np.ndarray):
                ordered = locals_["ok"][ordered]
            if "o" in locals_:
                ordered = locals_["o"]
            depths = locals_["z"][ordered]
            by_cell = np.lexsort((depths, flat))
            i, j = by_cell[1:], by_cell[:-1]
            self.collisions["equal_depth_pairs"] += int(np.count_nonzero((flat[i] == flat[j]) & (depths[i] == depths[j])))
        source_parts = locals_["K"] if "K" in locals_ else locals_["part"]
        part = np.where(winners >= 0, source_parts[np.maximum(winners, 0)], -1) if source_parts.size else winners
        self.record("stamp.winner_parts", part)
        self.maps.append((winners.copy(), part.copy(), counts))

    def rose(self, locals_):
        self.record("stamp.source_indices", locals_["o"])
        iy, ix = self.cells((locals_["iy"], locals_["ix"]))
        shadow = np.full(locals_["part"].shape, -1)
        shadow[iy, ix] = locals_["o"]
        self.winners(shadow, locals_)
        populated = shadow >= 0
        selected = shadow[populated]
        sources = {"part": "K", "depth": "z", "lum": "shade", "tag": "T", "tint": "rgb"}
        for dst, src in sources.items():
            actual = self.record(f"rose.stamped.{dst}", locals_[dst])
            expected = locals_[src][selected].astype(actual.dtype, copy=False)
            if actual[populated].tobytes() != expected.tobytes():
                raise RuntimeError(f"Rose parallel stamp {dst} does not correspond to the shadow winner")


def load_probed(name, root):
    path = root / ARTWORKS[name]
    spec = importlib.util.spec_from_file_location("reference_" + name, path)
    module = importlib.util.module_from_spec(spec)
    module._visibility_record = lambda _, value: value
    module._visibility_cells = lambda cells: cells
    module._visibility_winners = module._visibility_rose = lambda *args: None
    tree = OwnershipProbe().visit(ast.parse(path.read_bytes()))
    exec(compile(ast.fix_missing_locations(tree), str(path), "exec"), module.__dict__)
    return module


def draw(module, renderer, timestamp, trace):
    module._visibility_record = trace.record
    module._visibility_cells = trace.cells
    module._visibility_winners = trace.winners
    module._visibility_rose = trace.rose
    rgb = pygame.image.tobytes(renderer.draw(timestamp), "RGB")
    trace.record("rgb", np.frombuffer(rgb, np.uint8))


def colored(grid):
    channel = (grid.astype(np.int64) + 3) * 2654435761
    return np.where(grid[..., None] < 0, np.array([9, 15, 25]),
                    np.stack([84 + ((channel >> bits) % 172) for bits in (0, 8, 16)], axis=-1)).astype(np.uint8)


def write_sheet(path, original, candidate, timestamp, pass_index):
    rows, cols = original[0].shape
    panel_width = cols * 2 + 14
    sheet = Image.new("RGB", (panel_width * 3, (rows * 2 + 24) * 2 + 24), "#121924")
    pen = ImageDraw.Draw(sheet)
    pen.text((7, 5), f"{timestamp:.3f}s  |  pass {pass_index + 1}  |  colors mark indices or counts", fill="white")
    for row, (label, maps) in enumerate((("Pinned source", original), ("Candidate", candidate))):
        for col, (title, grid) in enumerate(zip(("Winning point", "Part ID", "Collision count"), maps, strict=True)):
            left, top = col * panel_width + 7, row * (rows * 2 + 24) + 25
            pen.text((left, top), f"{label} / {title}", fill="white")
            palette_input = np.where(grid > 0, grid, -1) if col == 2 else grid
            tile = Image.fromarray(colored(palette_input))
            sheet.paste(tile.resize((cols * 2, rows * 2), Image.Resampling.NEAREST), (left, top + 18))
    sheet.save(path)


def audit(name, upstream, output):
    original, candidate = (load_probed(name, root) for root in (upstream, CANDIDATE))
    counts, collision, hashes = Counter(), Counter(), {}
    windows = []
    output.mkdir(parents=True, exist_ok=True)
    for label, times in sequences(name, original):
        a, b = original.Renderer(), candidate.Renderer()
        ordered = []
        previous = {}
        for time in times:
            expected = OwnershipTrace()
            actual = OwnershipTrace(expected.samples)
            try:
                draw(original, a, time, expected)
                draw(candidate, b, time, actual)
                if expected.counts != actual.counts or expected.collisions != actual.collisions:
                    raise RuntimeError("observation counts or collision counters differ")
            except RuntimeError as error:
                raise RuntimeError(f"{name} {label} {time!r}: {error}") from error
            counts.update(actual.counts)
            peak = max(collision["peak_multiplicity"], actual.collisions["peak_multiplicity"])
            collision.update(actual.collisions)
            collision["peak_multiplicity"] = peak
            hashes.update({key: {"time": time, "sha256": digest.hexdigest()}
                           for key, digest in actual.digests.items()})
            transitions = []
            for index, (winners, parts, _) in enumerate(actual.maps):
                if index in previous:
                    last_winners, last_parts = previous[index]
                    transitions.append({"pass": index + 1,
                                        "changed_point_indices": int(np.count_nonzero(winners != last_winners)),
                                        "changed_part_cells": int(np.count_nonzero(parts != last_parts))})
            previous = {index: (winners, parts) for index, (winners, parts, _) in enumerate(actual.maps)}
            ordered.append({"time": time, "rgb_sha256": actual.digests["rgb"].hexdigest(),
                            "collision_cells": actual.collisions["collision_cells"],
                            "transitions_from_preceding_draw": transitions})
            if label == PHASES[name][2][1] and time == PHASES[name][2][0]:
                for index, (u, v) in enumerate(zip(expected.maps, actual.maps, strict=True)):
                    write_sheet(output / f"ownership-pass-{index + 1}.png", u, v, time, index)
        windows.append({"label": label, "frames": ordered})
    report = {"frames_exact": counts.pop("rgb"), "observations_exact": sum(counts.values()),
              "stage_counts": counts, "collisions": collision, "stage_hashes": hashes, "windows": windows}
    (output / "visibility-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"{name}: {report['frames_exact']} exact RGB frames, "
          f"{report['observations_exact']} exact ownership observations", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--artwork", nargs="+", choices=POINT_SCENES, default=POINT_SCENES)
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.6a"))
    args = parser.parse_args()
    verify_inputs(args.upstream)
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        for name in args.artwork:
            audit(name, args.upstream, args.output_dir / name.lower())
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
