"""Command-line entry point."""

import argparse
import math
import sys
from pathlib import Path

from .animations import ANIMATIONS, NUMPY_ANIMATIONS, ChristmasSceneV2
from .colors import detect_color_mode
from .engine import AnimationEngine
from .framebuffer import Framebuffer
from .graphics3d.ascii import QUALITY, np, validate_ramp, write_ascii_capture
from .graphics3d.frame import write_png
from .renderer import TerminalRenderer


_ASCII_CHRISTMAS = {"christmas-v3", "christmas-v4", "christmas-m4", "christmas-m8"}
_ASCII_CAPTURES = _ASCII_CHRISTMAS | NUMPY_ANIMATIONS
_ROSE_BOUQUETS = {"rose-bouquet", "rose-bouquet-m8"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Play or export a procedural ASCII animation.")
    parser.add_argument("animation", nargs="?", choices=ANIMATIONS)
    parser.add_argument("--animation", dest="selected_animation", choices=ANIMATIONS)
    parser.add_argument("--fps", type=int, metavar="FPS", help="target FPS (Christmas and NumPy demos: 30, others: 45)")
    parser.add_argument(
        "--color", choices=("auto", "256", "truecolor"), default="auto",
        help="ANSI foreground color mode (default: auto)",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--capture", type=Path, metavar="FILE", help="export a legacy ANSI, text, or V2 PNG frame")
    output.add_argument("--window", action="store_true", help="play in a resizable graphical ASCII window")
    output.add_argument("--export", type=Path, metavar="PATH", help="render a PNG, PNG frame directory, or MP4")
    parser.add_argument("--width", type=int, default=1280, help="window or export width in pixels")
    parser.add_argument("--height", type=int, default=720, help="window or export height in pixels")
    parser.add_argument("--font-size", type=int, default=16, help="graphical monospace font size in pixels")
    parser.add_argument("--font", type=Path, help="path to a monospace TrueType font")
    parser.add_argument("--glow", type=float, default=0, help="graphical glow strength between 0 and 1")
    parser.add_argument("--overlay", action="append", default=[], help="independent text overlay, repeatable")
    parser.add_argument("--frames", type=int, default=1, help="number of frames to export")
    parser.add_argument("--ffmpeg", help="path to FFmpeg for MP4 export")
    parser.add_argument("--time", type=float, default=0.0, help="capture timestamp or export start time in seconds")
    parser.add_argument("--columns", type=int, default=144, help="capture width in terminal cells")
    parser.add_argument("--rows", type=int, default=44, help="capture height in terminal cells")
    parser.add_argument("--quality", choices=QUALITY, help="geometry sampling quality (Christmas: high, rose-bouquet: medium)")
    parser.add_argument("--ramp", help="override the scene's ASCII density ramp, ordered from light to heavy")
    parser.add_argument("--tree-speed", type=float, default=6.4, metavar="DEG_PER_SEC")
    parser.add_argument("--greeting-speed", type=float, default=20.0, metavar="DEG_PER_SEC")
    parser.add_argument("--tree-direction", choices=("left", "right"), default="left")
    parser.add_argument("--greeting-direction", choices=("left", "right"), default="left")
    parser.add_argument("--no-adaptive-quality", action="store_true", help="keep the requested ASCII quality preset")
    args = parser.parse_args(argv)
    if args.animation and args.selected_animation:
        parser.error("choose an animation either positionally or with --animation")
    name = args.selected_animation or args.animation or "matrix"
    fps = args.fps if args.fps is not None else (30 if name in ({"christmas", "christmas-v2"} | _ASCII_CAPTURES) else 45)
    if args.export is not None and not 1 <= fps <= 120:
        parser.error("export --fps must be between 1 and 120")
    if args.export is None and not 30 <= fps <= 60:
        parser.error("--fps must be between 30 and 60")

    if name in NUMPY_ANIMATIONS and np is None:
        print(f"{parser.prog}: {name} requires NumPy. Install it with python -m pip install numpy.",
              file=sys.stderr)
        return 1

    ascii_options = {}
    if name in _ASCII_CHRISTMAS or name in _ROSE_BOUQUETS:
        quality = args.quality or ("medium" if name in _ROSE_BOUQUETS else "high")
        ascii_options = dict(quality=quality)
        if args.ramp is not None:
            try:
                validate_ramp(args.ramp)
            except ValueError as error:
                parser.error(str(error))
            ascii_options["ramp"] = args.ramp
    if name in _ASCII_CHRISTMAS:
        for flag, speed in (("--tree-speed", args.tree_speed), ("--greeting-speed", args.greeting_speed)):
            if not math.isfinite(speed) or not 0 <= speed <= 120:
                parser.error(f"{flag} must be between 0 and 120 degrees per second")
        ascii_options.update(
            tree_speed=args.tree_speed, greeting_speed=args.greeting_speed,
            tree_direction=args.tree_direction, greeting_direction=args.greeting_direction, fps=fps,
            adaptive=not args.no_adaptive_quality,
        )

    if args.capture is not None:
        if name not in _ASCII_CAPTURES and name != "christmas-v2":
            choices = ", ".join(sorted(_ASCII_CAPTURES | {"christmas-v2"}))
            parser.error(f"--capture requires one of {choices}")
        if not math.isfinite(args.time) or args.time < 0:
            parser.error("--time must be finite and nonnegative")
        if args.columns < 1 or args.rows < 1:
            parser.error("capture dimensions must be positive")
        if name == "christmas-v2" and (args.columns > 400 or args.rows > 150):
            parser.error("V2 capture dimensions must be within 400 columns and 150 rows")
        try:
            if name != "christmas-v2":
                if args.capture.suffix.lower() not in {".ans", ".txt"}:
                    parser.error("ASCII capture paths must end in .ans or .txt")
                frame = Framebuffer(args.columns, args.rows)
                if name in _ASCII_CHRISTMAS:
                    ascii_options["adaptive"] = False
                ANIMATIONS[name](**ascii_options).render_at(frame, args.time)
                write_ascii_capture(frame, args.capture)
            else:
                image = ChristmasSceneV2().render_pixels(args.columns, args.rows, args.time)
                write_png(image, args.capture)
        except OSError as error:
            print(f"{parser.prog}: {error}", file=sys.stderr)
            return 1
        return 0

    if args.window or args.export is not None:
        if min(args.width, args.height, args.font_size) < 1 or not 0 <= args.glow <= 1:
            parser.error("graphical dimensions and font size must be positive, and glow must be between 0 and 1")
        if args.export is not None:
            if name not in _ASCII_CAPTURES:
                parser.error("--export requires an animation with deterministic frame capture")
            if args.frames < 1 or not math.isfinite(args.time) or args.time < 0:
                parser.error("--export requires a positive frame count and finite nonnegative start time")
            if name in _ASCII_CHRISTMAS:
                ascii_options["adaptive"] = False
        try:
            from .glyph_image import GlyphImage

            size = args.width, args.height
            painter = GlyphImage(args.font_size, font=args.font, glow=args.glow, overlays=tuple(args.overlay))
            if min(painter.grid_size(*size)) < 1:
                raise ValueError("The canvas must fit at least one character cell")
            animation = ANIMATIONS[name](**ascii_options)
            if args.export is None:
                from .window import WindowOutput

                AnimationEngine(WindowOutput(size, painter), fps).run(animation)
            else:
                from .offline import export

                export(animation, painter, args.export, size=size, fps=fps, count=args.frames,
                       start=args.time, ffmpeg=args.ffmpeg)
        except KeyboardInterrupt:
            return 130
        except (OSError, ValueError) as error:
            print(f"{parser.prog}: {error}", file=sys.stderr)
            return 1
        return 0

    mode = args.color
    if mode == "auto":
        mode = "truecolor" if name == "christmas-v2" or name in _ASCII_CAPTURES else detect_color_mode()
    renderer = TerminalRenderer(sys.stdout, mode)
    try:
        AnimationEngine(renderer, fps).run(ANIMATIONS[name](**ascii_options))
    except KeyboardInterrupt:
        return 130
    except OSError as error:
        print(f"{parser.prog}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
