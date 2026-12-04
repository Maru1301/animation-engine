import unittest

import numpy as np

from experiments.v2.botany import PETAL, petals
from experiments.v2.rose import LANDSCAPE, TREATMENTS, Rose


class RoseTests(unittest.TestCase):
    def test_petal_surfaces_open_outwards_with_finite_normals(self):
        closed, _, *_ = petals(72, 0)
        opened, normal, pigment, rim, owners, material = petals(72, 24)
        self.assertEqual(closed.shape, opened.shape)
        self.assertGreater(np.max(np.hypot(*opened[:, :2].T)), 2*np.max(np.hypot(*closed[:, :2].T)))
        self.assertTrue(np.isfinite(opened).all() and np.isfinite(normal).all())
        np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1, atol=1e-5)
        self.assertEqual(len(np.unique(owners)), 23)
        self.assertTrue(np.all(material == PETAL))
        self.assertTrue(np.all((pigment >= 0) & (pigment <= 1)))
        self.assertTrue(np.all((rim >= 0) & (rim <= 1)))

    def test_depth_ties_are_stable_and_subcell_coverage_is_independent(self):
        closest = Rose("velvet", (350, 616))
        covered = Rose("gilded", (350, 616))
        x = np.array((3.17, 3.67, 3.20, 3.64, 3.14))
        y = np.array((4.19, 4.28, 4.80, 4.82, 4.18))
        depth = np.array((8., 8.4, 8.5, 8.6, 8.))
        points, parts = np.arange(5), np.array((0, 1, 1, 1, 2))
        cell = 4*closest.cols + 3
        self.assertEqual(closest.visibility(x, y, depth, points, parts)[0][cell], 0)
        self.assertEqual(covered.visibility(x, y, depth, points, parts)[0][cell], 1)

    def test_reveal_and_falling_petals_use_absolute_time(self):
        rose = Rose("velvet", (350, 616))
        intro = rose.botany.evaluate(.25)
        bloom = rose.botany.evaluate(5.85)
        falling = rose.botany.evaluate(12.42)
        self.assertFalse(np.any(intro[-1] == PETAL))
        self.assertTrue(np.any(bloom[-1] == PETAL))
        self.assertTrue(np.any(falling[-2] >= 910))
        first = rose.image(12.42).tobytes()
        rose.image(.30)
        rose.image(18.)
        self.assertEqual(first, rose.image(12.42).tobytes())

    def test_all_treatments_have_visible_geometry_and_printable_ink(self):
        for name in TREATMENTS:
            with self.subTest(name=name):
                rose = Rose(name, (350, 616))
                glyph, color, emission, owners = rose.raster(rose.botany.evaluate(12.), 12.)
                rose.adorn(glyph,color,emission,owners,12.)
                self.assertGreater(np.count_nonzero(owners >= 0), 500)
                self.assertTrue(np.all((glyph == 0) | ((glyph >= 32) & (glyph < 127))))
                self.assertTrue(np.isfinite(emission).all())
                self.assertEqual(color.dtype, np.uint8)

    def test_landscape_produces_expected_canvas(self):
        self.assertEqual(Rose("velvet", LANDSCAPE).image(12.42).size, LANDSCAPE)


if __name__ == "__main__":
    unittest.main()
