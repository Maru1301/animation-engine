import unittest

try:
    import numpy as np
except ImportError:
    np = None

from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.math3d import Camera3D, Vec3
from terminal_animation.renderer import encode_frame

if np is not None:
    from terminal_animation.graphics3d.pointcloud import PointCloud
    from terminal_animation.graphics3d.points import PointLighting, PointMaterial, PointRenderer


def fixture_frame():
    """Two opaque surfaces overlap, with separate palette and light responses."""
    x, y = np.meshgrid(np.linspace(-2.6, 2.6, 180), np.linspace(-1.4, 1.4, 120))
    left = ((x + 0.62) / 1.43) ** 2 + (y / 1.16) ** 2
    right = ((x - 0.68) / 1.37) ** 2 + ((y - 0.08) / 1.04) ** 2
    data = []
    for i, (edge, center, z, ink) in enumerate(((left, -0.62, 0.0, (0.035, 0.34, 0.73)),
                                               (right, 0.68, 0.40, (0.84, 0.41, 0.056)))):
        inside = edge < 1
        height = 0.28 * (1 - edge[inside])
        xs, ys = x[inside], y[inside]
        positions = np.column_stack((xs, ys, z + height))
        normals = np.column_stack(((xs-center) * 1.2, ys * 1.4, np.ones(len(xs))))
        colors = np.broadcast_to(ink, positions.shape)
        material = np.full(len(xs), i)
        data.append((positions, normals, colors, material))
    p, n, c, ids = (np.concatenate(batches) for batches in zip(*data))
    cloud = PointCloud(p, n, c, ids)
    frame = Framebuffer(80, 26)
    camera = Camera3D(Vec3(0, 0, 7), Vec3(0, 0, 0), 80, 26, pixel_aspect=2)
    materials = (PointMaterial(".:-=+X"), PointMaterial(".:x*#@", specular=0.32))
    PointRenderer(materials).render(cloud, camera, frame)
    return frame


@unittest.skipIf(np is None, "NumPy is optional for existing scenes")
class PointCloudTests(unittest.TestCase):
    def test_data_is_contiguous_copied_and_read_only(self):
        values = np.arange(12, dtype=np.float64).reshape(2, 6)[:, ::2]
        cloud = PointCloud(values, [[0, 0, 2]] * 2, [[1, 0, 0]] * 2, [0, 1],
                           reveal_times=[0, 1], attributes={"phase": [0.25, 0.5]})
        values[:] = 8
        self.assertEqual(cloud.positions[0].tolist(), [0, 2, 4])
        self.assertEqual(cloud.normals[0].tolist(), [0, 0, 1])
        self.assertEqual(cloud.positions.dtype, np.float32)
        self.assertTrue(cloud.positions.flags.c_contiguous)
        with self.assertRaises(ValueError):
            cloud.attributes["phase"][0] = 0
        with self.assertRaises(ValueError):
            PointCloud([[0, 0, 0]], [[0, 0, 0]], [[1, 1, 1]], [0])

    def test_projection_matches_scalar_camera_in_a_tall_cell_viewport(self):
        camera = Camera3D(Vec3(2, 1, 8), Vec3(0, 0, 0), 100, 32, pixel_aspect=2)
        source = [[1, 1, 0], [-1, 0, 0], [3, 2, 9]]
        projected = camera.project_points(source)
        for point, computed in zip(source, projected):
            expected = camera.project(Vec3(*point))
            if expected is None:
                self.assertTrue(np.isnan(computed[:2]).all())
            else:
                np.testing.assert_allclose(computed, expected, atol=1e-5)
        square = Camera3D(camera.eye, camera.target, 100, 32)
        self.assertAlmostEqual(projected[0, 0] - 50,
                               2 * (square.project(Vec3(*source[0]))[0] - 50), places=4)

    def test_near_points_win_and_equal_depth_keeps_first_visible_point(self):
        cloud = PointCloud([[0, 0, 0], [0, 0, 1], [0, 0, 1], [0, 0, 4]],
                           [[0, 0, 1]] * 4, [[1, 1, 1]] * 4, [0, 1, 2, 3],
                           reveal_times=[0, 1, 1, 0])
        target = Framebuffer(10, 10)
        camera = Camera3D(Vec3(0, 0, 6), Vec3(0, 0, 0), 10, 10)
        renderer = PointRenderer([PointMaterial("a"), PointMaterial("b"), PointMaterial("c"),
                                  PointMaterial("d", opacity=0)])
        renderer.render(cloud, camera, target, seconds=1)
        self.assertEqual(target.get(5, 5)[0], "b")
        renderer.render(cloud, camera, target, seconds=0)
        self.assertEqual(target.get(5, 5)[0], "a")

    def test_fully_clipped_frame_clears_the_previous_depth_and_ink(self):
        target = Framebuffer(10, 10)
        camera = Camera3D(Vec3(0, 0, 6), Vec3(0, 0, 0), 10, 10)
        cloud = PointCloud([[0, 0, 0]], [[0, 0, 1]], [[1, 1, 1]], [0], reveal_times=[1])
        renderer = PointRenderer([PointMaterial("x")])
        renderer.render(cloud, camera, target, seconds=1)
        self.assertEqual(target.get(5, 5)[0], "x")
        renderer.render(cloud, camera, target, seconds=0)
        self.assertEqual(target.get(5, 5)[0], " ")
        self.assertTrue(np.isinf(renderer._depth).all())
        self.assertTrue(np.all(renderer._owners == len(cloud.positions)))

    def test_material_can_select_tangent_glyphs_and_scene_light(self):
        cloud = PointCloud([[0, 0, 0]], [[0, 0, 1]], [[1, 1, 1]], [0],
                           attributes={"tangent": [[0, 1, 0]]})
        target = Framebuffer(10, 10)
        camera = Camera3D(Vec3(0, 0, 6), Vec3(0, 0, 0), 10, 10)
        material = PointMaterial("x", directions="-\\|/", specular=0)
        lighting = PointLighting(ambient=(0, 0, 0), directional=(1, 0, 0), to_light=(0, 0, 1))
        PointRenderer([material], lighting=lighting).render(cloud, camera, target)
        self.assertEqual(target.get(5, 5)[:2], ("|", (255, 0, 0)))

    def test_fixture_is_repeatable_true_color_and_renders_both_materials(self):
        frame = fixture_frame()
        ink = {cell[0] for row in frame.rows() for cell in row}
        self.assertTrue(ink.intersection("=+X"))
        self.assertTrue(ink.intersection("*#@"))
        capture = encode_frame(frame, "truecolor")
        self.assertIn("38;2;", capture)
        self.assertTrue(capture.isascii())
        self.assertEqual(capture, encode_frame(fixture_frame(), "truecolor"))
