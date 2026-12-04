import math
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

from terminal_animation.__main__ import main
from terminal_animation.animations.torus3d import Torus3D
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.renderer import encode_frame

if np is not None:
    from terminal_animation.graphics3d.extrude import extrude_strokes
    from terminal_animation.graphics3d.geometry import (
        cone, cylinder, disk, merge_point_clouds, sample_curve, sample_surface, sphere, torus,
    )
    from terminal_animation.graphics3d.math3d import Camera3D, Mat3, Vec3
    from terminal_animation.graphics3d.pointcloud import PointCloud
    from terminal_animation.graphics3d.points import PointLighting, PointMaterial, PointRenderer


@unittest.skipIf(np is None, "NumPy powers the parametric geometry module")
class ParametricGeometryTests(unittest.TestCase):
    def test_custom_surface_and_curve_have_normals_and_tangents(self):
        def plane(u, v):
            return np.stack((u, v, u * 0), axis=-1)

        surface = sample_surface(plane, (0, 1), (0, 2), (4, 3))
        np.testing.assert_allclose(surface.normals, np.tile((0, 0, 1), (12, 1)))

        def circle(t):
            return np.stack((np.cos(t), np.sin(t), t * 0), axis=-1)

        curve = sample_curve(circle, (0, math.tau), 12, periodic=True)
        np.testing.assert_allclose(curve.attributes["tangent"][0], [0, 1, 0], atol=1e-6)
        self.assertEqual(len(np.unique(curve.positions, axis=0)), 12)
        self.assertEqual(len(merge_point_clouds().positions), 0)
        timed = PointCloud(surface.positions[:1], surface.normals[:1], surface.colors[:1],
                           [1], reveal_times=[2])
        merged = merge_point_clouds(curve, timed)
        self.assertEqual(merged.reveal_times[-1], 2)
        self.assertEqual(merged.material_ids[-1], 1)
        np.testing.assert_array_equal(merged.attributes["tangent"][-1], [0, 0, 0])

    def test_torus_normals_are_outward_and_both_periodic_seams_are_unique(self):
        cloud = torus(1.5, 0.5, (24, 12))
        self.assertEqual(len(cloud.positions), 288)
        self.assertEqual(len(np.unique(cloud.positions, axis=0)), 288)
        path = cloud.positions.copy()
        path[:, 1] = 0
        path *= 1.5 / np.linalg.norm(path, axis=1)[:, None]
        np.testing.assert_allclose(cloud.positions - path, cloud.normals * 0.5, atol=5e-7)
        with self.assertRaises(ValueError):
            torus(0.5, 0.5)

    def test_revolved_primitives_have_correct_caps_and_unique_poles(self):
        ball = sphere(2, (16, 9))
        self.assertEqual(len(ball.positions), 16 * 7 + 2)
        self.assertEqual(np.count_nonzero(ball.positions[:, 1] == 2), 1)
        flat = disk(2, (16, 5), y=3, upward=False)
        self.assertEqual(len(flat.positions), 16 * 4 + 1)
        self.assertTrue(np.all(flat.positions[:, 1] == 3))
        self.assertTrue(np.all(flat.normals[:, 1] == -1))
        tube = cylinder(2, 4, (16, 6))
        self.assertTrue(np.any((tube.positions[:, 1] == 2) & (tube.normals[:, 1] == 1)))
        self.assertTrue(np.any((tube.positions[:, 1] == -2) & (tube.normals[:, 1] == -1)))
        taper = cone(2, 4, (16, 6))
        self.assertEqual(np.count_nonzero(taper.positions[:, 1] == 2), 1)
        self.assertTrue(np.any(taper.normals[:, 1] == -1))

    def test_extrusion_samples_exposed_sides_and_opposing_faces(self):
        cloud = extrude_strokes([[(0, 0), (1, 0)], [(0.5, -0.5), (0.5, 0.5)]],
                                width=0.2, depth=0.4, spacing=0.05, side_material_id=1)
        faces, sides = cloud.material_ids == 0, cloud.material_ids == 1
        self.assertTrue(np.any(faces) and np.any(sides))
        np.testing.assert_allclose(cloud.positions[faces, 2], 0.2 * cloud.normals[faces, 2])
        self.assertTrue(np.all(cloud.normals[sides, 2] == 0))
        self.assertFalse(np.any(np.linalg.norm(cloud.positions[sides, :2] - [0.5, 0], axis=1) < 0.1))

    def test_torus_front_samples_occlude_rear_samples(self):
        ring = torus(samples=(96, 48))
        near = ring.positions[:, 1] > 0.03
        far = ring.positions[:, 1] < -0.03
        self.assertTrue(near.any() and far.any())

        def select(mask, material):
            return PointCloud(ring.positions[mask], ring.normals[mask], ring.colors[mask],
                              np.full(mask.sum(), material))

        rear, front = select(far, 0), select(near, 1)
        frame = Framebuffer(80, 24)
        camera = Camera3D(Vec3(0, 0, 7), Vec3(0, 0, 0), 80, 24, pixel_aspect=2)
        light = PointLighting(ambient=(1, 1, 1), directional=(0, 0, 0))
        renderer = PointRenderer([PointMaterial("r"), PointMaterial("f")], lighting=light)
        pose = Mat3.yaw_pitch(0, math.pi / 2)
        renderer.render(rear, camera, frame, rotation=pose)
        rear_cells = {i for i, cell in enumerate(c for row in frame.rows() for c in row)
                      if cell[0] == "r"}
        renderer.render(front, camera, frame, rotation=pose)
        front_cells = {i for i, cell in enumerate(c for row in frame.rows() for c in row)
                       if cell[0] == "f"}
        overlap = rear_cells & front_cells
        self.assertGreater(len(overlap), 20)
        renderer.render(merge_point_clouds(rear, front), camera, frame, rotation=pose)
        result = [c[0] for row in frame.rows() for c in row]
        self.assertTrue(all(result[i] == "f" for i in overlap))

    def test_torus_captures_are_seekable_have_a_hole_and_change_angle(self):
        scene, frame = Torus3D(), Framebuffer(80, 24)
        scene.render_at(frame, 0)
        front = encode_frame(frame, "truecolor")
        self.assertEqual(frame.get(40, 12)[0], " ")
        self.assertTrue(any(cell[0] != " " for row in frame.rows() for cell in row))
        scene.render_at(frame, 3.5)
        self.assertNotEqual(front, encode_frame(frame, "truecolor"))
        scene.render_at(frame, 0)
        self.assertEqual(front, encode_frame(frame, "truecolor"))

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "torus.txt"
            self.assertEqual(main(["torus-3d", "--capture", str(path), "--columns", "80", "--rows", "24"]), 0)
            rows = path.read_text().splitlines()
            self.assertEqual(len(rows), 24)
            self.assertTrue(all(len(row) == 80 for row in rows))


class TorusCLITests(unittest.TestCase):
    def test_missing_numpy_gives_a_clear_cli_error(self):
        error = StringIO()
        with patch("terminal_animation.__main__.np", None), redirect_stderr(error):
            self.assertEqual(main(["torus-3d"]), 1)
        self.assertIn("requires NumPy", error.getvalue())
