import unittest
from dataclasses import replace

from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.math3d import Camera3D, Vec3

try:
    import numpy as np

    from terminal_animation.animations.sparkle_effects import (
        GOLD, Burst, LightTrail, SparkleField, Timing, Twinkle, envelope, helix, sparkle_materials,
    )
    from terminal_animation.graphics3d.deform import assemble_point_groups
    from terminal_animation.graphics3d.pointcloud import PointCloud
    from terminal_animation.graphics3d.points import PointLighting, PointMaterial, PointRenderer
except ImportError:
    np = None


@unittest.skipIf(np is None, "NumPy is required for point effects")
class SparkleEffectsTests(unittest.TestCase):
    def setUp(self):
        self.camera = Camera3D(Vec3(0, 0, 5), Vec3(0, 0, 0), 32, 20)
        self.timing = Timing(1., 2., 4.)
        self.star = Twinkle((0., 0., 0.), self.timing, GOLD, 1.2, 1.3, 1., 0.)

    def test_smooth_bounded_envelope_and_repeating_timing(self):
        times = np.linspace(-1., 3., 301)
        values = np.asarray([envelope(age, 2.) for age in times])
        self.assertTrue(np.all((0 <= values) & (values <= 1)))
        self.assertEqual([envelope(t, 2.) for t in (-1., 0., 1., 2., 3.)], [0., 0., 1., 0., 0.])
        self.assertLess(envelope(.001, 2.), .00001)
        self.assertAlmostEqual(envelope(.33, 2.), envelope(1.67, 2.))
        self.assertLess(self.timing.age(.9), 0)
        self.assertEqual(self.timing.age(6.), 1.)

    def test_seeded_burst_has_bounded_lifetimes_and_directed_motion(self):
        burst = Burst((1., 2., 3.), (1., 0., 0.), .48, (.4, 1.6), (.6, 1.3),
                      3., 6., 12, (GOLD,), 1.)
        first = burst.emit(np.random.default_rng(8))
        self.assertEqual(first, burst.emit(np.random.default_rng(8)))
        self.assertNotEqual(first, burst.emit(np.random.default_rng(81)))
        for mote in first:
            self.assertTrue(3. <= mote.timing.start <= 3.23)
            self.assertGreater(mote.velocity[0], 0)
            self.assertIsNone(mote.state(mote.timing.start))
            self.assertIsNone(mote.state(mote.timing.start + mote.timing.life + .01))
            self.assertGreater(mote.state(mote.timing.start + mote.timing.life / 2)[1], 0)

    def test_slots_reset_across_backward_seeks_and_cross_opens_at_peak(self):
        field = SparkleField((self.star,), trails=(LightTrail(helix(1., 0., 1., 0., 1.),
                                                             self.timing, GOLD, .75),))
        work, groups = assemble_point_groups((("effects", field.cloud(0)),))
        work.colors = work.colors.copy()
        region = groups["effects"]
        field.write(work, region, 2., self.camera)
        positions, colors = work.positions.copy(), work.colors.copy()
        self.assertTrue(np.all(np.linalg.norm(colors[:5], axis=1) > 0))
        behind = np.array((self.camera.eye.x, self.camera.eye.y, self.camera.eye.z + 1.))
        for seconds in (0., 1., 3.25, 5.):
            field.write(work, region, seconds, self.camera)
            self.assertEqual(field.active_samples, 0)
            np.testing.assert_array_equal(work.positions, np.tile(behind, (field.count, 1)))
        field.write(work, region, 2., self.camera)
        np.testing.assert_array_equal(work.positions, positions)
        np.testing.assert_array_equal(work.colors, colors)
        self.assertGreater(np.linalg.norm(colors[5]), np.linalg.norm(colors[-1]))

    def test_depth_and_graphical_backend_use_same_ascii_glint(self):
        from terminal_animation.renderer import encode_frame

        solid = PointCloud([(0., 0., 1.)], [(0., 0., 1.)], [(1., 0., 0.)], [0])
        field = SparkleField((self.star,))
        work, regions = assemble_point_groups((("solid", solid), ("effects", field.cloud(1))))
        work.colors = work.colors.copy()
        renderer = PointRenderer((PointMaterial("X"), *sparkle_materials()),
                                 lighting=PointLighting(ambient=(.8, .8, .8)))
        frame = Framebuffer(32, 20)
        field.write(work, regions["effects"], 2., self.camera)
        renderer.render(work, self.camera, frame)
        self.assertEqual(frame.get(16, 10)[0], "X")
        work.positions[regions["solid"], 2] = -1.
        renderer.render(work, self.camera, frame)
        self.assertIn(frame.get(16, 10)[0], "+*")
        ansi = encode_frame(frame, "truecolor", clear_screen=True)
        self.assertTrue(ansi.isascii())
        self.assertIn("|", ansi)
        try:
            from terminal_animation.glyph_image import GlyphImage
            painter = GlyphImage(12)
        except RuntimeError:
            self.skipTest("Pillow unavailable")
        size = frame.width * painter.cell_width, frame.height * painter.cell_height
        image = painter.render(frame, size)
        self.assertEqual(size, image.size)
        self.assertGreater(len(image.getcolors(256) or range(256)), 2)

    def test_extended_arms_have_finite_lifetime_and_never_overwrite_front_surface(self):
        solid = PointCloud([(0., 0., 1.)], [(0., 0., 1.)], [(1., 0., 0.)], [0])
        field = SparkleField((replace(self.star, extended=True, size=2.7), self.star))
        work, regions = assemble_point_groups((("solid", solid), ("effects", field.cloud(1))))
        work.colors = work.colors.copy()
        renderer = PointRenderer((PointMaterial("X"), *sparkle_materials()),
                                 lighting=PointLighting(ambient=(.8, .8, .8)))
        frame = Framebuffer(32, 20)
        self.assertEqual(field.star_slots, (0, 9))
        for seconds in (2., 1., 2.):
            field.write(work, regions["effects"], seconds, self.camera)
            renderer.render(work, self.camera, frame)
            self.assertEqual(frame.get(16, 10)[0], "X")
            if seconds == 2.:
                self.assertEqual(field.active_samples, 14)
                self.assertIn("-", {cell[0] for row in frame.rows() for cell in row})
            else:
                self.assertEqual(field.active_samples, 0)


if __name__ == "__main__":
    unittest.main()
