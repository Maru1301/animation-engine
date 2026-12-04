"""Measure flushed ANSI frame cadence during a manual Windows Terminal session."""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from terminal_animation.animations import ANIMATIONS
from terminal_animation.engine import AnimationEngine
from terminal_animation.renderer import TerminalRenderer


class MeasuredTerminal(TerminalRenderer):
    def __init__(self, scene):
        super().__init__(sys.stdout, "truecolor")
        self.scene = scene
        self.groups = []
        self.previous = None
        self.first_frame = None
        self.wrote_frame = False

    def _write(self, payload):
        super()._write(payload)
        self.wrote_frame = True

    def render(self, frame):
        size = (frame.width, frame.height)
        quality = getattr(self.scene, "_loaded_quality", self.scene.quality)
        key = (*size, quality)
        start = perf_counter_ns()
        self.wrote_frame = False
        super().render(frame)
        finished = perf_counter_ns()
        if not self.wrote_frame:
            return
        if self.first_frame is None:
            self.first_frame = finished
        if not self.groups or self.groups[-1][0] != key:
            self.groups.append((key, defaultdict(list)))
            self.previous = None
        samples = self.groups[-1][1]
        samples["present_ms"].append((finished - start) / 1e6)
        if self.previous is not None:
            samples["frame_interval_ms"].append((finished - self.previous) / 1e6)
        self.previous = finished

    def summary(self):
        return [dict(grid=(width, height), quality=quality, frames=len(samples["present_ms"]),
                     **{f"{stage}_p50_p95": np.percentile(values, (50, 95)).round(2).tolist()
                        for stage, values in samples.items() if values})
                for (width, height, quality), samples in self.groups]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=("christmas-m8", "rose-bouquet-m8"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--quality", choices=("low", "medium", "high", "ultra"), default="medium")
    parser.add_argument("--no-adaptive-quality", action="store_true")
    args = parser.parse_args()
    if not sys.stdout.isatty():
        parser.error("run this probe in Windows Terminal with an attached console")
    options = {"adaptive": not args.no_adaptive_quality} if args.scene == "christmas-m8" else {}
    scene = ANIMATIONS[args.scene](quality=args.quality, **options)
    terminal = MeasuredTerminal(scene)
    print("M8.4 live check. Resize during playback and use Ctrl+C to restore this prompt.", flush=True)
    invoked = perf_counter_ns()
    interrupted = False
    try:
        AnimationEngine(terminal, fps=30).run(scene)
    except KeyboardInterrupt:
        interrupted = True
    finally:
        report = dict(scene=args.scene, target_fps=30, requested_quality=args.quality,
                      adaptive=options.get("adaptive", False), interrupted=interrupted,
                      elapsed_seconds=round((perf_counter_ns() - invoked) / 1e9, 2), groups=terminal.summary())
        if terminal.first_frame is not None:
            report["first_frame_ms"] = round((terminal.first_frame - invoked) / 1e6, 2)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
