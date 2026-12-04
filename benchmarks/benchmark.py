"""Measure the shared point scenes at fixed timestamps, without a display or FPS limiter."""

import argparse
from math import isfinite
from statistics import mean, median, quantiles
from time import perf_counter_ns
from unittest.mock import patch

from terminal_animation.animations import ANIMATIONS
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.renderer import TerminalRenderer


class ByteCounter:
    def __init__(self):
        self.total = 0

    def write(self, payload):
        # The point scenes emit ASCII glyphs and ASCII ANSI control sequences.
        self.total += len(payload)

    def flush(self):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=("torus-3d", "christmas-m4", "rose-bouquet"))
    parser.add_argument("--backend", choices=("ansi", "glyph"), default="ansi")
    parser.add_argument("--width", type=int, help="columns for ANSI or pixels for glyph output")
    parser.add_argument("--height", type=int, help="rows for ANSI or pixels for glyph output")
    parser.add_argument("--font-size", type=int, default=15)
    parser.add_argument("--quality", choices=("low", "medium", "high", "ultra"))
    parser.add_argument("--glow", type=float, default=0)
    parser.add_argument("--start", type=float, default=4.8)
    parser.add_argument("--frames", type=int, default=60)
    parser.add_argument("--warmup", type=int, default=10)
    args = parser.parse_args()
    if args.frames < 2 or args.warmup < 0 or not isfinite(args.start) or args.start < 0:
        parser.error("provide at least two frames, nonnegative warmup, and a finite nonnegative start")

    options = {"adaptive": False} if args.scene == "christmas-m4" else {}
    if args.quality:
        if args.scene == "torus-3d":
            parser.error("torus-3d uses a fixed point count")
        options["quality"] = args.quality

    defaults = (144, 44) if args.backend == "ansi" else (1280, 720)
    size = (defaults[0] if args.width is None else args.width,
            defaults[1] if args.height is None else args.height)
    if min(size) < 1:
        parser.error("width and height must be positive")
    counter = ByteCounter()
    if args.backend == "ansi":
        present = TerminalRenderer(counter, "truecolor").render
        columns, rows = size
    else:
        from terminal_animation.glyph_image import GlyphImage

        painter = GlyphImage(args.font_size, glow=args.glow)
        columns, rows = painter.grid_size(*size)

        def present(frame):
            return painter.render(frame, size).tobytes()

    if min(columns, rows) < 1:
        parser.error("the canvas must fit at least one character cell")
    frame = Framebuffer(columns, rows)
    scene = ANIMATIONS[args.scene](**options)
    render = scene._renderer.render
    renderer_ns = 0

    def measured_render(*positional, **keywords):
        nonlocal renderer_ns
        start = perf_counter_ns()
        render(*positional, **keywords)
        renderer_ns = perf_counter_ns() - start

    stages = []
    with patch.object(scene._renderer, "render", measured_render):
        for index in range(-args.warmup, args.frames):
            if index == 0:
                counter.total = 0
            seconds = args.start + max(index, 0) / 30
            started = perf_counter_ns()
            scene.render_at(frame, seconds)
            rendered = perf_counter_ns()
            present(frame)
            finished = perf_counter_ns()
            if index >= 0:
                stages.append((rendered - started - renderer_ns, renderer_ns,
                               finished - rendered, finished - started))

    print(f"{args.scene} {args.backend} {size[0]}x{size[1]} "
          f"({columns}x{rows} cells), {getattr(scene, 'quality', args.quality or 'default')}, t={args.start:g}")
    for name, samples in zip(("geometry", "point renderer", "presentation", "total"), zip(*stages)):
        print(f"{name:>15}: median {median(samples) / 1e6:6.2f} ms | "
              f"p95 {quantiles(samples, n=20, method='inclusive')[18] / 1e6:6.2f} ms")
    print(f"{1e9 / mean(stage[-1] for stage in stages):.1f} uncapped FPS", end="")
    if args.backend == "ansi":
        print(f" | {counter.total / args.frames:,.0f} ANSI bytes/frame", end="")
    print()


if __name__ == "__main__":
    main()
