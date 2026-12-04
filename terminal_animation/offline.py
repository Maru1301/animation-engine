"""Deterministic PNG and MP4 export from absolute-time scene evaluation."""

import math
import shutil
import subprocess
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryFile
from typing import Protocol
from uuid import uuid4

from .framebuffer import Framebuffer
from .glyph_image import GlyphImage


class AbsoluteScene(Protocol):
    def render_at(self, frame: Framebuffer, seconds: float) -> None: ...


def _images(scene: AbsoluteScene, painter: GlyphImage, size, start, fps, count):
    frame = Framebuffer(*painter.grid_size(*size))
    for index in range(count):
        frame.clear()
        scene.render_at(frame, start + index / fps)
        yield painter.render(frame, size)


def _video(images, target: Path, size, fps, encoder):
    width, height = size
    command = [
        encoder, "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{width}x{height}",
        "-framerate", str(fps), "-i", "pipe:0", "-an",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(target),
    ]
    with TemporaryFile() as log:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
        stream = process.stdin
        assert stream is not None
        interrupted_pipe = False
        try:
            try:
                for image in images:
                    stream.write(image.tobytes())
                stream.close()
            except BrokenPipeError:
                interrupted_pipe = True
            code = process.wait()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            with suppress(BrokenPipeError):
                stream.close()
        if interrupted_pipe or code or not target.is_file() or not target.stat().st_size:
            length = log.seek(0, 2)
            log.seek(max(0, length - 2000))
            detail = log.read().decode(errors="replace").strip()
            raise OSError(f"FFmpeg export failed ({code}). {detail}".rstrip())


def export(scene: AbsoluteScene, painter: GlyphImage, destination: Path, *,
           size: tuple[int, int], fps: int, count: int, start: float = 0,
           ffmpeg: str | None = None) -> None:
    """Write a PNG, MP4, or directory of numbered PNG frames."""
    if fps <= 0 or count <= 0 or not math.isfinite(start) or start < 0:
        raise ValueError("Export requires a positive frame count and FPS and a finite nonnegative start time")
    if min(painter.grid_size(*size)) < 1:
        raise ValueError("The output canvas must fit at least one character cell")
    suffix = destination.suffix.lower()
    if suffix not in {"", ".png", ".mp4"}:
        raise ValueError("Export needs a .png file, .mp4 file, or extensionless directory")
    if suffix == ".png" and count != 1:
        raise ValueError("Use a directory or .mp4 path for multiple frames")
    encoder = None
    if suffix == ".mp4":
        if any(dimension % 2 for dimension in size):
            raise ValueError("MP4 width and height must be even")
        encoder = shutil.which(ffmpeg or "ffmpeg")
        if encoder is None:
            raise OSError("MP4 export requires FFmpeg with libx264. Put it on PATH or pass --ffmpeg PATH.")
    if destination.exists():
        raise FileExistsError(f"Export destination already exists: {destination}")
    images = _images(scene, painter, size, start, fps, count)
    staging = destination.parent / f".ascii-export-{uuid4().hex}"
    staging.mkdir()
    try:
        target = staging / destination.name
        if suffix == ".mp4":
            _video(images, target, size, fps, encoder)
        elif suffix == ".png":
            next(images).save(target)
        else:
            target.mkdir()
            for index, image in enumerate(images):
                image.save(target / f"frame-{index:06d}.png")
        if destination.exists():
            raise FileExistsError(f"Export destination already exists: {destination}")
        target.rename(destination)
    finally:
        shutil.rmtree(staging)
