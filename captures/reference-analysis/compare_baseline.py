"""Measure and capture the archived production baseline at the matched study dimensions."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

import numpy as np

from reproduce import MATCH, summary, working_set


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.archive_parent.resolve()))
    from _m8r_baseline.animations import ANIMATIONS
    from _m8r_baseline.framebuffer import Framebuffer
    from _m8r_baseline.glyph_image import GlyphImage

    cols, rows, cw, ch, px = MATCH
    canvas = cols*cw, rows*ch
    painter = GlyphImage(px)
    ascent, descent = painter._font.getmetrics()
    # Match reference cell pixels in this laboratory comparison.
    painter.cell_width, painter.cell_height = cw, ch
    painter._baseline = (ch - ascent - descent) // 2 + ascent
    scenes = {
        "christmas-m8": (6.27, (1., 2.90, 6.27, 14.95), {"quality": "high", "adaptive": False}),
        "rose-bouquet-m8": (7.84, (1.26, 3.78, 6.18, 7.84), {"quality": "high"}),
        "torus-3d": (1.75, (.65, 1.75, 2.65, 3.5), {}),
    }
    results = {}
    for name, (hero, phases, options) in scenes.items():
        scene = ANIMATIONS[name](**options)
        frame = Framebuffer(cols, rows)
        renderer = scene._renderer.render
        cost, samples = [0, 0], []

        def time_points(*a, **kw):
            start = perf_counter_ns()
            renderer(*a, **kw)
            cost[:] = perf_counter_ns()-start, len(a[0].positions)

        with patch.object(scene._renderer, "render", time_points):
            for repeat in range(3):
                for i in range(-3, 16):
                    t = phases[(max(i, 0)+repeat) % 4]+max(i, 0)//4/24
                    start = perf_counter_ns()
                    scene.render_at(frame, t)
                    generated = perf_counter_ns()
                    painter.render(frame, canvas)
                    stop = perf_counter_ns()
                    if i >= 0:
                        ink = sum(cell[0] != " " for row in frame.rows() for cell in row)
                        samples.append(((generated-start-cost[0])/1e6, cost[0]/1e6, (stop-generated)/1e6,
                                        (stop-start)/1e6, ink/(cols*rows), cost[1]))
        keys = ("geometry_ms", "point_renderer_ms", "presentation_ms", "draw_ms",
                "nonblank_cell_fraction", "allocated_point_samples")
        results[name] = {field: summary(series) for field, series in zip(keys, zip(*samples))}
        scene.render_at(frame, hero)
        painter.render(frame, canvas).save(args.output / f"production-{name}-matched.png")
    report = dict(revision="0cb94c5", grid=[cols, rows], cell=[cw, ch], font_px=px, canvas=canvas,
                  repeats=3, timed_frames_per_repeat=16, results=results,
                  process_working_set_mib_after_all_scenes=working_set())
    (args.output / "production-matched-measurements.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
