"""Pygame surface operations for artwork-authored glow and history passes."""

from .glow import add_weighted_glow, downsample_blur
from .trails import attenuate_history, merge_history

__all__ = ["add_weighted_glow", "attenuate_history", "downsample_blur", "merge_history"]
