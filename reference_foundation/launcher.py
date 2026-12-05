"""Play or capture an unmodified reference artwork."""

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame


ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "upstream"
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


def create_renderer(artwork):
    return artwork.Renderer()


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


def play(name, artwork, output):
    pygame.init()
    renderer = create_renderer(artwork)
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
                mode = "on" if artwork.COLOUR_CHANGE else "off"
                pygame.display.set_caption(f"{title} · colours {mode}")
            if event.key == pygame.K_s:
                pygame.image.save(frame, output / f"{name.lower()}-{time.time_ns()}.png")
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
    pygame.image.save(frame, path)


def encode(frames, size, path, ffmpeg):
    """Encode a stream of native RGB frames and check its full decode."""
    width, height = size
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{width}x{height}",
               "-framerate", str(FPS), "-i", "pipe:0", "-an",
               "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
               "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
               str(path)]
    began = time.perf_counter()
    count = 0
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        try:
            for frame in frames:
                process.stdin.write(frame)
                count += 1
        finally:
            process.stdin.close()
        if process.wait():
            raise RuntimeError(f"FFmpeg encoding failed for {path}")
    encode_seconds = time.perf_counter() - began
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-v", "error", "-xerror", "-i", str(path),
         "-an", "-progress", "pipe:1", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    decoded = [int(line.partition("=")[2]) for line in result.stdout.splitlines()
               if line.startswith("frame=")]
    if not decoded or not count or decoded[-1] != count:
        raise RuntimeError(f"Expected {count} decoded frames for {path}, got {decoded[-1:]}")
    return {"frames": count, "fps": FPS, "canvas": [width + width % 2, height + height % 2],
            "encode_pipeline_seconds": round(encode_seconds, 3)}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artwork", type=str.upper, choices=tuple(ARTWORKS))
    parser.add_argument("action", choices=("window", "screenshot", "export"), nargs="?", default="window")
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/reference-foundation/local"))
    parser.add_argument("--time", type=float, default=6.0, help="Timestamp for screenshot")
    parser.add_argument("--seconds", type=float, help="Export length from the start")
    parser.add_argument("--ffmpeg", default="ffmpeg")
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
        artwork = load_artwork(args.artwork)
        slug = args.artwork.lower()
        if args.action == "window":
            play(args.artwork, artwork, args.output_dir)
        elif args.action == "screenshot":
            screenshot(create_renderer(artwork), args.time, args.output_dir / f"{slug}-{args.time:g}s.png")
        else:
            renderer = create_renderer(artwork)
            duration = args.seconds if args.seconds is not None else getattr(
                artwork, "LOOP", REVIEW_END.get(args.artwork))
            timestamp = 0.0

            def frames():
                nonlocal timestamp
                for _ in range(round(duration * FPS)):
                    yield pygame.image.tobytes(renderer.draw(timestamp), "RGB")
                    timestamp = advance(artwork, timestamp, 1 / FPS)

            size = (artwork.COLS * artwork.CW, artwork.ROWS * artwork.CH)
            print(json.dumps(encode(frames(), size, args.output_dir / f"{slug}.mp4", args.ffmpeg), indent=2))
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
