"""Regression checks for the isolated M8.1-C lighting comparisons."""

import unittest

try:
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest("The lighting experiment requires NumPy") from exc

from terminal_animation.animations.torus3d import Torus3D
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.renderer import encode_frame
from tools.m81_lighting_materials import (
    MATERIAL_TRIALS, capture_lighting, highlight_shoulder, material_tables, use_tables,
)


class LightingExperimentTests(unittest.TestCase):
    def test_shoulder_preserves_shadows_and_rgb_ratios(self):
        peaks = np.array([0., .5, .82, .821, .9, 1., 1.2, 1.6, 2.4])
        raw = peaks[:, None] * np.array([1., .52, .16])
        original = raw.copy()
        mapped = highlight_shoulder(raw)
        np.testing.assert_array_equal(raw, original)
        np.testing.assert_array_equal(mapped[:3], raw[:3])
        self.assertTrue(np.all(np.diff(mapped[:, 0]) > 0))
        self.assertTrue(np.all(mapped < 1))
        np.testing.assert_allclose(mapped[1:] / mapped[1:, :1], raw[1:] / raw[1:, :1])

    def test_torus_has_an_over_range_signal_and_preserves_depth(self):
        scene, frame = Torus3D(), Framebuffer(144, 44)
        renderer = scene._renderer
        raw, clipped, ids = capture_lighting(scene, frame, 1.75)
        depth, owners = renderer._depth.copy(), renderer._owners.copy()
        self.assertGreater(np.count_nonzero(raw > 1), 0)
        self.assertGreater(np.count_nonzero(clipped >= 1), 0)
        c2_input, shoulder, c2_ids = capture_lighting(scene, frame, 1.75, shoulder=True)
        np.testing.assert_array_equal(c2_input, raw)
        np.testing.assert_array_equal(c2_ids, ids)
        np.testing.assert_array_equal(renderer._depth, depth)
        np.testing.assert_array_equal(renderer._owners, owners)
        self.assertTrue(np.all(shoulder < 1))
        ansi = encode_frame(frame, "truecolor")
        capture_lighting(scene, frame, 3.5, shoulder=True)
        capture_lighting(scene, frame, 1.75, shoulder=True)
        self.assertEqual(encode_frame(frame, "truecolor"), ansi)

    def test_material_trial_keeps_the_palette_and_bounds_torus_light(self):
        scene, frame = Torus3D(), Framebuffer(144, 44)
        renderer = scene._renderer
        capture_lighting(scene, frame, 1.75)
        depth = renderer._depth.copy()
        glyphs = renderer._ramps.copy()
        use_tables(renderer, material_tables(renderer, MATERIAL_TRIALS["torus-3d"]))
        raw, result, _ = capture_lighting(scene, frame, 1.75)
        np.testing.assert_array_equal(renderer._ramps, glyphs)
        np.testing.assert_array_equal(renderer._depth, depth)
        np.testing.assert_array_equal(raw, result)
        self.assertLess(raw.max(), 1)
