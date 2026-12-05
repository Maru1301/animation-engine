"""File output for already rendered RGB frames."""

from .screenshot import write_png
from .video import encode_video

__all__ = ["encode_video", "write_png"]
