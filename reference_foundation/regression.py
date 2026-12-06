"""Compare pinned upstream, byte-preserved import, and launcher output."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageOps, __version__ as PILLOW

from ascii_engine.output import encode_video, write_png

from .launcher import (
    ARTWORKS, CANDIDATE, FPS, MANIFEST, UPSTREAM, advance, create_renderer,
    init_headless, load_artwork, pygame,
)


# Select scenes by visible events, including the reset for the pieces that loop.
PHASES = {
    "BETTA-FISH": ((1.5, "Construction"), (4.65, "Fin and turning"),
                   (9.0, "Mature color waves"), (16.8, "Glints and bubbles")),
    "CAPYBARA": ((1.8, "Fruit and water"), (7.0, "Wake and expression"),
                 (12.8, "Mature pool and reflections"), (15.15, "Fireworks")),
    "DUO-OWL": ((2.4, "Assembly"), (6.6, "Turn and face"),
                (10.8, "Mature owl and hearts"), (16.7, "Celebration")),
    "EIFFEL-TOWER": ((2.4, "Structural build"), (6.4, "Upper construction"),
                    (11.5, "Mature tower and sweep"), (16.6, "Fireworks")),
    "HEART": ((2.6, "Curve construction"), (6.6, "Density transition"),
              (11.63, "Volume and reveal sweep"), (15.5, "Mature sparkles")),
    "POOLROOMS": ((0.4, "Opening view"), (5.2, "Camera drift and slide"),
                  (9.05, "Reflections and caustics"), (15.5, "Atmosphere and water")),
    "ROSE-BOUQUET": ((2.8, "Stems and first stars"), (6.7, "Opening and wrap"),
                     (13.6, "Mature composition"), (15.3, "Title and flares")),
    "SNOW-GLOBE": ((3.0, "Glass construction"), (7.0, "Cabin build"),
                   (10.95, "Window reveal"), (16.1, "Mature snow and message"),
                   (20.5, "Rotation resumes")),
    "UNIVERSE": ((2.4, "Launch pad"), (7.1, "Ascent"), (17.0, "Orrery"),
                 (27.1, "Cosmic scale")),
}
VARIANTS = ("Original upstream", "Preserved import", "Extracted candidate")
CLIP_TICKS = 24
PREROLL_TICKS = 18


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify_inputs(upstream):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(upstream), *args], text=True).strip()

    if git("rev-parse", "HEAD") != MANIFEST["commit"] or git("status", "--porcelain"):
        raise ValueError("Upstream must be a clean checkout of the pinned revision")
    for path, entry in MANIFEST["files"].items():
        if git("rev-parse", f"HEAD:{path}") != entry["git_blob"]:
            raise ValueError(f"Unexpected upstream object for {path}")
        if sha256((UPSTREAM / path).read_bytes()) != entry["sha256"]:
            raise ValueError(f"Imported bytes changed for {path}")
        checked = (upstream / path).read_bytes()
        if sha256(checked) != entry["sha256"] and sha256(checked.replace(b"\r\n", b"\n")) != entry["sha256"]:
            raise ValueError(f"Upstream checkout bytes changed for {path}")


def schedule(name, artwork):
    for phase, label in PHASES[name]:
        first = round(FPS * phase) - CLIP_TICKS // 2
        yield label, tuple(tick / FPS for tick in range(first - PREROLL_TICKS, first + CLIP_TICKS)
                           if tick >= 0), min(PREROLL_TICKS, first)
    if hasattr(artwork, "LOOP"):
        end_tick = round(FPS * artwork.LOOP)
        first = end_tick - CLIP_TICKS // 2
        times = [tick / FPS for tick in range(first - PREROLL_TICKS, end_tick)]
        for _ in range(CLIP_TICKS // 2):
            times.append(advance(artwork, times[-1], 1 / FPS))
        yield "Loop boundary", tuple(times), PREROLL_TICKS


def compare_bytes(expected, actual, size):
    if expected == actual:
        return {"different_pixels": 0, "max_channel_delta": 0}
    width, height = size
    first = np.frombuffer(expected, dtype=np.uint8).reshape(height, width, 3)
    second = np.frombuffer(actual, dtype=np.uint8).reshape(height, width, 3)
    delta = np.abs(first.astype(np.int16) - second)
    return {"different_pixels": int(np.count_nonzero(np.any(delta, axis=-1))),
            "max_channel_delta": int(delta.max())}


def save_sheet(items, size, columns, path):
    w, h = size
    panel = Image.new("RGB", (columns * (w+8), ((len(items)+columns-1)//columns) * (h+29)), "#14171d")
    draw = ImageDraw.Draw(panel)
    for index, (label, image) in enumerate(items):
        x, y = (index % columns) * (w+8), (index // columns) * (h+29)
        fitted = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
        panel.paste(fitted, (x+(w-fitted.width)//2, y+24+(h-fitted.height)//2))
        draw.text((x+5, y+5), label, fill="white")
    panel.save(path, quality=93)


def metrics(image):
    pixels = np.asarray(image, dtype=np.int32)
    luminance = (54*pixels[:, :, 0]+183*pixels[:, :, 1]+19*pixels[:, :, 2]) / 256
    return {"rgb_mean": pixels.mean(axis=(0, 1)).round(3).tolist(),
            "luminance_p50_p95_p99": np.percentile(luminance, [50, 95, 99]).round(3).tolist(),
            "rgb_histogram_16_bins": [np.bincount(channel.ravel() // 16, minlength=16).tolist()
                                      for channel in pixels.transpose(2, 0, 1)]}


def measure(factories, times):
    results = [[], [], []]
    for repeat in range(3):
        renderers = [factory() for factory in factories]
        for sample, timestamp in enumerate(times):
            start = (repeat + sample) % len(renderers)
            for variant in range(start, start + len(renderers)):
                index = variant % len(renderers)
                begin = perf_counter_ns()
                renderers[index].draw(timestamp)
                if sample >= 6:
                    results[index].append((perf_counter_ns() - begin) / 1e6)
    return {label: {"frames": len(values), "draw_ms_p50_p95": np.percentile(values, (50, 95)).round(3).tolist()}
            for label, values in zip(VARIANTS, results)}


def decoded_contact(path, ffmpeg, stills, canvas, output):
    frames = list(stills)
    if frames[-1]["label"] == "Loop boundary":
        frames.append({"label": "After reset", "motion_frame": frames[-1]["motion_frame"] + 3})
    indices = "+".join(f"eq(n\\,{item['motion_frame']})" for item in frames)
    w, h = canvas
    filter_arg = f"select='{indices}',scale={w}:{h}"
    data = subprocess.check_output([ffmpeg, "-v", "error", "-xerror", "-i", str(path), "-vf", filter_arg,
                                    "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
    pitch = w*h*3
    if len(data) != pitch*len(frames):
        raise RuntimeError("Decoded contact frame count differs from the review plan")
    frames = [(item["label"], Image.frombytes("RGB", canvas, data[i*pitch:(i+1)*pitch]))
              for i, item in enumerate(frames)]
    save_sheet(frames, canvas, 3, output)


def verify_historical(name, output, report, baseline, ffmpeg):
    original = baseline / name.lower()
    previous = json.loads((original / "report.json").read_text(encoding="utf8"))
    hashes = json.loads((baseline / "verification.json").read_text(encoding="utf8"))
    expected = hashes["artworks"][name.lower()]
    if report["windows"] != previous["windows"] or report["compared_frames"] != previous["compared_frames"]:
        raise RuntimeError(f"{name}: historical replay schedule changed")
    if report["mono_font"] != previous["mono_font"] or report.get("equation_fonts") != previous.get("equation_fonts"):
        raise RuntimeError(f"{name}: historical font file, hash or weight changed")
    for still, old in zip(report["stills"], previous["stills"], strict=True):
        with Image.open(original / old["file"]) as image, Image.open(output / still["file"]) as candidate:
            if (image.mode, image.size, image.tobytes()) != (candidate.mode, candidate.size, candidate.tobytes()):
                raise RuntimeError(f"{name} {still['file']}: archived PNG pixels changed")
        if still["time"] != old["time"] or still["rgb_sha256"] != old["rgb_sha256"]:
            raise RuntimeError(f"{name} {still['file']}: archived RGB evidence differs")
    actual = report["video"]
    for key in ("canvas", "fps", "decoded_frames", "duration_seconds", "padding_right_bottom"):
        if actual[key] != expected[key]:
            raise RuntimeError(f"{name}: historical video {key} changed")
    result = subprocess.check_output(
        [ffmpeg, "-hide_banner", "-v", "error", "-xerror", "-i", str(output / "motion.mp4"),
         "-map", "0:v:0", "-f", "hash", "-hash", "sha256", "-"], text=True)
    decoded_hash = result.strip().removeprefix("SHA256=")
    archived_hash = expected.get("matching_archive_video_sha256") or expected["current_decoded_video_sha256"]
    if decoded_hash != archived_hash:
        raise RuntimeError(f"{name}: decoded-video SHA-256 differs from the archive")
    return {"pngs_exact": len(report["stills"]), "decoded_video_sha256": decoded_hash}


def capture(name, upstream, output, ffmpeg, baseline):
    original = load_artwork(name, upstream)
    imported = load_artwork(name)
    candidate = load_artwork(name, CANDIDATE)
    factories = (original.Renderer, imported.Renderer, lambda: create_renderer(candidate))
    size = original.COLS * original.CW, original.ROWS * original.CH
    windows = list(schedule(name, original))
    stills, tiles, crops = [], [], []
    report = {"artwork": name, "source": ARTWORKS[name], "candidate_source": f"candidate/{ARTWORKS[name]}",
              "candidate_source_sha256": sha256((CANDIDATE / ARTWORKS[name]).read_bytes()),
              "windows": [], "native_canvas": size,
              "grid": [original.COLS, original.ROWS], "cell": [original.CW, original.CH],
              "font_px": original.FONT_PX, "loop_seconds": getattr(original, "LOOP", None),
              "compared_frames": 0, "different_frames": dict.fromkeys(VARIANTS[1:], 0)}
    bold = name == "HEART"
    font = pygame.font.match_font(original.MONO, bold=bold)
    if font is None:
        raise RuntimeError(f"Could not resolve a monospace font for {name}")
    report["mono_font"] = {"file": Path(font).name, "sha256": sha256(Path(font).read_bytes()), "bold": bold}
    if name == "HEART":
        report["equation_fonts"] = [
            {"file": path.name, "sha256": sha256(path.read_bytes())}
            for path in map(Path, (original.MATH, original.MATH_ITALIC)) if path.is_file()
        ]
    tree = ast.parse((UPSTREAM / ARTWORKS[name]).read_bytes())
    literal_seeds = {call.args[0].value for call in ast.walk(tree)
                     if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                     and call.func.attr == "default_rng" and call.args
                     and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, int)}
    report["literal_default_rng_seeds"] = sorted(literal_seeds)
    output.mkdir(parents=True, exist_ok=True)

    def compare_windows():
        motion_frame = 0
        for window, (label, times, preroll) in enumerate(windows, start=1):
            renderers = [factory() for factory in factories]
            report["windows"].append({"phase": label, "preroll": preroll, "times": list(times[preroll:])})
            for tick, timestamp in enumerate(times):
                pixels = [pygame.image.tobytes(renderer.draw(timestamp), "RGB") for renderer in renderers]
                report["compared_frames"] += 1
                for variant, actual in zip(VARIANTS[1:], pixels[1:]):
                    comparison = compare_bytes(pixels[0], actual, size)
                    if comparison["different_pixels"]:
                        report["different_frames"][variant] += 1
                        diff_image = Image.frombytes("RGB", size, actual)
                        diff_image.save(output / f"failure-{window}-{tick}-{variant.split()[0]}.png")
                        raise RuntimeError(f"{name} {label} {timestamp:g}s {variant}: {comparison}")
                if tick == preroll + (CLIP_TICKS//2 - (1 if label == "Loop boundary" else 0)):
                    images = [Image.frombytes("RGB", size, frame) for frame in pixels]
                    filename = f"phase-{window}.png"
                    write_png(pixels[2], output / filename, width=size[0], height=size[1], overwrite=True)
                    with Image.open(output / filename) as saved:
                        if saved.mode != "RGB" or saved.size != size or saved.tobytes() != pixels[0]:
                            raise RuntimeError(f"{name} {filename}: PNG changed RGB pixels")
                    stills.append({"file": filename, "label": label, "time": timestamp,
                                   "motion_frame": motion_frame, "rgb_sha256": sha256(pixels[0]),
                                   "png_rgb_exact": True, "color": metrics(images[0])})
                    for variant, image in zip(VARIANTS, images):
                        tiles.append((f"{variant} | {timestamp:.2f}s", image))
                        if window == 3:
                            w, h = size
                            crop = image.crop((w//2-50, h//2-65, w//2+50, h//2+65))
                            crops.append((variant, crop.resize((200, 260), Image.Resampling.NEAREST)))
                if tick >= preroll:
                    yield pixels[2]
                    motion_frame += 1

    video = output / "motion.mp4"
    report["video"] = encode_video(compare_windows(), video, width=size[0], height=size[1], fps=FPS,
                                   ffmpeg=ffmpeg)
    report["stills"] = stills
    report["draw_benchmark"] = measure(factories, windows[2][1][-30:])
    save_sheet(tiles, (240, 315), 3, output / "comparison.jpg")
    save_sheet(crops, (200, 260), 3, output / "glyph-detail.jpg")
    decoded_contact(video, ffmpeg, stills, (256, round(256*size[1]/size[0]/2)*2),
                    output / "decoded-motion.jpg")
    report["historical"] = verify_historical(name, output, report, baseline, ffmpeg)
    (output / "report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--artwork", type=str.upper, choices=tuple(ARTWORKS))
    parser.add_argument("--output-dir", type=Path, default=Path("captures/v2/r2.6b"))
    parser.add_argument("--baseline-dir", type=Path, default=Path("captures/v2/r2.6a"))
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    verify_inputs(args.upstream)
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    init_headless()
    try:
        for name in (args.artwork,) if args.artwork else ARTWORKS:
            report = capture(name, args.upstream, args.output_dir / name.lower(), args.ffmpeg, args.baseline_dir)
            print(f"{name}: {report['compared_frames']} exact RGB frame triples", flush=True)
    finally:
        pygame.quit()
    ffmpeg = subprocess.check_output([args.ffmpeg, "-version"], text=True).splitlines()[0]
    versions = {"python": sys.version.split()[0], "numpy": np.__version__, "pygame-ce": pygame.version.ver,
                "pillow": PILLOW, "sdl": pygame.get_sdl_version(), "ffmpeg": ffmpeg, "target_fps": FPS,
                "gaussian_blur_available": hasattr(pygame.transform, "gaussian_blur"),
                "smoothscale_backend": pygame.transform.get_smoothscale_backend()}
    (args.output_dir / "environment.json").write_text(json.dumps(versions, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
