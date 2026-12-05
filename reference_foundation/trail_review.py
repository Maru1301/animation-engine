"""Compare authored history transitions and measure the migrated surface operations."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from .compositing_review import Pixels
from .launcher import ARTWORKS, CANDIDATE, init_headless, load_artwork, play, pygame
from .regression import PHASES, schedule


BASELINE = "842534e"
CONTROLS = ("SNOW-GLOBE", "POOLROOMS")
TRAIL_ARTWORKS = tuple(name for name in ARTWORKS if name not in CONTROLS)


class HistoryProbe(pygame.Surface):
    """Surface with the original SDL format, observing the real fills and blits."""

    def __init__(self, original):
        super().__init__(original.get_size(), 0, original)
        super().blit(original, (0, 0))
        self.stages = {}
        self.stats = None
        self.gain = None

    def fill(self, color, rect=None, special_flags=0):
        if self.stats is None and special_flags == pygame.BLEND_MULT:
            self.stages["before_attenuation"] = Pixels.read(self)
        start = perf_counter_ns()
        result = super().fill(color, rect, special_flags)
        elapsed = perf_counter_ns()-start
        label = "attenuation" if special_flags == pygame.BLEND_MULT else "clear"
        if self.stats is not None:
            self.stats[label] = elapsed
        else:
            self.stages["after_attenuation" if label == "attenuation" else "after_reset"] = Pixels.read(self)
            if label == "attenuation":
                self.gain = color[0]
        return result

    def blit(self, source, dest, area=None, special_flags=0):
        if self.stats is None:
            self.stages["moving_layer"] = Pixels.read(source)
        start = perf_counter_ns()
        result = super().blit(source, dest, area, special_flags)
        elapsed = perf_counter_ns()-start
        if self.stats is not None:
            self.stats["merge"] = elapsed
        else:
            self.stages["after_merge"] = Pixels.read(self)
        return result


class OutputProbe(pygame.Surface):
    def __init__(self, original, history):
        super().__init__(original.get_size(), 0, original)
        super().blit(original, (0, 0))
        self.history = history

    def blit(self, source, dest, area=None, special_flags=0):
        if source is self.history:
            start = perf_counter_ns()
            result = super().blit(source, dest, area, special_flags)
            self.history.stats["compose_history"] = perf_counter_ns()-start
            return result
        return super().blit(source, dest, area, special_flags)


def instrument(artwork):
    renderer = artwork.Renderer()
    original = Pixels.read(renderer.trail)
    renderer.trail = HistoryProbe(renderer.trail)
    if Pixels.read(renderer.trail) != original:
        raise RuntimeError("History probe changed the initial surface")
    return renderer


def snapshot(renderer, time):
    history = renderer.trail
    stages = {"before_reset": Pixels.read(history)}
    history.stages = stages
    before_time = renderer.last_t
    glow = renderer.glow
    tinted = getattr(renderer, "tinted", None)
    passes = []

    def capture_glow(src):
        stages["before_glow"] = Pixels.read(renderer.out)
        glow(src)
        stages["after_glow"] = Pixels.read(renderer.out)

    def capture_tint(*args):
        surface = tinted(*args)
        owner = next((name for name in ("moving", "moving_s", "still", "still_s")
                      if getattr(renderer, name, None) is surface), "new_surface")
        passes.append(owner)
        if len(passes) == 2:
            stages["static_layer"] = Pixels.read(surface)
        return surface

    with patch.object(renderer, "glow", new=capture_glow):
        if tinted is None:
            frame = renderer.draw(time)
        else:
            with patch.object(renderer, "tinted", new=capture_tint):
                frame = renderer.draw(time)
    stages["displayed_frame"] = Pixels.read(frame)
    if renderer.trail is not history or Pixels.read(history) != stages["after_merge"]:
        raise RuntimeError("History changed identity or was mutated after merge")
    return stages, {"previous_time": before_time, "time": time, "last_time": renderer.last_t,
                    "reset": "after_reset" in stages, "retention_byte": history.gain,
                    "tint_surface_owners": passes}


def sequences(name, artwork):
    t = PHASES[name][3][0]
    yield "cold_start", (0, 1/30, 2/30)
    yield "sequential_30fps", tuple(t + i/30 for i in range(-6, 7))
    yield "equal_timestamp", (t-2/30, t-1/30, t, t, t, t+1/30)
    yield "backward_jump", (t-1/30, t, t/2, t/2+1/30)
    yield "forward_jump", (t/3, t/3+1/30, t, t+1/30)
    yield "irregular_cadence", tuple(t+d for d in (-.25, -.217, -.167, -.142, -.055, 0, .067, .093))
    if hasattr(artwork, "LOOP"):
        label, times, _ = list(schedule(name, artwork))[-1]
        assert label == "Loop boundary"
        yield "loop_boundary", times[18:]
    else:
        yield "continuous_past_20_seconds", (19.9, 20, 20+1/30, 20+2/30, 20.15)
    if name == "UNIVERSE":
        cosmos = artwork.T_COSMOS
        enter, slow, depart, leave = artwork.T_ORRERY
        boundaries = (8.2, 8.8, 13.6, 14.6, cosmos, cosmos+.2, cosmos+.8,
                      cosmos+enter, cosmos+2, cosmos+slow-.6, cosmos+slow,
                      cosmos+depart, cosmos+depart+.5, cosmos+leave)
        for boundary in boundaries:
            yield f"shot_{boundary:.2f}", tuple(boundary+i/30 for i in range(-2, 3))


def window_trace(name, artwork, candidate):
    """Exercise both actual window loops with the same clock and scripted keys."""
    keys = (None, None, pygame.K_SPACE, pygame.K_r, pygame.K_SPACE, None, pygame.K_r, None)
    ticks = iter((33, 33, 2000, 500, 33, 300, 0, 33))
    displayed, draws, renderer = [], [], []
    factory = artwork.Renderer

    def create():
        created = factory()
        draw = created.draw

        def traced(time):
            frame = draw(time)
            draws.append((time, sha256(pygame.image.tobytes(created.trail, "RGBA")).hexdigest()))
            return frame

        created.draw = traced
        renderer.append(created)
        return created

    def events():
        count = len(displayed)
        if count == len(keys):
            return [pygame.event.Event(pygame.QUIT)]
        key = keys[count]
        return [pygame.event.Event(pygame.KEYDOWN, key=key)] if key else []

    def flip():
        rgb = pygame.image.tobytes(pygame.display.get_surface(), "RGB")
        displayed.append((len(draws), sha256(rgb).hexdigest()))

    # Let the original window-size logic see SDL's desktop rather than the audit surface.
    pygame.quit()
    try:
        with (patch.object(artwork, "Renderer", new=create),
              patch.object(pygame.event, "get", new=events),
              patch.object(pygame.display, "flip", new=flip),
              patch.object(pygame.time, "Clock", return_value=SimpleNamespace(tick=lambda _: next(ticks)))):
            if candidate:
                play(name, artwork, Path.cwd(), show_diagnostics=True)
            else:
                artwork.main()
        if len(renderer) != 1 or displayed[1] != displayed[2] or displayed[2] != displayed[3]:
            raise RuntimeError(f"{name}: pause mutated output or evaluated history")
    finally:
        pygame.quit()
        init_headless()
    return {"draws": draws, "displayed": displayed}


def evidence(path, before, after):
    path.mkdir(parents=True, exist_ok=True)
    labels = list(before)
    sheet = Image.new("RGB", (920, ((len(labels)+3)//4)*174), "#14171d")
    draw = ImageDraw.Draw(sheet)
    for i, label in enumerate(labels):
        x, y = (i % 4)*230, (i // 4)*174
        draw.text((x+4, y+2), label, fill="white")
        for side, (variant, stages) in enumerate((("oracle", before), ("candidate", after))):
            native = stages[label].image()
            native.save(path / f"{label}-{variant}.png")
            native.thumbnail((110, 142))
            left = x + side*115
            sheet.paste(native.convert("RGB"), (left+2, y+28))
            draw.text((left+2, y+14), variant, fill="#c0c3cc")
    sheet.save(path / "comparison.jpg", quality=94)


def check_artwork(name, output):
    original, candidate = load_artwork(name), load_artwork(name, CANDIDATE)
    initial_a, initial_b = original.Renderer(), candidate.Renderer()
    initial = Pixels.read(initial_a.trail)
    if initial != Pixels.read(initial_b.trail):
        raise RuntimeError(f"{name}: initial history differs")
    separate = candidate.Renderer()
    initial_b.draw(PHASES[name][3][0])
    if separate.trail is initial_b.trail or separate.last_t is not None or Pixels.read(separate.trail) != initial:
        raise RuntimeError(f"{name}: history leaked between instances")
    if sha256(pygame.image.tobytes(separate.draw(0), "RGBA")).digest() != sha256(
            pygame.image.tobytes(initial_a.draw(0), "RGBA")).digest():
        raise RuntimeError(f"{name}: separate instance first draw changed")
    records, count, surfaces = {}, 0, 0
    for sequence, times in sequences(name, original):
        first, second = instrument(original), instrument(candidate)
        plain = candidate.Renderer() if sequence == "sequential_30fps" else None
        steps = []
        for i, timestamp in enumerate(times):
            before, meta_a = snapshot(first, timestamp)
            after, meta_b = snapshot(second, timestamp)
            if before != after or meta_a != meta_b:
                different = [key for key in before if before[key] != after.get(key)]
                raise RuntimeError(f"{name} {sequence} {timestamp}: {different or 'history policy differs'}")
            if plain is not None and (Pixels.read(plain.draw(timestamp)) != after["displayed_frame"]
                                      or Pixels.read(plain.trail) != after["after_merge"]):
                raise RuntimeError(f"{name}: the probe differs from the normal rendering path")
            if sequence == "sequential_30fps" and i == 6:
                evidence(output / "history" / name.lower(), before, after)
            if sequence == "backward_jump" and i == 2:
                checkpoints = ("before_reset", "after_reset", "after_merge", "displayed_frame")
                evidence(output / "history" / name.lower() / "backward-reset",
                         {key: before[key] for key in checkpoints}, {key: after[key] for key in checkpoints})
            count += 1
            surfaces += len(before)
            steps.append({**meta_b, "stages_exact": {key: surface.report() for key, surface in before.items()}})
        records[sequence] = steps
    before_window = window_trace(name, original, candidate=False)
    after_window = window_trace(name, candidate, candidate=True)
    if before_window != after_window:
        raise RuntimeError(f"{name}: pause/resume or restart differs")
    return {"frames_exact": count, "surface_pairs_exact": surfaces, "window": before_window,
            "instance_isolation": True, "initial_history": initial.report(),
            "history_buffers_per_renderer": 1, "history_bytes": initial.pitch*initial.size[1],
            "sequences": records}


def load_timing_baseline(name):
    source = CANDIDATE / ARTWORKS[name]
    path = source.relative_to(CANDIDATE.parent.parent).as_posix()
    code = subprocess.check_output(["git", "show", f"{BASELINE}:{path}"], cwd=CANDIDATE.parent.parent)
    module = ModuleType(f"pretrail_{name}")
    module.__file__ = str(source)
    exec(compile(code, str(source), "exec"), vars(module))
    return module


def percentiles(samples):
    return np.percentile(samples, (50, 95)).round(4).tolist()


def benchmark(name):
    versions = (load_timing_baseline(name), load_artwork(name, CANDIDATE))
    renderers = [instrument(version) for version in versions]
    for renderer in renderers:
        renderer.out = OutputProbe(renderer.out, renderer.trail)
    results = [{}, {}]
    phase = PHASES[name][2][0]
    for trial in range(50):
        # Interleave two identical advance schedules and occasional backward frames.
        t = phase - 0.5 if trial % 8 == 7 else phase + trial/30
        for index in (trial % 2, 1-trial % 2):
            renderer = renderers[index]
            trail = renderer.trail
            trail.stats = {}
            renderer.draw(t)
            if trial >= 8:
                trail.stats["total_trail_ops"] = sum(trail.stats.values())
                for key, elapsed in trail.stats.items():
                    results[index].setdefault(key, []).append(elapsed/1e6)
    renderers = [version.Renderer() for version in versions]
    for trial in range(50):
        for index in (trial % 2, 1-trial % 2):
            start = perf_counter_ns()
            renderers[index].draw(phase + trial/30)
            if trial >= 8:
                results[index].setdefault("artwork_draw", []).append((perf_counter_ns()-start)/1e6)
    return {"baseline": BASELINE, "ms_p50_p95": {
        label: {key: {"samples": len(values), "times": percentiles(values)} for key, values in path.items()}
        for label, path in zip(("original", "candidate"), results)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.3b"))
    parser.add_argument("--artwork", action="append", choices=TRAIL_ARTWORKS)
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    init_headless()
    try:
        reports = {}
        for name in args.artwork or TRAIL_ARTWORKS:
            reports[name] = benchmark(name) if args.performance else check_artwork(name, args.output_dir)
            print(f"{name}: {'measured' if args.performance else 'exact'}", flush=True)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        filename = "trail-performance.json" if args.performance else "history-sequences.json"
        (args.output_dir / filename).write_text(json.dumps(reports, indent=2)+"\n", encoding="utf8")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
