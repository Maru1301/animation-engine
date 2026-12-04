"""Scene-level checks for Rose M8 petal motion and presentation."""

import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest("Rose M8 requires NumPy") from exc

from terminal_animation.__main__ import main
from terminal_animation.animations.rose_geometry import EDGE, GOLD, GREETING
from terminal_animation.animations.rose_hybrid_tea import BLOOM_DURATION, HybridTeaWorkspace, hybrid_tea_rig
from terminal_animation.animations.rose_m8 import HERO_TIME, TITLE_START, RoseBouquetM8
from terminal_animation.animations.rose_m8_petals import TYPE_SIDE, PetalWorkspace, rose_rig
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.ascii import RAMP
from terminal_animation.graphics3d.deform import PointWorkspace, Transform
from terminal_animation.renderer import encode_frame
from tools.m85_petals import flower


class RoseM8Tests(unittest.TestCase):
    def test_hybrid_tea_cached_poses_follow_the_approved_surface(self):
        rig = hybrid_tea_rig("high", "scarlet", 517)
        workspace = HybridTeaWorkspace(len(rig.cloud.positions))
        work = PointWorkspace(rig.cloud)
        eye = np.array((0., 1.2, 4.5), dtype=np.float32)
        transform = Transform.from_pose()
        self.assertIs(rig, hybrid_tea_rig("high", "scarlet", 517))

        for progress in (0., .34, .54, .79, 1., .54):
            reference = flower("b", progress, 517)
            count = reference.petal_samples
            workspace.evaluate(rig, progress * BLOOM_DURATION, transform, work, slice(None), eye)
            error = np.linalg.norm(work.positions[:count] - reference.cloud.positions[:count], axis=1)
            self.assertLess(error.max(), .007)
            np.testing.assert_allclose(np.linalg.norm(work.normals, axis=1), 1, atol=2e-6)
            agreement = np.abs(np.sum(work.normals[:count] * reference.cloud.normals[:count], axis=1))
            self.assertGreater(np.percentile(agreement, 1), .995)

    def test_seeded_petal_layers_unfold_independently_with_unit_normals(self):
        rig = rose_rig("low", "scarlet", 517)
        self.assertIs(rig, rose_rig("low", "scarlet", 517))
        other = rose_rig("low", "scarlet", 518)
        self.assertFalse(np.array_equal(rig.cloud.positions, other.cloud.positions))
        self.assertEqual(len(rig.initial), len(rig.cloud.positions))
        self.assertEqual(len(np.unique(rig.delay)), 18)
        workspace = PointWorkspace(rig.cloud)
        deform = PetalWorkspace(len(rig.delay))
        pose = Transform.from_pose()
        deform.evaluate(rig, 0, pose, workspace, slice(None))
        closed = workspace.positions.copy()
        deform.evaluate(rig, .55, pose, workspace, slice(None))
        movement = np.linalg.norm(workspace.positions - closed, axis=1)
        self.assertGreater(np.count_nonzero(movement > .005), 0)
        self.assertGreater(np.count_nonzero(movement == 0), 0)
        for t in (.9, 1.7, 2.5, 3.99, 4.01):
            deform.evaluate(rig, t, pose, workspace, slice(None))
            self.assertTrue(np.isfinite(workspace.positions).all())
            np.testing.assert_allclose(np.linalg.norm(workspace.normals, axis=1), 1, atol=2e-6)
        self.assertGreater(np.max(np.linalg.norm(workspace.positions - closed, axis=1)), .4)

    def test_five_heads_resolve_through_shared_depth(self):
        scene = RoseBouquetM8()
        frame = Framebuffer(144, 44)
        scene.render_at(frame, HERO_TIME)
        work, renderer, camera = scene._work, scene._renderer, scene._camera
        projected = camera.project_points(work.positions)
        owned = renderer._owners[np.isfinite(renderer._depth)]
        for head in range(5):
            region = scene._regions[head]
            self.assertGreater(np.count_nonzero((owned >= region.start) & (owned < region.stop)), 20)
        x, y, depth = projected.T
        valid = (np.isfinite(x) & np.isfinite(y) & (0 <= x) & (x < camera.width)
                 & (0 <= y) & (y < camera.height) & (work.reveal_times <= HERO_TIME))
        candidates = y[valid].astype(int) * camera.width + x[valid].astype(int)
        expected = np.full(frame.width * frame.height, np.inf, dtype=np.float32)
        np.minimum.at(expected, candidates, depth[valid])
        np.testing.assert_array_equal(renderer._depth, expected)

    def test_title_appearance_and_seek_are_deterministic(self):
        self.assertEqual(GREETING, "FOR YOU")
        scene = RoseBouquetM8(quality="low")
        frame = Framebuffer(144, 44)
        title = scene._regions["title"]
        self.assertEqual(set(scene._work.material_ids[title]), {GOLD, EDGE, TYPE_SIDE})
        self.assertGreater(np.ptp(scene._work.source.positions[title, 2]), .10)
        scene.render_at(frame, TITLE_START - .03)
        self.assertTrue(np.all(scene._work.positions[title, 2] == 30))
        scene.render_at(frame, TITLE_START + .24)
        faded = float(scene._work.colors[title].mean())
        scene.render_at(frame, HERO_TIME)
        self.assertLess(faded, .20 * float(scene._work.colors[title].mean()))
        original = encode_frame(frame, "truecolor")
        scene.render_at(Framebuffer(135, 120), 2.95)
        scene.render_at(frame, 11.2)
        scene.render_at(frame, HERO_TIME)
        self.assertEqual(original, encode_frame(frame, "truecolor"))

    def test_portrait_title_has_visible_sides_and_canvas_margin(self):
        scene = RoseBouquetM8(quality="medium")
        title = scene._regions["title"]
        frame = Framebuffer(154, 137)
        for seconds in (6.12, HERO_TIME, 17.95):
            with self.subTest(seconds=seconds):
                scene.render_at(frame, seconds)
                x, y, _ = scene._camera.project_points(scene._work.positions[title]).T
                self.assertGreater(x.min(), 1)
                self.assertLess(x.max(), frame.width - 1)
                self.assertGreater(y.min(), 1)
                self.assertLess(y.max(), frame.height - 1)
                renderer = scene._renderer
                owners = renderer._owners[np.isfinite(renderer._depth)]
                self.assertGreater(np.count_nonzero(scene._work.material_ids[owners] == TYPE_SIDE), 10)

    def test_cli_saves_truecolor_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "rose.ans"
            override = Path(directory) / "override.ans"
            options = ["--animation", "rose-bouquet-m8", "--quality", "low",
                       "--columns", "80", "--rows", "28", "--time", "7.65"]
            self.assertEqual(main([*options, "--capture", str(output)]), 0)
            self.assertIn(b"\x1b[38;2;", output.read_bytes())
            self.assertEqual(main([*options, "--capture", str(override), "--ramp", RAMP]), 0)
            self.assertNotEqual(output.read_bytes(), override.read_bytes())
