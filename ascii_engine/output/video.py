"""Stream native RGB24 frames into H.264 and verify a complete decode."""

from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter

from ._rgb import check_rgb, frame_size


def _stream(command, frames, expected, destination):
    count = 0
    with TemporaryFile() as diagnostics:
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=diagnostics)
        except OSError as error:
            raise OSError(f"Cannot start FFmpeg executable {command[0]!r}: {error}") from error
        stream = process.stdin
        try:
            interrupted = False
            try:
                for frame in frames:
                    check_rgb(frame, expected)
                    stream.write(frame)
                    count += 1
                stream.close()
            except BrokenPipeError:
                interrupted = True
            status = process.wait()
            if not count and not interrupted:
                raise ValueError("Video export requires at least one RGB24 frame")
            if interrupted or status:
                end = diagnostics.seek(0, 2)
                diagnostics.seek(max(0, end - 4096))
                detail = diagnostics.read().decode(errors="replace").strip()
                raise RuntimeError(f"FFmpeg encoding failed for {destination} (exit {status}): {detail}")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            with suppress(BrokenPipeError):
                stream.close()
    return count


def _verify(path, ffmpeg, expected_frames, canvas, fps):
    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-nostats", "-v", "info", "-xerror", "-i", str(path),
         "-map", "0:v:0", "-an", "-progress", "pipe:1", "-f", "null", "-"],
        capture_output=True, text=True, errors="replace",
    )
    if result.returncode:
        raise RuntimeError(f"FFmpeg full decode failed for {path.name}: {result.stderr[-4096:].strip()}")
    progress = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    decoded = int(progress.get("frame", 0))
    if progress.get("progress") != "end" or decoded != expected_frames:
        raise RuntimeError(f"Expected {expected_frames} decoded frames, got {decoded}")
    stream = re.search(r"Video: h264\b[^\n]*?,\s*(\d+)x(\d+)[ ,][^\n]*?\b([\d.]+) fps\b", result.stderr)
    if not stream or (int(stream[1]), int(stream[2]), float(stream[3])) != (*canvas, fps):
        raise RuntimeError(f"Decoded H.264 stream does not match {canvas[0]}x{canvas[1]} at {fps} FPS")
    duration = int(progress.get("out_time_us", 0)) / 1_000_000
    if abs(duration - expected_frames / fps) > 0.001:
        raise RuntimeError(f"Decoded duration {duration:g}s differs from {expected_frames / fps:g}s")
    return decoded, duration


def encode_video(frames: Iterable[bytes], destination: str | Path, *,
                 width: int, height: int, fps: int, ffmpeg: str | Path = "ffmpeg") -> dict:
    """Write a verified MP4. Add at most one black pixel at the right and bottom for yuv420p."""
    expected = frame_size(width, height)
    if type(fps) is not int or fps < 1:
        raise ValueError("Video FPS must be a positive integer")
    path = Path(destination)
    if path.suffix.lower() != ".mp4":
        raise ValueError("Video destination must end in .mp4")
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas = width + width % 2, height + height % 2
    with TemporaryDirectory(prefix=".ascii-video-", dir=path.parent) as staging:
        temporary = Path(staging) / path.name
        command = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
                   "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{width}x{height}",
                   "-framerate", str(fps), "-i", "pipe:0", "-an", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                   "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(temporary)]
        started = perf_counter()
        count = _stream(command, frames, expected, path)
        encode_seconds = perf_counter() - started
        started = perf_counter()
        decoded, duration = _verify(temporary, ffmpeg, count, canvas, fps)
        decode_seconds = perf_counter() - started
        temporary.replace(path)
    return {"frames": count, "fps": fps, "canvas": list(canvas), "native_canvas": [width, height],
            "padding_right_bottom": [canvas[0] - width, canvas[1] - height],
            "decoded_frames": decoded, "duration_seconds": duration,
            "encode_pipeline_seconds": round(encode_seconds, 3),
            "decode_seconds": round(decode_seconds, 3)}
