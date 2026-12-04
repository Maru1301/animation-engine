"""Regression checks for the isolated M8.1-A coverage candidate."""

import unittest

try:
    import numpy as np
    import PIL
except ImportError as exc:
    raise unittest.SkipTest("Coverage experiments require NumPy and Pillow") from exc

from terminal_animation.animations.torus3d import Torus3D
from terminal_animation.framebuffer import Framebuffer
from tools.m81_coverage import BASE, cloud, compare_depth, repeat_render, viewport_samples
from tools.m8_baseline import to_ansi


class CoverageExperimentTests(unittest.TestCase):
    def test_small_grids_keep_baseline_samples_and_output(self):
        for grid in ((80, 28), (144, 44)):
            with self.subTest(grid=grid):
                scene, frame = Torus3D(), Framebuffer(*grid)
                repeat_render(scene, frame, cloud(BASE), 1.75)
                baseline = to_ansi(frame)
                counts = viewport_samples(scene._camera)
                self.assertEqual(counts, BASE)
                self.assertIs(cloud(counts), cloud(BASE))
                repeat_render(scene, frame, cloud(counts), 1.75)
                self.assertEqual(to_ansi(frame), baseline)

    def test_high_resolution_preserves_bore_and_reduces_unowned_gaps(self):
        scene, frame = Torus3D(), Framebuffer(240, 80)
        for seconds, bore_open in ((0, True), (1.75, False), (3.5, True)):
            with self.subTest(seconds=seconds):
                baseline = repeat_render(scene, frame, cloud(BASE), seconds)
                counts = viewport_samples(scene._camera)
                self.assertEqual(counts, (288, 112))
                revised = repeat_render(scene, frame, cloud(counts), seconds)
                reference = repeat_render(scene, frame, cloud((768, 384)), seconds)
                before, _ = compare_depth(baseline, reference)
                after, _ = compare_depth(revised, reference)
                self.assertLessEqual(after["unowned_four_neighbor_gaps"],
                                     before["unowned_four_neighbor_gaps"] * .2)
                self.assertLessEqual(after["reference_boundary_missed"],
                                     before["reference_boundary_missed"])
                self.assertEqual(after["center_blank"], bore_open)
                self.assertLessEqual(after["outside_reference"], 2)
                self.assertEqual(after["deeper_than_reference_near_jump"], 0)
                np.testing.assert_array_equal(repeat_render(scene, frame, cloud(counts), seconds), revised)
