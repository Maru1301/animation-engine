import unittest

import numpy as np

from ascii_engine.camera import camera_basis, project_grid, transform_relative_to_eye, transform_with_eye_offset


class SpatialTests(unittest.TestCase):
    def assert_exact(self, actual, expected):
        self.assertEqual((actual.dtype, actual.shape, actual.tobytes()),
                         (expected.dtype, expected.shape, expected.tobytes()))

    def test_basis_row_order_up_and_handedness(self):
        up = [0, 1.0, 0]
        eye = np.array([0.0, 0.0, 5.0])
        basis = camera_basis(eye, np.zeros(3), up, 1e-12)
        np.testing.assert_array_equal(basis, np.diag([1.0, 1.0, -1.0]))
        np.testing.assert_array_equal(np.cross(basis[0], basis[2]), basis[1])
        self.assertEqual(np.linalg.det(basis), -1)
        turned = camera_basis(np.array([5.0, 0.0, 0.0]), np.zeros(3), up, 1e-9)
        np.testing.assert_array_equal(turned, [[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])

    def test_basis_keeps_authored_norm_floor_and_float64_conversion(self):
        eye = np.array([0.0, 1e-10, 0.0], dtype=np.float32)
        target = np.array([0.0, 0.0, -1e-10], dtype=np.float32)
        for epsilon in (1e-9, 1e-12):
            forward = (target - eye).astype(float)
            forward = forward / max(np.linalg.norm(forward), epsilon)
            right = np.cross(forward, [0, 1.0, 0])
            right = right / max(np.linalg.norm(right), epsilon)
            expected = np.stack([right, np.cross(right, forward), forward])
            self.assert_exact(camera_basis(eye, target, [0, 1.0, 0], epsilon), expected)

    def test_transforms_retain_each_operation_order_and_array_layout(self):
        for dtype in (np.float32, np.float64):
            eye = np.array([1e6, -1234.5, 36.0], dtype=dtype)
            basis = np.array([[0.8, 0., -0.6], [0., 1., 0.], [-0.6, 0., -0.8]], dtype=dtype)
            points = (eye + np.arange(72, dtype=dtype).reshape(12, 2, 3) * 0.0008)[::2]
            eye_camera = basis @ eye
            for subset in (points, points[:0], points[0, 0]):
                self.assert_exact(transform_with_eye_offset(subset, basis, eye_camera),
                                  subset @ basis.T - eye_camera)
                self.assert_exact(transform_relative_to_eye(subset, eye, basis), (subset - eye) @ basis.T)
            self.assertNotEqual(transform_with_eye_offset(points, basis, eye_camera).tobytes(),
                                transform_relative_to_eye(points, eye, basis).tobytes())

    def test_projection_keeps_real_depth_and_native_aspect_across_floors(self):
        for dtype in (np.float32, np.float64):
            for near in (0.2, 1e-3):
                floor = dtype(near)
                depths = np.array([dtype(-0.), -4, np.nextafter(dtype(0), dtype(1)),
                                   np.nextafter(floor, dtype(0)), floor, np.nextafter(floor, dtype(1)), 2], dtype)
                points = np.stack([np.ones_like(depths) * .1, np.ones_like(depths) * -.09, depths], axis=-1)
                for cols, rows, center in ((113, 103, 0.5), (114, 102, 0.39)):
                    aspect = cols * 7 / (rows * 10)
                    sx, sy, z = project_grid(points, cols, rows, aspect, 4.3,
                                             vertical_center=center, depth_floor=near)
                    divisor = np.maximum(points[:, 2], near)
                    self.assert_exact(sx, (0.5 + points[:, 0] / divisor * 4.3 * 0.5) * cols)
                    self.assert_exact(sy, (center - points[:, 1] / divisor * 4.3 * 0.5 * aspect) * rows)
                    self.assert_exact(z, depths)
                    self.assertTrue(np.signbit(z[0]))
                    self.assertTrue(np.shares_memory(points, z))
                for array in project_grid(points[:0], 113, 103, 0.79, 4.3,
                                          vertical_center=.5, depth_floor=near):
                    self.assertEqual((array.shape, array.dtype), ((0,), np.dtype(dtype)))

    def test_projection_leaves_camera_center_edges_and_rounding_to_callers(self):
        cols, rows, aspect = 8, 12, 0.5
        points = np.array([[0., 0., 1.], [-1., 0., 1.], [1., 0., 1.],
                           [0., 2., 1.], [0., -2., 1.], [-1.125, 0., 1.],
                           [np.nextafter(-1.0, 0.0), 0., 1.], [0., 0., -.25]])
        sx, sy, z = project_grid(points, cols, rows, aspect, 1., vertical_center=.5, depth_floor=.2)
        np.testing.assert_array_equal((sx[0], sy[0]), (4, 6))
        np.testing.assert_array_equal((sx[1], sx[2], sy[3], sy[4]), (0, cols, 0, rows))
        np.testing.assert_array_equal(sx.astype(int)[5:7], [0, 0])
        np.testing.assert_array_equal(np.floor(sx).astype(int)[5:7], [-1, 0])
        mask = (z > .2) & (sx >= 0) & (sx < cols) & (sy >= 0) & (sy < rows)
        np.testing.assert_array_equal(mask, [True, True, False, True, False, False, True, False])


if __name__ == "__main__":
    unittest.main()
