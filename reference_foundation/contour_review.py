"""Trace exact contour and coverage values in the reference renderers."""

import argparse
import ast
from collections import Counter
import importlib.util
import inspect
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ascii_engine.visibility import contours
from .camera_review import Trace, sequences
from .launcher import ARTWORKS, CANDIDATE, init_headless, pygame
from .regression import PHASES, verify_inputs


SCOPES = {"bodies", "frame", "orrery", "glass", "scene", "letters", "curve_cells", "fin", "add"}
LOCALS = {"area", "ok", "cell", "cover", "body", "prt", "dep", "part", "depth", "pp", "pd",
          "nb", "nz", "other", "other_rose", "seam", "solid", "rim", "edge", "gx", "gy", "out",
          "L", "own", "bright", "char", "col", "tag", "front", "drawn", "steady", "occ",
          "outline", "visible", "dens", "length", "light", "sparkle", "edge_", "gxs", "gys", "oc", "sc",
          "jump", "off"}


def call(name, *args):
    return ast.Call(ast.Name(name, ast.Load()), list(args), [])


def observe(label, value):
    return call("_contour_record", ast.Constant(label), value)


class ContourProbe(ast.NodeTransformer):
    def __init__(self):
        self.function = ""

    def visit_FunctionDef(self, node):
        previous, self.function = self.function, node.name
        self.generic_visit(node)
        self.function = previous
        return node

    def visit_Assign(self, node):
        self.generic_visit(node)
        if self.function not in SCOPES:
            return node
        names = dict.fromkeys(item.id for target in node.targets for item in ast.walk(target)
                              if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store)
                              and item.id in LOCALS)
        return [node, *(ast.Expr(observe(f"{self.function}.{key}", ast.Name(key, ast.Load())))
                        for key in names)]

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        if (self.function in SCOPES and isinstance(node.target, ast.Name)
                and node.target.id in {"gx", "gy", "rim", "edge", "bright"}):
            key = node.target.id
            return [node, ast.Expr(observe(f"{self.function}.{key}.updated", ast.Name(key, ast.Load())))]
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        if self.function == "outline_letter":
            return ast.copy_location(observe("direction." + ast.unparse(node), node), node)
        if self.function not in SCOPES | {"occupied_other_part", "beyond_depth_gap"}:
            return node
        left = ast.unparse(node.left)
        if left in {"nz", "neighbor_depth"}:
            label = "neighbor.depth_inclusive" if isinstance(node.ops[0], ast.GtE) else "neighbor.depth"
        elif left in {"nb", "neighbor_part", "nb // 100"}:
            right = ast.unparse(node.comparators[0])
            label = "neighbor.part" if right in {"part", "prt"} else "neighbor.tag"
            if left == "nb // 100":
                label = "neighbor.flower"
            elif ast.unparse(node.comparators[0]) == "0":
                label = "neighbor.empty" if isinstance(node.ops[0], ast.Lt) else "neighbor.occupied"
        else:
            return node
        return ast.copy_location(observe(label, node), node)

    def visit_Call(self, node):
        self.generic_visit(node)
        callee = ast.unparse(node.func)
        if self.function == "bodies" and callee == "np.bincount":
            for parameter in node.keywords:
                if parameter.arg == "weights":
                    parameter.value = observe("coverage.eligible_weights", parameter.value)
            return ast.copy_location(observe("coverage.accumulated", node), node)
        if self.function in {"add", "fin"} and callee == "AREA.append":
            node.args[0] = observe("coverage.sample_weights", node.args[0])
        if callee == "outline_letter" and self.function in SCOPES:
            return ast.copy_location(call("_contour_snapshot", ast.Constant(self.function), node, call("locals")), node)
        return node

    def visit_Return(self, node):
        self.generic_visit(node)
        if node.value is not None and self.function == "outline_letter":
            node.value = observe("direction.glyphs", node.value)
        return node


class ContourTrace(Trace):
    def __init__(self, oracle=None, *, make_maps=False):
        super().__init__(oracle)
        self.make_maps = make_maps
        self.flags = {}
        self.maps = {}
        self.edges = {}
        self.current_neighbor = None

    def record(self, label, value):
        if self.make_maps and isinstance(value, np.ndarray) and value.ndim == 2:
            if label.endswith(".nb"):
                self.current_neighbor = value
            if label == "bodies.cover":
                self.maps["Coverage"] = value.copy()
            if label in {"neighbor.empty", "neighbor.part", "neighbor.depth"}:
                mask = value
                if label != "neighbor.empty" and self.current_neighbor is not None:
                    mask = value & (self.current_neighbor >= 0)
                if label in self.flags:
                    self.flags[label] |= mask
                else:
                    self.flags[label] = mask.copy()
        return super().record(label, value)

    def snapshot(self, scope, glyphs, context):
        mask = context.get("drawn") if scope == "glass" else context.get("edge")
        if not isinstance(mask, np.ndarray):
            return glyphs
        emitted = self.record(f"{scope}.emitted_contour", np.where(mask, glyphs, 0))
        self.edges[scope] = emitted
        if self.make_maps and scope == "glass" and "glass" not in self.maps:
            self.maps["glass"] = {name: context[key] for name, key in
                                  (("Glass ray hit", "hit"), ("Front glass", "front"), ("Rim", "rim"))}
            self.maps["glass"]["Contour glyph"] = emitted
        elif self.make_maps and "body_panels" not in self.maps:
            occupancy = context.get("body", context.get("solid", mask))
            panels = {"Occupancy": occupancy, "Contour glyph": emitted}
            for name, key in (("Empty neighbor", "neighbor.empty"),
                              ("Occupied part change", "neighbor.part"), ("Occupied depth jump", "neighbor.depth")):
                flag = self.flags.get(key)
                if flag is not None and flag.shape == mask.shape:
                    panels[name] = flag & occupancy
            self.maps["body_panels"] = panels
        return glyphs


def load_probed(name, root):
    path = root / ARTWORKS[name]
    spec = importlib.util.spec_from_file_location("reference_" + name, path)
    module = importlib.util.module_from_spec(spec)
    module._contour_record = lambda _, value: value
    module._contour_snapshot = lambda _, value, __: value
    tree = ContourProbe().visit(ast.parse(path.read_bytes()))
    exec(compile(ast.fix_missing_locations(tree), str(path), "exec"), module.__dict__)
    for name in ("outline_letter", "beyond_depth_gap", "occupied_other_part"):
        probe = getattr(contours, name)
        if getattr(module, name, None) is not probe:
            continue
        tree = ContourProbe().visit(ast.parse(inspect.getsource(probe)))
        exec(compile(ast.fix_missing_locations(tree), inspect.getfile(probe), "exec"), module.__dict__)
    return module


def draw(module, renderer, time, trace):
    module._contour_record = trace.record
    module._contour_snapshot = trace.snapshot
    trace.record("rgb", np.frombuffer(pygame.image.tobytes(renderer.draw(time), "RGB"), np.uint8))


def panel(values, title):
    background = np.array([12, 20, 33], dtype=np.uint8)
    if title == "Coverage":
        ink = np.clip(values, 0, 1)[..., None]
        colors = (background + ink * np.array([239, 151, 47])).astype(np.uint8)
    elif title == "Contour glyph":
        glyph = values.astype(np.int64)
        palette = np.stack(((glyph * 113) % 164 + 91, (glyph * 23) % 154 + 101, (glyph * 61) % 154 + 101), -1)
        colors = np.where(glyph[..., None] != 0, palette, background).astype(np.uint8)
    else:
        colors = np.where(values[..., None], [101, 213, 218], background).astype(np.uint8)
    return Image.fromarray(colors)


def sheet(path, left, right, scope="body_panels"):
    first, second = left.get(scope, {}), right.get(scope, {})
    views = [(title, first[title], second[title]) for title in first]
    if scope == "body_panels" and "Coverage" in left:
        views.append(("Coverage", left["Coverage"], right["Coverage"]))
    if not views:
        return
    rows, cols = views[0][1].shape
    tw, th = cols * 2 + 14, rows * 2 + 24
    display = Image.new("RGB", (tw * len(views), th * 2), "#151f30")
    text = ImageDraw.Draw(display)
    for i, (title, a, b) in enumerate(views):
        for row, (label, values) in enumerate((("Upstream", a), ("Candidate", b))):
            x, y = i * tw + 7, row * th
            text.text((x, y + 3), f"{label} / {title}", fill="white")
            display.paste(panel(values, title).resize((cols * 2, rows * 2), Image.Resampling.NEAREST), (x, y + 19))
    display.save(path)


def audit(name, upstream, output):
    a, b = (load_probed(name, root) for root in (upstream, CANDIDATE))
    stages, hashes, windows = Counter(), {}, []
    capture_at, capture_phase = PHASES[name][2]
    if name == "SNOW-GLOBE":
        capture_at, capture_phase = PHASES[name][3]
    output.mkdir(parents=True, exist_ok=True)
    for label, ticks in sequences(name, a):
        ra, rb = a.Renderer(), b.Renderer()
        frames, prior_edges = [], {}
        for time in ticks:
            capture = label == capture_phase and time == capture_at
            old = ContourTrace(make_maps=capture)
            new = ContourTrace(old.samples, make_maps=capture)
            try:
                draw(a, ra, time, old)
                draw(b, rb, time, new)
                if old.counts != new.counts:
                    raise RuntimeError("observation counts differ")
            except RuntimeError as error:
                raise RuntimeError(f"{name} {label} {time!r}: {error}") from error
            stages.update(new.counts)
            hashes.update({key: {"time": time, "sha256": digest.hexdigest()} for key, digest in new.digests.items()})
            changes = {key: int(np.count_nonzero(value != prior_edges[key]))
                       for key, value in new.edges.items() if key in prior_edges}
            prior_edges = new.edges
            frames.append({"time": time, "rgb_sha256": new.digests["rgb"].hexdigest(), "contour_transition_cells": changes})
            if capture:
                sheet(output / "contour-comparison.png", old.maps, new.maps)
                if "glass" in old.maps:
                    sheet(output / "glass-contour-comparison.png", old.maps, new.maps, "glass")
        windows.append({"label": label, "frames": frames})
    report = {"frames_exact": stages.pop("rgb"), "observations_exact": sum(stages.values()),
              "coverage_observations_exact": sum(v for k, v in stages.items()
                                                if k.startswith("coverage.") or k in
                                                {"bodies.cover", "fin.area", "bodies.bright.updated"}),
              "stage_counts": stages, "stage_hashes": hashes, "windows": windows}
    (output / "contour-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"{name}: {report['frames_exact']} exact RGB frames and {report['observations_exact']} observations", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--artwork", nargs="+", choices=ARTWORKS, default=list(ARTWORKS))
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.6b"))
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
