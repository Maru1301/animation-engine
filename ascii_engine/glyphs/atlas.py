"""Printable ASCII atlases derived from the @dwcminh.ascii reference artwork."""

import numpy as np
import pygame


PRINTABLE_ASCII = "".join(map(chr, range(32, 127)))


def _tiles(font, cell_size):
    width, height = cell_size
    for character in PRINTABLE_ASCII:
        tile = pygame.Surface(cell_size)
        glyph = font.render(character, True, (255, 255, 255))
        tile.blit(glyph, ((width - glyph.get_width()) // 2, (height - glyph.get_height()) // 2))
        yield pygame.surfarray.array3d(tile).transpose(1, 0, 2)


def build_rgb_atlas(font: pygame.font.Font, cell_size: tuple[int, int]) -> np.ndarray:
    """Return uint8 tiles with axes (ASCII index, cell row, cell column, RGB)."""
    return np.stack(list(_tiles(font, cell_size)))


def build_grayscale_atlas(font: pygame.font.Font, cell_size: tuple[int, int]) -> np.ndarray:
    """Return the original red-channel indices with axes (index, cell row, cell column)."""
    return np.stack([tile[..., 0] for tile in _tiles(font, cell_size)])
