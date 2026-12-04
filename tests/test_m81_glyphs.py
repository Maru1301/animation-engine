"""Regression checks for the isolated font coverage experiment."""

import unittest

try:
    import numpy as np
    import PIL
except ImportError as exc:
    raise unittest.SkipTest("The glyph experiment requires NumPy and Pillow") from exc

from terminal_animation.animations.torus3d import Torus3D
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from tools.m8_baseline import to_ansi
from tools.m81_glyph_calibration import (
    FontCoverage, STEPS_PER_SLOT, decode_srgb, encode_srgb, eligible, install_tables, ramp_table,
)
from tools.m81_glyphs import probes, sample


class GlyphCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.profile = FontCoverage(GlyphImage(15))
        except OSError as exc:
            raise unittest.SkipTest("No default monospace font available") from exc

    def test_color_round_trip_and_measured_blank(self):
        levels = np.linspace(0, 1, 1001)
        np.testing.assert_allclose(decode_srgb(encode_srgb(levels)), levels, atol=1e-6)
        self.assertEqual(self.profile.antialiased[0], 0)
        self.assertGreater(self.profile.antialiased[ord("#") - 32], 0)

    def test_preserve_mask_of_visible_slots_and_authored_exceptions(self):
        palette = " .,:-=+*#%@"
        background = np.array((3, 5, 8)) / 255
        for mode in ("B1", "B2"):
            table = ramp_table(palette, None, self.profile, mode, background)
            self.assertTrue(set(table) <= set(palette.encode("ascii")))
            levels_per_slot = STEPS_PER_SLOT if mode == "B2" else 1
            np.testing.assert_array_equal(np.frombuffer(table, dtype=np.uint8) == 32,
                                          np.repeat(np.array(list(palette)) == " ", levels_per_slot))
            self.assertFalse(eligible("...+*"))
            self.assertEqual(ramp_table("...+*", None, self.profile, mode, background), b"...+*")
            self.assertEqual(ramp_table(palette, "-|/+", self.profile, mode, background), palette.encode())
        self.assertEqual(ramp_table(palette, None, None, "baseline", background), palette.encode())

    def test_calibrated_table_reduces_gray_model_error(self):
        measurements = probes(self.profile, " .,:-=+*#%@")
        self.assertLess(measurements["B2"]["gray_lightness_mae"],
                        measurements["baseline"]["gray_lightness_mae"])

    def test_experiments_keep_color_depth_and_seekable_frames(self):
        scene = Torus3D()
        frame = Framebuffer(80, 28)
        baseline = sample(scene, frame, 1.75, track_materials=True)
        depth = scene._renderer._depth.copy()
        baseline_bytes = to_ansi(frame)
        for mode in ("B1", "B2"):
            with self.subTest(mode=mode):
                install_tables(scene._renderer, self.profile, mode)
                variant = sample(scene, frame, 1.75, track_materials=True)
                np.testing.assert_array_equal(variant[0] != 32, baseline[0] != 32)
                for before, after in zip(baseline[1:], variant[1:]):
                    np.testing.assert_array_equal(before, after)
                np.testing.assert_array_equal(depth, scene._renderer._depth)
                output = to_ansi(frame)
                scene.render_at(frame, 0)
                scene.render_at(frame, 1.75)
                self.assertEqual(to_ansi(frame), output)
        install_tables(scene._renderer, None, "baseline")
        scene.render_at(frame, 1.75)
        self.assertEqual(to_ansi(frame), baseline_bytes)
