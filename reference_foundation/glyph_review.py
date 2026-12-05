"""Record exact glyph atlas comparisons and measure the extracted glyph stages."""

import argparse
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from ascii_engine.glyphs import PRINTABLE_ASCII, blit_palettized_glyphs, blit_rgb_glyphs, multiply_rgb_tint
from .launcher import ARTWORKS, CANDIDATE, UPSTREAM, init_headless, load_artwork, pygame
from .regression import PHASES


def inspect_fonts(artwork):
    requests = []
    sysfont = pygame.font.SysFont

    def resolve(family, size, bold=False, italic=False):
        def record(file, pixels, synthetic_bold, synthetic_italic):
            resolved = Path(file) if file else None
            font = pygame.sysfont.font_constructor(file, pixels, synthetic_bold, synthetic_italic)
            requests.append({
                "family_search": family, "size": size, "bold": bold, "italic": italic,
                "resolved_file": resolved.name if resolved else None,
                "sha256": sha256(resolved.read_bytes()).hexdigest() if resolved else None,
                "synthetic_bold": synthetic_bold, "synthetic_italic": synthetic_italic,
                "height": font.get_height(), "ascent": font.get_ascent(),
                "descent": font.get_descent(), "line_size": font.get_linesize(),
                "glyph_metrics": font.metrics(PRINTABLE_ASCII),
            })
            return font
        return sysfont(family, size, bold, italic, constructor=record)

    with patch.object(pygame.font, "SysFont", side_effect=resolve):
        renderer = artwork.Renderer()
    return renderer, requests


def atlas_sheet(original, candidate, output):
    _, height, width = original.shape[:3]
    cell_w, cell_h = width * 3 + 4, height * 3 + 15
    panel_height = 5 * cell_h + 22
    sheet = Image.new("RGB", (19 * cell_w, panel_height * 2), "#181a20")
    draw = ImageDraw.Draw(sheet)
    for side, (label, atlas) in enumerate((("Preserved oracle", original), ("Extracted candidate", candidate))):
        y = panel_height * side
        draw.text((4, y + 3), label, fill="white")
        for i, tile in enumerate(atlas):
            x = (i % 19) * cell_w
            row = y + 22 + (i // 19) * cell_h
            image = Image.fromarray(tile).convert("RGB").resize((width * 3, height * 3), Image.Resampling.NEAREST)
            sheet.paste(image, (x + 2, row))
            draw.text((x + 2, row + height * 3), f"{i+32}" if i == 0 else PRINTABLE_ASCII[i], fill="white")
    sheet.save(output)


def audit(name, output):
    original, original_fonts = inspect_fonts(load_artwork(name))
    candidate, candidate_fonts = inspect_fonts(load_artwork(name, CANDIDATE))
    first, second = original.atlas, candidate.atlas
    if first.shape != second.shape or first.dtype != second.dtype or not np.array_equal(first, second):
        raise RuntimeError(f"{name}: glyph tiles differ")
    if original_fonts != candidate_fonts or (original.w, original.h) != (candidate.w, candidate.h):
        raise RuntimeError(f"{name}: font resolution or canvas differs")
    if len(first) != len(PRINTABLE_ASCII) or first.dtype != np.uint8 or first[0].any():
        raise RuntimeError(f"{name}: unexpected printable ASCII, dtype or space coverage")
    atlas_sheet(first, second, output / f"{name.lower()}-atlas.png")
    return {"source": ARTWORKS[name], "cell": [candidate.cw, candidate.ch],
            "grid": [candidate.cols, candidate.rows], "canvas": [candidate.w, candidate.h],
            "tiles_exact": len(first), "shape": first.shape, "dtype": first.dtype.name,
            "bytes_per_atlas": first.nbytes, "space_rgb_sum": int(first[0].sum()),
            "sha256": sha256(first.tobytes()).hexdigest(),
            "candidate_sha256": sha256(second.tobytes()).hexdigest(),
            "font_requests_equal": True, "font_requests": candidate_fonts,
            "surface": {"bits": candidate.art.get_bitsize(), "masks": candidate.art.get_masks()}}


def atlas_builder(artwork, name, root):
    """Use the actual builder statements, apart from font initialization and Rose's cache."""
    tree = ast.parse((root / ARTWORKS[name]).read_bytes())
    if name == "ROSE-BOUQUET":
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "glyph_atlas")
        nodes = function.body[0].body[2:]
    else:
        renderer = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Renderer")
        constructor = next(node for node in renderer.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
        begin = next(i for i, node in enumerate(constructor.body) if "font = pygame.font.SysFont" in ast.unparse(node)) + 1
        end = next(i for i, node in enumerate(constructor.body) if ast.unparse(node).startswith("self.atlas ="))
        nodes = constructor.body[begin:end+1]
    code = compile(ast.Module(body=nodes, type_ignores=[]), str(root / ARTWORKS[name]), "exec")

    def build_with(font):
        renderer = SimpleNamespace()
        local = {"font": font, "cw": artwork.CW, "ch": artwork.CH, "font_px": artwork.FONT_PX, "self": renderer,
                 "grid": SimpleNamespace(cell_size=(artwork.CW, artwork.CH)), "_ATLAS": {}}
        exec(code, vars(artwork), local)
        return local["_ATLAS"][artwork.CW, artwork.CH, artwork.FONT_PX] if name == "ROSE-BOUQUET" else renderer.atlas

    return build_with


def microbenchmark(name):
    original = load_artwork(name)
    candidate = load_artwork(name, CANDIDATE)
    first, second = original.Renderer(), candidate.Renderer()
    size = first.w, first.h
    rng = np.random.default_rng(222)
    indices = rng.integers(0, 95, (first.rows, first.cols), dtype=np.uint8)
    rgb = rng.random((*indices.shape, 3))
    palette = [(i, i, i) for i in range(256)]
    gray = first.atlas.ndim == 3
    dest_before, dest_after = pygame.Surface(size), pygame.Surface(size)
    selected_before, selected_after = first.atlas[indices], second.atlas[indices]
    font = pygame.font.SysFont(original.MONO, original.FONT_PX, bold=name == "HEART")

    def assemble(selected):
        return (selected.transpose(0, 2, 1, 3).tobytes() if gray
                else selected.transpose(1, 3, 0, 2, 4).reshape(*size, 3))

    def original_write():
        if gray:
            glyphs = pygame.image.frombuffer(first.atlas[indices].transpose(0, 2, 1, 3).tobytes(), size, "P")
            glyphs.set_palette(palette)
            dest_before.blit(glyphs, (0, 0))
        else:
            pygame.surfarray.blit_array(dest_before, first.atlas[indices].transpose(1, 3, 0, 2, 4).reshape(*size, 3))

    def candidate_write():
        if gray:
            blit_palettized_glyphs(dest_after, second.atlas, indices, palette)
        else:
            blit_rgb_glyphs(dest_after, second.atlas, indices)

    def original_tint():
        colors = pygame.surfarray.make_surface((rgb * 255).astype(np.uint8).transpose(1, 0, 2))
        dest_before.blit(pygame.transform.scale(colors, size), (0, 0), special_flags=pygame.BLEND_MULT)

    def candidate_tint():
        multiply_rgb_tint(dest_after, (rgb * 255).astype(np.uint8))

    build_before = atlas_builder(original, name, UPSTREAM)
    build_after = atlas_builder(candidate, name, CANDIDATE)
    operations = {
        "font_initialization": (
            lambda: pygame.font.SysFont(original.MONO, original.FONT_PX, bold=name == "HEART"),
            lambda: pygame.font.SysFont(candidate.MONO, candidate.FONT_PX, bold=name == "HEART")),
        "atlas_construction_excluding_font": (lambda: build_before(font), lambda: build_after(font)),
        "glyph_lookup": (lambda: first.atlas[indices], lambda: second.atlas[indices]),
        "tile_assembly_after_lookup": (lambda: assemble(selected_before), lambda: assemble(selected_after)),
        "glyph_lookup_assembly_and_blit": (original_write, candidate_write),
    }
    if not gray and name != "EIFFEL-TOWER":
        operations["tint_application"] = (original_tint, candidate_tint)
    elif gray:
        operations["tint_application_unchanged"] = (
            lambda: first.tinted(rgb, dest_before), lambda: second.tinted(rgb, dest_after))
    else:
        operations["tint_application_unchanged"] = (
            lambda: first.tinted(dest_before, rgb), lambda: second.tinted(dest_after, rgb))

    results = {}
    for stage, calls in operations.items():
        values = [[], []]
        for trial in range(66):
            for side in (trial % 2, 1 - trial % 2):
                start = perf_counter_ns()
                calls[side]()
                if trial >= 6:
                    values[side].append((perf_counter_ns() - start) / 1e6)
        results[stage] = dict(zip(("original", "candidate"),
                                 [np.percentile(samples, (50, 95)).round(4).tolist() for samples in values]))
    if not np.array_equal(build_before(font), build_after(font)):
        raise RuntimeError(f"{name}: timed atlas builders disagree")
    draws = [[], []]
    phase = PHASES[name][2][0]
    for trial in range(36):
        for side in (trial % 2, 1 - trial % 2):
            renderer = (first, second)[side]
            start = perf_counter_ns()
            renderer.draw(phase + trial / 30)
            if trial >= 6:
                draws[side].append((perf_counter_ns() - start) / 1e6)
    results["total_artwork_draw"] = dict(zip(("original", "candidate"),
        [np.percentile(samples, (50, 95)).round(4).tolist() for samples in draws]))
    return {"atlas_bytes_original_candidate": [first.atlas.nbytes, second.atlas.nbytes],
            "micro_samples_per_path": 60, "draw_samples_per_path": 30, "stage_ms_p50_p95": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.2"))
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    init_headless()
    try:
        if args.performance:
            results = {name: microbenchmark(name) for name in ARTWORKS}
            target = args.output_dir / "glyph-performance.json"
        else:
            output = args.output_dir / "glyphs"
            output.mkdir(exist_ok=True)
            results = {"characters": PRINTABLE_ASCII, "artworks": {name: audit(name, output) for name in ARTWORKS}}
            target = args.output_dir / "glyph-atlases.json"
        target.write_text(json.dumps(results, indent=2)+"\n", encoding="utf-8")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
