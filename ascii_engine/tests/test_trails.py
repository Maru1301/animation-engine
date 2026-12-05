import unittest

import pygame

from ascii_engine.compositing import attenuate_history, merge_history


class HistoryTests(unittest.TestCase):
    def test_attenuation_uses_exact_quantization_and_original_pixel_format(self):
        for flags in (0, pygame.SRCALPHA):
            history = pygame.Surface((5, 3), flags)
            history.fill((255, 137, 5, 81))
            history.set_at((4, 2), (0, 255, 115, 184))
            expected = history.copy()
            for coefficient, byte in ((1, 255), (.45, 114), (.40, 102), (.50, 127), (0, 0)):
                with self.subTest(flags=flags, coefficient=coefficient):
                    expected.fill((byte,)*3, special_flags=pygame.BLEND_MULT)
                    attenuate_history(history, coefficient)
                    self.assertEqual(pygame.image.tobytes(history, "RGBA"),
                                     pygame.image.tobytes(expected, "RGBA"))
                    self.assertEqual(history.get_masks(), expected.get_masks())

    def test_mixed_saturated_and_empty_marks_merge_without_mutating_the_source(self):
        history = pygame.Surface((3, 5))
        moving = pygame.Surface((3, 5))
        history.set_at((1, 3), (255, 71, 8))
        moving.set_at((1, 3), (0, 160, 255))
        before = pygame.image.tobytes(moving, "RGBA")
        merge_history(history, moving)
        self.assertEqual(history.get_at((1, 3)), pygame.Color(255, 160, 255))
        self.assertEqual(history.get_at((0, 0)), pygame.Color(0, 0, 0))
        self.assertEqual(pygame.image.tobytes(moving, "RGBA"), before)

    def test_repeated_attenuation_and_empty_rgba_merges_match_pygame(self):
        history = pygame.Surface((3, 5), pygame.SRCALPHA)
        history.fill((247, 128, 13, 57))
        expected = history.copy()
        marks = pygame.Surface(history.get_size(), pygame.SRCALPHA)
        marks.set_at((1, 1), (12, 31, 255, 84))
        for step in range(5):
            if step == 2:
                marks.fill((0, 0, 0, 0))
            expected.fill((114,)*3, special_flags=pygame.BLEND_MULT)
            expected.blit(marks, (0, 0), special_flags=pygame.BLEND_MAX)
            attenuate_history(history, .45)
            merge_history(history, marks)
            self.assertEqual(pygame.image.tobytes(history, "RGBA"),
                             pygame.image.tobytes(expected, "RGBA"))

    def test_merging_the_same_surface_at_its_origin_preserves_pixels(self):
        history = pygame.Surface((7, 3), pygame.SRCALPHA)
        history.fill((219, 0, 255, 84))
        before = pygame.image.tobytes(history, "RGBA")
        merge_history(history, history)
        self.assertEqual(pygame.image.tobytes(history, "RGBA"), before)


if __name__ == "__main__":
    unittest.main()
