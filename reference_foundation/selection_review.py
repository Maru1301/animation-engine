"""Compare the authored glyph-selection expressions in running renderers."""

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
from PIL import Image, ImageDraw

from ascii_engine.glyphs.selection import phased_variants
from .launcher import ARTWORKS, CANDIDATE, UPSTREAM, init_headless, pygame
from .regression import PHASES


TABLES = {"FILL", "WATER_FILL", "GROUND_GLYPH"}
INPUTS = ("L", "lum", "heat", "glow", "light", "h", "h2", "hsh", "prt", "own",
          "body", "occupied", "solid", "edge", "water", "sparse", "steady", "w",
          "lit", "shop", "ok", "hot", "halo", "air", "hit", "sel", "m", "dst", "k")
RATES = {
    "BETTA-FISH": (4,), "CAPYBARA": (4,), "DUO-OWL": (3, 4, 9), "EIFFEL-TOWER": (4, 6, 9),
    "HEART": (4,), "POOLROOMS": (4.2,), "ROSE-BOUQUET": (4,), "SNOW-GLOBE": (1.5,),
    "UNIVERSE": (3, 4, 9, 12, 20),
}


def record_call(stage, value):
    return ast.Call(ast.Name("_audit_record", ast.Load()), [ast.Constant(stage), value], [])


class SelectionProbe(ast.NodeTransformer):
    """Wrap the original lookup and its actual phase value without duplicating either."""

    def __init__(self):
        self.site = ""
        self.sites = Counter()

    def visit_FunctionDef(self, node):
        previous = self.site
        self.site = node.name
        self.generic_visit(node)
        self.site = previous
        if node.name == "draw":
            for index, statement in enumerate(node.body):
                source = ast.unparse(statement)
                if ("self.atlas[" in source or "blit_rgb_glyphs(" in source
                        or "blit_palettized_glyphs(" in source):
                    value = ast.parse("g.char" if "g.char" in source else "char", mode="eval").body
                    node.body.insert(index, ast.Expr(record_call("final_glyphs", value)))
                    break
        return node

    def visit_Subscript(self, node):
        self.generic_visit(node)
        if not (self.site and isinstance(node.value, ast.Name) and node.value.id in TABLES
                and isinstance(node.slice, ast.Tuple) and isinstance(node.ctx, ast.Load)):
            return node
        label = f"{self.site}.{node.value.id}"
        self.sites[label] += 1
        site = f"{label}.{self.sites[label]}"
        return ast.copy_location(ast.Call(ast.Name("_audit_lookup", ast.Load()), [
            ast.Constant(site), node.value, node.slice, ast.Call(ast.Name("locals", ast.Load()), [], [])
        ], []), node)

    def visit_Call(self, node):
        self.generic_visit(node)
        if not self.site or self.site == "draw" or not node.args:
            return node
        if (isinstance(node.func, ast.Name) and node.func.id == "int"
                and ast.unparse(node.args[0]).startswith("t * ")):
            return ast.copy_location(record_call("scalar_time_offset", node), node)
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "astype"
                and isinstance(node.args[0], ast.Name) and node.args[0].id == "int"
                and (source := ast.unparse(node.func.value)).startswith(("t * ", "time * "))
                and "% 11" in source):
            return ast.copy_location(record_call("cell_time_offset", node), node)
        return node

    def visit_Assign(self, node):
        self.generic_visit(node)
        if (self.site in {"bodies", "frame"} and len(node.targets) == 1
                and isinstance(target := node.targets[0], ast.Name) and target.id in {"sparkle", "own"}):
            node.value = record_call(f"{self.site}.override.{target.id}", node.value)
        return node


class Recorder:
    def __init__(self, oracle=None):
        self.oracle = oracle
        self.entries = {}
        self.samples = {}
        self.calls = Counter()
        self.final = None

    def record(self, key, value):
        array = np.asarray(value)
        digest, count = self.entries.get(key, (hashlib.sha256(), 0))
        signature = (array.dtype.str, array.shape, array.tobytes())
        if self.oracle is None:
            self.samples.setdefault(key, []).append(signature)
        elif key not in self.oracle or count >= len(self.oracle[key]) or signature != self.oracle[key][count]:
            raise RuntimeError(f"{key} observation {count}: array shape, dtype or bytes differ")
        digest.update(repr(signature[:2]).encode("ascii"))
        digest.update(signature[2])
        self.entries[key] = digest, count + 1
        if key == "final_glyphs":
            self.final = array.copy()
        return value

    def lookup(self, site, table, key, context):
        selected = table[key]
        self.calls[site] += 1
        if self.calls[site] == 1:
            for name in INPUTS:
                if name in context and isinstance(context[name], (np.ndarray, np.generic, int, float)):
                    self.record(f"{site}.input.{name}", context[name])
            if hasattr(context.get("self"), "hash"):
                self.record(f"{site}.input.self.hash", context["self"].hash)
        for label, value in zip(("material", "pool", "variant")[-len(key):], key, strict=True):
            self.record(f"{site}.{label}", value)
        return self.record(f"{site}.selected", selected)

    def results(self):
        return {key: {"sha256": digest.hexdigest(), "arrays": count}
                for key, (digest, count) in self.entries.items()}


def load_probed(name, root):
    path = root / ARTWORKS[name]
    spec = importlib.util.spec_from_file_location("reference_" + name, path)
    module = importlib.util.module_from_spec(spec)
    tree = SelectionProbe().visit(ast.parse(path.read_bytes()))
    exec(compile(ast.fix_missing_locations(tree), str(path), "exec"), module.__dict__)
    if hasattr(module, "phased_variants"):
        phase_tree = SelectionProbe().visit(ast.parse(inspect.getsource(phased_variants)))
        exec(compile(ast.fix_missing_locations(phase_tree), inspect.getfile(phased_variants), "exec"),
             module.__dict__)
    return module


def draw(module, renderer, timestamp, oracle=None):
    recorder = Recorder(oracle)
    module._audit_record = recorder.record
    module._audit_lookup = recorder.lookup
    recorder.record("rgb", np.frombuffer(pygame.image.tobytes(renderer.draw(timestamp), "RGB"), dtype=np.uint8))
    if recorder.final is None:
        raise RuntimeError(f"{module.__name__}: glyph rasterization was not observed")
    return recorder


def review_times(name, artwork):
    for center, label in PHASES[name]:
        yield center - 1 / 30, label
        yield center, label
        yield center + 1 / 30, label
        for rate in RATES[name]:
            boundary = round(center * rate) / rate
            for timestamp in (np.nextafter(boundary, -np.inf), boundary, np.nextafter(boundary, np.inf)):
                yield timestamp, f"{label}: {rate:g} Hz"
    if hasattr(artwork, "LOOP"):
        yield artwork.LOOP - 1 / 30, "Before loop"
        yield artwork.LOOP, "Loop endpoint"
        yield 0.0, "Restart"
        if name == "POOLROOMS":
            yield 0.0125, "Window loop keeps overflow"
        yield 1 / 30, "After restart"
    if name == "UNIVERSE":
        for boundary in (artwork.T_COSMOS, *(artwork.T_COSMOS + time for time in artwork.T_ORRERY)):
            for timestamp in (np.nextafter(boundary, -np.inf), boundary, np.nextafter(boundary, np.inf)):
                yield timestamp, "Shot transition"


def glyph_sheet(path, before, after, time):
    rows, cols = before.shape
    height, width = min(22, rows), min(31, cols)
    row, col = np.unravel_index(np.argmax(np.count_nonzero(before, axis=1)[:, None]
                                          * np.count_nonzero(before, axis=0)), before.shape)
    row = min(max(0, row - height // 2), rows - height)
    col = min(max(0, col - width // 2), cols - width)
    tile = width * 9 + 14
    image = Image.new("RGB", (2 * tile, 24 + height * 14), "#0b101c")
    pen = ImageDraw.Draw(image)
    for index, (label, grid) in enumerate((("Pinned upstream", before), ("Extracted candidate", after))):
        left = index * tile + 7
        pen.text((left, 4), f"{label} at {time:.2f}s", fill="white")
        for dy, line in enumerate(grid[row:row + height, col:col + width]):
            for dx, glyph in enumerate(line):
                if glyph:
                    pen.text((left + dx * 9, 20 + dy * 14), chr(int(glyph) + 32), fill="#bde5fc")
    image.resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST).save(path)


def audit(name, upstream, output):
    original = load_probed(name, upstream)
    candidate = load_probed(name, CANDIDATE)
    if original.POOLS != candidate.POOLS or any(
            original.C(chr(code)) != candidate.C(chr(code)) for code in range(32, 127)):
        raise RuntimeError(f"{name}: pool contents or character indices changed")
    tables = {}
    for key in sorted(TABLES):
        if hasattr(original, key):
            # T_FILL is a different symbol and never included in this set.
            a, b = getattr(original, key), getattr(candidate, key)
            if a.shape != b.shape or a.dtype != b.dtype or not np.array_equal(a, b):
                raise RuntimeError(f"{name}: {key} changed")
            tables[key] = {"shape": a.shape, "dtype": a.dtype.str, "bytes": a.nbytes,
                           "sha256": hashlib.sha256(a.tobytes()).hexdigest()}
    a, b = original.Renderer(), candidate.Renderer()
    frames, counts, representative, best = [], Counter(), {}, None
    for timestamp, label in review_times(name, original):
        first = draw(original, a, timestamp)
        try:
            second = draw(candidate, b, timestamp, first.samples)
        except RuntimeError as error:
            raise RuntimeError(f"{name} {timestamp!r}: {error}") from error
        expected, actual = first.results(), second.results()
        if expected != actual:
            different = [key for key in expected.keys() | actual.keys() if expected.get(key) != actual.get(key)]
            raise RuntimeError(f"{name} {timestamp!r}: selection evidence differs at {sorted(different)}")
        for key, record in expected.items():
            counts[key] += record["arrays"]
            representative[key] = {"time": timestamp, **record}
        ink = np.count_nonzero(first.final)
        if best is None or ink > best[0]:
            best = ink, timestamp, first.final, second.final
        frames.append({"time": timestamp, "label": label,
                       "glyph_sha256": actual["final_glyphs"]["sha256"], "rgb_sha256": actual["rgb"]["sha256"]})
    _, timestamp, first_grid, second_grid = best
    output.mkdir(parents=True, exist_ok=True)
    glyph_sheet(output / "selection-glyph-map.png", first_grid, second_grid, timestamp)
    distribution = {chr(index + 32): int(count) for index, count in
                    enumerate(np.bincount(second_grid.ravel(), minlength=95)) if count}
    report = {"tables": tables, "character_mappings": 95, "frames": frames, "stage_counts": counts,
              "mismatches": 0, "representative_stage_hashes": representative, "sheet_time": timestamp,
              "sheet_glyph_distribution_including_space": distribution}
    (output / "selection-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"{name}: {len(frames)} glyph/RGB frames, {sum(counts.values())} exact stage observations", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, default=UPSTREAM)
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.4"))
    parser.add_argument("--artwork", choices=ARTWORKS)
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        for name in (args.artwork,) if args.artwork else ARTWORKS:
            audit(name, args.upstream, args.output_dir / name.lower())
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
