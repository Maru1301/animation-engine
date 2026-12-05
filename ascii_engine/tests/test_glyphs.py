import os
import unittest
from unittest.mock import patch

import numpy as np
import pygame

from ascii_engine.glyphs import (
    PRINTABLE_ASCII, GridMetrics, blit_palettized_glyphs, blit_rgb_glyphs,
    build_grayscale_atlas, build_rgb_atlas, multiply_rgb_tint,
)


class GlyphTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, SDL_VIDEODRIVER="dummy")
        environment.start()
        self.addCleanup(environment.stop)
        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((1, 1))

    def test_grid_uses_authored_odd_and_even_pixel_dimensions(self):
        self.assertEqual(GridMetrics(113, 103, 7, 10).canvas_size, (791, 1030))
        grid = GridMetrics(88, 74, 9, 14)
        self.assertEqual(grid.cell_size, (9, 14))
        self.assertEqual(grid.canvas_size, (792, 1036))

    def test_ascii_order_and_native_tile_pixels_with_clipping_and_centering(self):
        self.assertEqual(tuple(map(ord, PRINTABLE_ASCII)), tuple(range(32, 127)))
        font = pygame.font.Font(None, 19)
        for width, height in ((7, 9), (8, 10), (16, 24)):
            with self.subTest(width=width, height=height):
                atlas = build_rgb_atlas(font, (width, height))
                self.assertEqual(atlas.shape, (95, height, width, 3))
                self.assertEqual(atlas.dtype, np.uint8)
                self.assertFalse(atlas[0].any())
                for char in " ilW#@/\\-~":
                    tile = pygame.Surface((width, height))
                    glyph = font.render(char, True, (255, 255, 255))
                    tile.blit(glyph, ((width-glyph.get_width())//2, (height-glyph.get_height())//2))
                    expected = pygame.surfarray.array3d(tile).transpose(1, 0, 2)
                    np.testing.assert_array_equal(atlas[ord(char)-32], expected)
                if width == 7:
                    self.assertGreater(font.size("W")[0], width)
                    self.assertGreater(font.size("W")[1], height)

    def test_grayscale_is_exact_red_channel_for_bold_and_regular_fonts(self):
        font = pygame.font.Font(None, 15)
        for bold in (False, True):
            font.set_bold(bold)
            gray = build_grayscale_atlas(font, (9, 14))
            self.assertEqual(gray.shape, (95, 14, 9))
            self.assertEqual(gray.dtype, np.uint8)
            np.testing.assert_array_equal(gray, build_rgb_atlas(font, (9, 14))[..., 0])

    def test_rgb_writes_axes_and_nearest_tint_at_native_resolution(self):
        atlas = np.arange(4*2*3*3, dtype=np.uint8).reshape(4, 2, 3, 3)
        grid = np.array([[2, 0], [3, 1], [0, 2]])
        surface = pygame.Surface((6, 6))
        blit_rgb_glyphs(surface, atlas, grid)
        expected = np.vstack([np.hstack([atlas[i] for i in row]) for row in grid])
        np.testing.assert_array_equal(pygame.surfarray.array3d(surface).transpose(1, 0, 2), expected)
        surface.fill((255, 255, 255))
        tint = np.arange(3*2*3, dtype=np.uint8).reshape(3, 2, 3) * 13
        multiply_rgb_tint(surface, tint)
        expanded = np.repeat(np.repeat(tint, 2, axis=0), 3, axis=1)
        np.testing.assert_array_equal(pygame.surfarray.array3d(surface).transpose(1, 0, 2), expanded)

    def test_palettized_indices_use_the_supplied_palette_and_row_major_grid(self):
        atlas = np.arange(4*2*3, dtype=np.uint8).reshape(4, 2, 3)
        grid = np.array([[3, 1, 2], [0, 3, 2]])
        surface = pygame.Surface((9, 4))
        palette = [(value, 255-value, value//2) for value in range(256)]
        blit_palettized_glyphs(surface, atlas, grid, palette)
        expected = np.vstack([np.hstack([atlas[i] for i in row]) for row in grid])
        expected_rgb = np.asarray(palette)[expected]
        np.testing.assert_array_equal(pygame.surfarray.array3d(surface).transpose(1, 0, 2), expected_rgb)


if __name__ == "__main__":
    unittest.main()
