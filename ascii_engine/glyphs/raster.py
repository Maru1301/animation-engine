"""Pygame glyph writes derived from the @dwcminh.ascii reference artwork."""

import numpy as np
import pygame


def blit_rgb_glyphs(surface: pygame.Surface, atlas: np.ndarray, indices: np.ndarray) -> None:
    """Assemble a row/column grid of RGB tiles and write it into the native surface."""
    width, height = surface.get_size()
    pygame.surfarray.blit_array(surface, atlas[indices].transpose(1, 3, 0, 2, 4).reshape(width, height, 3))


def multiply_rgb_tint(surface: pygame.Surface, tint: np.ndarray) -> None:
    """Expand an already quantized uint8 RGB grid with nearest-neighbor scaling and multiply."""
    tint_surface = pygame.surfarray.make_surface(tint.transpose(1, 0, 2))
    surface.blit(pygame.transform.scale(tint_surface, surface.get_size()), (0, 0), special_flags=pygame.BLEND_MULT)


def blit_palettized_glyphs(surface: pygame.Surface, atlas: np.ndarray, indices: np.ndarray,
                          palette: list[tuple[int, int, int]]) -> None:
    """Assemble a row/column grid of index tiles and blit it using the supplied palette."""
    glyphs = pygame.image.frombuffer(atlas[indices].transpose(0, 2, 1, 3).tobytes(), surface.get_size(), "P")
    glyphs.set_palette(palette)
    surface.blit(glyphs, (0, 0))
