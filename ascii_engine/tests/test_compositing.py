import unittest

import pygame

from ascii_engine.compositing import add_weighted_glow, downsample_blur


class CompositingTests(unittest.TestCase):
    def test_addition_saturates_and_changes_only_the_destination(self):
        layer = pygame.Surface((1, 1))
        layer.fill((100, 60, 20))
        destination = pygame.Surface((2, 2))
        destination.fill((230, 240, 20))
        add_weighted_glow(destination, layer, 1.0)
        self.assertEqual(destination.get_at((1, 1)), pygame.Color(255, 255, 40))
        self.assertEqual(layer.get_at((0, 0)), pygame.Color(100, 60, 20))
        self.assertEqual(layer.get_size(), (1, 1))

    def test_weighted_blending_preserves_quantization_and_rgba_surface_semantics(self):
        layer = pygame.Surface((2, 2), flags=pygame.SRCALPHA)
        layer.fill((241, 107, 89, 120))
        layer.set_at((1, 1), (27, 190, 250, 211))
        destination = pygame.Surface((5, 3), flags=pygame.SRCALPHA)
        destination.fill((31, 50, 84, 76))
        expected = destination.copy()
        pixels = pygame.image.tobytes(layer, "RGBA")
        temporary = pygame.transform.smoothscale(layer, expected.get_size())
        temporary.fill((178, 178, 178), special_flags=pygame.BLEND_MULT)
        expected.blit(temporary, (0, 0), special_flags=pygame.BLEND_ADD)
        add_weighted_glow(destination, layer, .70)
        self.assertEqual(pygame.image.tobytes(destination, "RGBA"), pygame.image.tobytes(expected, "RGBA"))
        self.assertEqual(pygame.image.tobytes(layer, "RGBA"), pixels)
        self.assertEqual(destination.get_masks(), expected.get_masks())

    def test_odd_sizes_preserve_explicit_floor_dimensions_and_minimum_nonzero_size(self):
        surface = pygame.Surface((9, 11))
        for x in range(9):
            surface.set_at((x, 5), (x*25, 243, 137))
        original = pygame.image.tobytes(surface, "RGBA")
        tight = downsample_blur(surface, (9//4, 11//4), 2)
        wide = downsample_blur(tight, (9//8, 11//8), 3)
        self.assertEqual(tight.get_size(), (2, 2))
        self.assertEqual(wide.get_size(), (1, 1))
        self.assertEqual(tight.get_masks(), surface.get_masks())
        self.assertEqual(pygame.image.tobytes(surface, "RGBA"), original)
        self.assertIsNot(tight, surface)

    @unittest.skipUnless(hasattr(pygame.transform, "gaussian_blur"), "Optional Pygame Gaussian unavailable")
    def test_enabled_gaussian_uses_existing_radius_and_minimum_radius(self):
        source = pygame.Surface((13, 15))
        source.fill((8, 20, 15))
        source.fill((250, 255, 242), (0, 0, 7, 7))
        scaled = pygame.transform.smoothscale(source, (7, 8))
        for radius in (0, 2, 3):
            with self.subTest(radius=radius):
                expected = pygame.transform.gaussian_blur(scaled, max(1, radius))
                actual = downsample_blur(source, (7, 8), radius)
                self.assertEqual(pygame.image.tobytes(actual, "RGBA"), pygame.image.tobytes(expected, "RGBA"))

    def test_missing_gaussian_falls_back_to_smoothscale_only(self):
        source = pygame.Surface((13, 15))
        source.fill((12, 85, 113))
        source.set_at((0, 1), (248, 254, 236))
        blur = getattr(pygame.transform, "gaussian_blur", None)
        if blur is not None:
            self.addCleanup(setattr, pygame.transform, "gaussian_blur", blur)
            del pygame.transform.gaussian_blur
        result = downsample_blur(source, (2, 3), 2)
        expected = pygame.transform.smoothscale(source, (2, 3))
        self.assertEqual(pygame.image.tobytes(result, "RGBA"), pygame.image.tobytes(expected, "RGBA"))


if __name__ == "__main__":
    unittest.main()
