import math
import unittest

from terminal_animation.framebuffer import Framebuffer
from terminal_animation.animations.m3_demo import TimelineDemo

try:
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from terminal_animation.graphics3d.deform import PointWorkspace, Transform, orbit_y, radial_bend
    from terminal_animation.graphics3d.math3d import Mat3
    from terminal_animation.graphics3d.pointcloud import PointCloud


@unittest.skipIf(np is None, "NumPy powers the point workspace")
class DeformationTests(unittest.TestCase):
    @staticmethod
    def point():
        return PointCloud([[1, 1, 1]], [[1, 1, 0]], [[0.2, 0.4, 0.6]], [0],
                          reveal_times=[0.2], attributes={"tangent": [[1, -1, 0]], "weight": [7]})

    def test_hierarchy_pivot_and_normal_transform(self):
        cloud = self.point()
        parent = Transform.from_pose(translation=(2, 0, 0), rotation=Mat3.yaw_pitch(math.pi / 2))
        child = Transform.from_pose(pivot=(1, 0, 0), scale=(2, 3, 1))
        result = PointWorkspace(cloud).evaluate(0, transform=parent @ child)
        np.testing.assert_allclose(result.positions, [[3, 3, -1]])
        np.testing.assert_allclose(result.normals, [[0, 2 / math.sqrt(13), -3 / math.sqrt(13)]], atol=1e-6)
        np.testing.assert_allclose(result.attributes["tangent"], [[0, -3, -2]], atol=1e-6)
        self.assertIs(result.reveal_times, cloud.reveal_times)
        self.assertIs(result.attributes["weight"], cloud.attributes["weight"])
        np.testing.assert_allclose(orbit_y(math.pi / 2, 2, center=(3, 0, 4)).offset, [3, 0, 2])

    def test_warp_uses_local_jacobian_and_reuses_arrays(self):
        cloud = self.point()
        work = PointWorkspace(cloud)
        position, normal, tangent = work.positions, work.normals, work.attributes["tangent"]

        def warp(points, time):
            moved = points.copy()
            moved[:, 1] += time * points[:, 0]**2
            jacobian = np.broadcast_to(np.eye(3), (len(points), 3, 3)).copy()
            jacobian[:, 1, 0] = 2 * time * points[:, 0]
            return moved, jacobian

        for t in (2, 1, 2):
            work.evaluate(t, warp=warp)
            np.testing.assert_allclose(work.positions, [[1, 1 + t, 1]])
            np.testing.assert_allclose(work.attributes["tangent"], [[1, 2 * t - 1, 0]])
            np.testing.assert_allclose(np.sum(work.normals * tangent, axis=1), [0], atol=1e-6)
        self.assertIs(position, work.positions)
        self.assertIs(normal, work.normals)
        self.assertIs(tangent, work.attributes["tangent"])
        work.evaluate(0)
        np.testing.assert_array_equal(work.positions, cloud.positions)
        np.testing.assert_array_equal(work.normals, cloud.normals)

    def test_warp_and_pose_compose_and_validate(self):
        source = self.point()
        work = PointWorkspace(source)
        matrix = np.diag([2, 3, 4])
        affine = Transform.from_pose(translation=(0, 1, 0), scale=2)
        work.evaluate(0, warp=lambda p, t: (p @ matrix, matrix), transform=affine)
        np.testing.assert_array_equal(work.positions, [[4, 7, 8]])
        np.testing.assert_allclose(work.normals, [[3 / math.sqrt(13), 2 / math.sqrt(13), 0]])
        with self.assertRaises(ValueError):
            Transform.from_pose(scale=0)
        with self.assertRaises(ValueError):
            work.evaluate(0, warp=lambda p, t: (p, np.zeros((3, 3))))
        with self.assertRaises(ValueError):
            work.evaluate(0, warp=lambda p, t: (p[:0], np.eye(3)))
        with self.assertRaises(ValueError):
            work.evaluate(-1)

    def test_batched_warp_handles_reflection_and_ill_conditioned_jacobians(self):
        source = self.point()
        work = PointWorkspace(source)
        for derivative in (
            np.array([[-2, .25, .8], [.4, 3, .5], [-.2, .15, 1.7]]),
            np.diag([1e-11, 1, 2]),
        ):
            def warp(positions, _time):
                return positions @ derivative.T, derivative[None, :, :]

            work.evaluate(0, warp=warp)
            expected = np.linalg.solve(derivative.T, source.normals[0])
            expected /= np.linalg.norm(expected)
            np.testing.assert_allclose(work.normals[0], expected, atol=1e-6)

        with self.assertRaises(ValueError):
            work.evaluate(0, warp=lambda p, t: (p, np.zeros((1, 3, 3))))

    def test_closed_form_radial_bend_matches_jacobian_path(self):
        source = self.point()
        direct, generic = PointWorkspace(source), PointWorkspace(source)
        radial, vertical, lift = .64, 1.12, .42
        pose = Transform.from_pose(rotation=Mat3.yaw_pitch(.4, .2), scale=(1.2, .9, 1))
        direct.evaluate_radial_bend(radial, vertical, lift, transform=pose)
        generic.evaluate(0, warp=lambda p, _: radial_bend(p, radial, vertical, lift), transform=pose)
        np.testing.assert_allclose(direct.positions, generic.positions, atol=1e-6)
        np.testing.assert_allclose(direct.normals, generic.normals, atol=1e-6)
        np.testing.assert_allclose(direct.attributes["tangent"], generic.attributes["tangent"], atol=1e-6)
        with self.assertRaises(ValueError):
            direct.evaluate_radial_bend(0, vertical, lift)

    def test_shared_timeline_drives_repeatable_growth_and_bloom_frames(self):
        growth, bloom = TimelineDemo("growth"), TimelineDemo("bloom")
        self.assertIs(growth.player.timeline, bloom.player.timeline)
        frame = Framebuffer(64, 24)

        def pixels():
            return tuple(tuple(row) for row in frame.rows())

        def ink(image):
            return sum(cell[0] != " " for row in image for cell in row)

        for demo in (growth, bloom):
            demo.draw(frame, 0.75)
            early = pixels()
            demo.render_at(frame, 0.75)
            self.assertEqual(early, pixels())
            demo.draw(frame, 1.25)
            demo.draw(frame, 1.5)
            late = pixels()
            self.assertGreater(ink(early), 5)
            self.assertGreater(ink(late), 2 * ink(early))
            self.assertTrue(demo.player.timeline.reached("open", demo.player.seconds))
            demo.render_at(frame, 4.75)
            self.assertEqual(early, pixels())
            demo.render_at(frame, 3.5)
            self.assertEqual(late, pixels())
            demo.draw(frame, 0.5)
            self.assertFalse(demo.player.timeline.reached("open", demo.player.seconds))
