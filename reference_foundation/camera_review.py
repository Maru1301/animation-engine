"""Trace actual spatial expressions during ordered oracle and candidate playback."""

import argparse
import ast
from collections import Counter
import hashlib
import importlib.util
import inspect
import json
import os
from pathlib import Path

import numpy as np

from ascii_engine.camera import project_grid
from .launcher import ARTWORKS, CANDIDATE, UPSTREAM, advance, init_headless, pygame
from .regression import PHASES, verify_inputs


BOUNDARIES = {"to_cam", "project_cam", "project", "look", "camera", "far_camera", "orrery_camera",
              "cell_rays", "to_screen", "planes", "place", "street_cam"}
LOCAL_STAGES = {"frame", "bodies", "scene", "curve_cells", "dots", "stars", "orrery",
                "glass", "globe_cells", "ground_layer", "beacon", "layers", "camera",
                "far_camera", "orrery_camera", "paint", "letters", "draw_slices", "tower_at"}
LOCAL_ARRAYS = {"target", "focus", "look", "eye", "lens", "basis", "M", "A", "b", "shift", "centre", "z", "zz", "depth",
                "rays", "cam", "sx", "sy", "ix", "iy", "qx", "qy", "ok", "o", "order", "cell",
                "front", "rim", "hit", "dep", "P", "Pm", "aspect"}
IMPORT_VALUES = ("EYE", "EYE_POS", "TARGET", "BASIS", "_RIGHT", "_UP", "_FWD", "EYE32", "EYE_CAM",
                 "CAM_T", "ZOOM", "FOCAL", "MIDDLE", "HORIZON", "LENS0")


def record_call(label, value):
    return ast.Call(ast.Name("_camera_record", ast.Load()), [ast.Constant(label), value], [])


class SpatialProbe(ast.NodeTransformer):
    def __init__(self):
        self.scope = []

    @property
    def function(self):
        return self.scope[-1] if self.scope else ""

    def visit_FunctionDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()
        if node.name in BOUNDARIES:
            arguments = [arg.arg for arg in node.args.args if arg.arg != "self"]
            params = ast.Tuple([ast.Name(name, ast.Load()) for name in arguments], ast.Load())
            node.body.insert(0, ast.Expr(record_call(f"{node.name}.inputs", params)))
        return node

    def visit_Return(self, node):
        self.generic_visit(node)
        if node.value is not None and self.function in BOUNDARIES:
            node.value = record_call(f"{self.function}.result", node.value)
        return node

    def visit_Assign(self, node):
        self.generic_visit(node)
        if self.function not in LOCAL_STAGES:
            return node
        names = dict.fromkeys(part.id for target in node.targets for part in ast.walk(target)
                              if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store)
                              and part.id in LOCAL_ARRAYS)
        return [node, *(ast.Expr(record_call(f"{self.function}.{name}", ast.Name(name, ast.Load())))
                        for name in names)]

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if not self.function:
            return node
        if (isinstance(node.op, ast.Sub) and ast.unparse(node.right) == "EYE_CAM"
                and isinstance(node.left, ast.BinOp) and isinstance(node.left.op, ast.MatMult)
                and isinstance(node.left.right, ast.Attribute) and node.left.right.attr == "T"):
            node.left.left = record_call("transform.world", node.left.left)
            return ast.copy_location(record_call("transform.camera", node), node)
        if (isinstance(node.op, ast.MatMult) and ast.unparse(node.right) == "basis.T"
                and isinstance(node.left, ast.BinOp) and isinstance(node.left.op, ast.Sub)
                and ast.unparse(node.left.right) == "eye" and self.function == "project"):
            node.left.left = record_call("transform.world", node.left.left)
            return ast.copy_location(record_call("transform.camera", node), node)
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id in {
                "transform_with_eye_offset", "transform_relative_to_eye"} and self.function:
            node.args[0] = record_call("transform.world", node.args[0])
            return ast.copy_location(record_call("transform.camera", node), node)
        if (self.function in {"project_cam", "project", "project_grid"}
                and ast.unparse(node.func) == "np.maximum"):
            return ast.copy_location(record_call("projection.divisor", node), node)
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        if self.function in LOCAL_STAGES and len(node.ops) == 1:
            value = node.left
            if isinstance(value, ast.Subscript):
                value = value.value
            if isinstance(value, ast.Name) and value.id in {"sx", "sy", "ix", "iy", "qx", "qy", "z", "pz"}:
                check = "depth_test" if value.id in {"z", "pz"} else "screen_test"
                return ast.copy_location(record_call(f"{self.function}.{check}", node), node)
        return node


class Trace:
    """Compare raw observations in order and store compact per-signal summaries."""

    def __init__(self, oracle=None):
        self.oracle = oracle
        self.samples = {}
        self.digests = {}
        self.counts = Counter()
        self.special_values = Counter()
        self.max_points = Counter()

    def record(self, label, value):
        if isinstance(value, tuple):
            for index, component in enumerate(value):
                self.record(f"{label}.{index}", component)
            return value
        if isinstance(value, dict):
            for key, component in value.items():
                self.record(f"{label}.{key}", component)
            return value
        if not isinstance(value, (np.ndarray, np.generic, float, int)):
            return value
        a = np.asarray(value)
        sample = (a.dtype.str, a.shape, a.tobytes())
        index = self.counts[label]
        if self.oracle is None:
            self.samples.setdefault(label, []).append(sample)
        elif label not in self.oracle or index >= len(self.oracle[label]) or sample != self.oracle[label][index]:
            raise RuntimeError(f"{label} observation {index} differs in dtype, shape or raw bytes")
        self.counts[label] += 1
        if label not in self.digests:
            self.digests[label] = hashlib.sha256()
        digest = self.digests[label]
        digest.update(repr(sample[:2]).encode("ascii"))
        digest.update(sample[2])
        if a.dtype.kind == "f" and label != "rgb":
            self.special_values[f"{label}.negative_zero"] += int(np.count_nonzero((a == 0) & np.signbit(a)))
            self.special_values[f"{label}.nan"] += int(np.count_nonzero(np.isnan(a)))
        if a.ndim and label != "rgb":
            self.max_points[label] = max(self.max_points[label], a.shape[0])
        return value


def load_probed(name, root):
    path = root / ARTWORKS[name]
    spec = importlib.util.spec_from_file_location("reference_" + name, path)
    module = importlib.util.module_from_spec(spec)
    module._camera_record = lambda _, value: value
    tree = SpatialProbe().visit(ast.parse(path.read_bytes()))
    exec(compile(ast.fix_missing_locations(tree), str(path), "exec"), module.__dict__)
    if hasattr(module, "project_grid"):
        tree = SpatialProbe().visit(ast.parse(inspect.getsource(project_grid)))
        exec(compile(ast.fix_missing_locations(tree), inspect.getfile(project_grid), "exec"), module.__dict__)
    return module


def sequences(name, artwork):
    for at, label in PHASES[name]:
        yield label, [at + step / 30 for step in range(-8, 3)] + [at, at, at - 0.13, at + 0.43]
    loop = getattr(artwork, "LOOP", None)
    if loop is not None:
        before = loop - 0.021
        yield "Loop, restart, repeated and reverse draws", [before - 1/30, before, loop,
                advance(artwork, before, 1/30), 0.0, 1/30, 0.0, 0.0, 1.8]
    if name == "UNIVERSE":
        boundaries = np.unique(np.r_[artwork.SHOT[:, 0], artwork.T_COSMOS,
                                    artwork.T_COSMOS + np.array(artwork.T_ORRERY)])
        yield "Camera shot and orrery boundaries", [
            at for t in boundaries for at in (max(0, t - 1/30), t, t + 1/30)]


def audit(name, upstream):
    a, b = (load_probed(name, root) for root in (upstream, CANDIDATE))
    counts, special, maximum, hashes = Counter(), Counter(), Counter(), {}
    values = Trace()
    match = Trace(values.samples)
    for key in IMPORT_VALUES:
        if hasattr(a, key):
            values.record(key, getattr(a, key))
            match.record(key, getattr(b, key))
    windows = []
    for label, timestamps in sequences(name, a):
        for module in (a, b):
            module._camera_record = lambda _, value: value
        ra, rb = a.Renderer(), b.Renderer()
        frames = []
        for at in timestamps:
            before = Trace()
            after = Trace(before.samples)
            try:
                for trace, module, renderer in ((before, a, ra), (after, b, rb)):
                    module._camera_record = trace.record
                    trace.record("rgb", np.frombuffer(pygame.image.tobytes(renderer.draw(at), "RGB"), np.uint8))
                if before.counts != after.counts:
                    raise RuntimeError("spatial observation counts differ")
            except RuntimeError as error:
                raise RuntimeError(f"{name}, {label} {at!r}: {error}") from error
            counts.update(after.counts)
            special.update(after.special_values)
            maximum |= after.max_points
            hashes.update({key: {"time": at, "sha256": digest.hexdigest()} for key, digest in after.digests.items()})
            frames.append({"time": at, "rgb_sha256": after.digests["rgb"].hexdigest()})
        windows.append({"phase": label, "frames": frames})
    return {"frames_exact": counts.pop("rgb"), "spatial_observations_exact": sum(counts.values()),
            "stage_counts": counts, "signed_zero_and_nan_counts": {k: v for k, v in special.items() if v},
            "max_leading_axis": maximum, "stage_hashes": hashes,
            "static_hashes": {key: digest.hexdigest() for key, digest in match.digests.items()},
            "windows": windows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--artwork", nargs="+", choices=ARTWORKS, default=list(ARTWORKS))
    parser.add_argument("--output", type=Path, default=Path("captures/v2/r2.5/spatial-traces.json"))
    args = parser.parse_args()
    verify_inputs(args.upstream)
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        reports = {}
        for name in args.artwork:
            reports[name] = audit(name, args.upstream)
            report = reports[name]
            print(f"{name}: {report['frames_exact']} exact frames, "
                  f"{report['spatial_observations_exact']} exact spatial observations", flush=True)
    finally:
        pygame.quit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
