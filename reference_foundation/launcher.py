"""Play or capture a preserved reference artwork or its extracted candidate."""

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import time

from ascii_engine.output import encode_video, write_png

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame


ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "upstream"
CANDIDATE = ROOT / "candidate"
MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf8"))
ARTWORKS = {
    Path(path).parent.name: path
    for path in MANIFEST["files"]
    if path.endswith(".py")
}
FPS = 30
REVIEW_END = {"EIFFEL-TOWER": 20, "SNOW-GLOBE": 24}


def load_artwork(name, root=UPSTREAM):
    spec = importlib.util.spec_from_file_location("reference_" + name, root / ARTWORKS[name])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def create_renderer(artwork, *, show_diagnostics=True):
    if show_diagnostics:
        return artwork.Renderer()
    return artwork.Renderer(show_diagnostics=False)


def advance(artwork, timestamp, delta):
    timestamp += delta
    loop = getattr(artwork, "LOOP", None)
    if loop is None:
        return timestamp
    if artwork.__name__ == "reference_POOLROOMS":
        return timestamp - loop if timestamp >= loop else timestamp
    return 0.0 if timestamp > loop else timestamp


def init_headless():
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))


def play(name, artwork, output, *, show_diagnostics=True):
    pygame.init()
    renderer = create_renderer(artwork, show_diagnostics=show_diagnostics)
    native = (artwork.COLS * artwork.CW, artwork.ROWS * artwork.CH)
    size = artwork.window_size(*native) if name == "HEART" else artwork.window_size()
    window = pygame.display.set_mode(size)
    title = "The Heart in ASCII" if name == "HEART" else artwork.TITLE
    pygame.display.set_caption(title)
    clock = pygame.time.Clock()
    timestamp = 0.0
    paused = False
    frame = renderer.draw(timestamp)
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_ESCAPE:
                return
            if event.key == pygame.K_SPACE:
                paused = not paused
            if event.key == pygame.K_r:
                timestamp = 0.0
            if event.key == pygame.K_c and name == "BETTA-FISH":
                artwork.COLOUR_CHANGE = not artwork.COLOUR_CHANGE
                if show_diagnostics:
                    mode = "on" if artwork.COLOUR_CHANGE else "off"
                    pygame.display.set_caption(f"{title} · colours {mode}")
            if event.key == pygame.K_s:
                save_surface(frame, output / f"{name.lower()}-{time.time_ns()}.png")
        delta = clock.tick(FPS) / 1000
        if not paused:
            timestamp = advance(artwork, timestamp, min(delta, 1 / 15))
            frame = renderer.draw(timestamp)
        window.blit(frame if size == native else pygame.transform.smoothscale(frame, size), (0, 0))
        pygame.display.flip()


def screenshot(renderer, timestamp, path):
    # Replay from zero at native cadence so frame-history effects are retained.
    last_tick = math.floor(FPS * timestamp)
    for tick in range(last_tick + 1):
        frame = renderer.draw(tick / FPS)
    if last_tick / FPS < timestamp:
        frame = renderer.draw(timestamp)
    save_surface(frame, path, overwrite=True)


def save_surface(frame, path, *, overwrite=False):
    width, height = frame.get_size()
    return write_png(pygame.image.tobytes(frame, "RGB"), path, width=width, height=height,
                     overwrite=overwrite)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artwork", type=str.upper, choices=tuple(ARTWORKS))
    parser.add_argument("action", choices=("window", "screenshot", "export"), nargs="?", default="window")
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/reference-foundation/local"))
    parser.add_argument("--time", type=float, default=6.0, help="Timestamp for screenshot")
    parser.add_argument("--seconds", type=float, help="Export length from the start")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--candidate", action="store_true", help="Use the extracted implementation (default)")
    sources.add_argument("--oracle", action="store_true", help="Use the untouched reference with its original HUD")
    parser.add_argument("--dev", action="store_true", help="Show the author credit, clock, and status overlays")
    args = parser.parse_args(argv)
    if not math.isfinite(args.time) or args.time < 0:
        parser.error("--time must be finite and nonnegative")
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds < 1 / FPS):
        parser.error(f"--seconds must be finite and at least 1/{FPS}")
    return args


def main():
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.action != "window":
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        init_headless()
    try:
        artwork = load_artwork(args.artwork, UPSTREAM if args.oracle else CANDIDATE)
        show_diagnostics = args.dev or args.oracle
        slug = args.artwork.lower()
        if args.action == "window":
            play(args.artwork, artwork, args.output_dir, show_diagnostics=show_diagnostics)
        elif args.action == "screenshot":
            renderer = create_renderer(artwork, show_diagnostics=show_diagnostics)
            screenshot(renderer, args.time, args.output_dir / f"{slug}-{args.time:g}s.png")
        else:
            renderer = create_renderer(artwork, show_diagnostics=show_diagnostics)
            duration = args.seconds if args.seconds is not None else getattr(
                artwork, "LOOP", REVIEW_END.get(args.artwork))
            timestamp = 0.0

            def frames():
                nonlocal timestamp
                for _ in range(round(duration * FPS)):
                    yield pygame.image.tobytes(renderer.draw(timestamp), "RGB")
                    timestamp = advance(artwork, timestamp, 1 / FPS)

            width, height = artwork.COLS * artwork.CW, artwork.ROWS * artwork.CH
            report = encode_video(frames(), args.output_dir / f"{slug}.mp4",
                                  width=width, height=height, fps=FPS, ffmpeg=args.ffmpeg)
            print(json.dumps(report, indent=2))
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
