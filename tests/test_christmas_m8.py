"""Scene-level regression checks for the M8 Christmas composition."""

import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest("Christmas M8 requires NumPy") from exc

from terminal_animation.__main__ import main
from terminal_animation.animations.christmas_ascii_text import rotation_angle
from terminal_animation.animations.christmas_m4_geometry import BEVEL, FACE, SIDE
from terminal_animation.animations.christmas_m8 import (
    HERO_TIME, ChristmasSceneM8, framing, letter_layout, letter_pose, reading_offsets,
)
from terminal_animation.animations.christmas_m8_geometry import canopy_geometry
from terminal_animation.animations.christmas_text import GREETING
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.math3d import Vec3
from terminal_animation.graphics3d.pointcloud import PointCloud
from terminal_animation.renderer import encode_frame


class ChristmasM8Tests(unittest.TestCase):
    def test_seeded_canopy_has_valid_normals_and_progressive_reveal(self):
        canopy, decor, lamps = canopy_geometry(2705, "low")
        self.assertIs(canopy_geometry(2705, "low")[0], canopy)
        self.assertFalse(np.array_equal(canopy_geometry(2710, "low")[0].positions, canopy.positions))
        for cloud in (canopy, decor):
            self.assertTrue(np.isfinite(cloud.positions).all())
            np.testing.assert_allclose(np.linalg.norm(cloud.normals, axis=1), 1, atol=1e-6)
            self.assertGreater(len(np.unique(cloud.reveal_times)), 20)
        self.assertGreater(len(lamps), 20)
        early = canopy.positions[canopy.reveal_times <= .75]
        self.assertGreater(len(early), 0)
        self.assertLess(float(early[:, 1].max()), 1.85)

    def test_greeting_preserves_text_order_and_projected_motion(self):
        self.assertEqual(GREETING, "Merry X'mas")
        self.assertEqual("".join(char for char, _ in letter_layout()), "MerryX'mas")
        for grid in ((80, 28), (144, 44), (240, 80), (135, 120)):
            with self.subTest(grid=grid):
                camera, fit = framing(*grid)

                def column(offset, seconds):
                    orbit = rotation_angle(seconds - HERO_TIME, 20, "left")
                    position = letter_pose(offset, orbit, fit, 1).offset
                    return camera.project(Vec3(*position))[0]

                letters = [column(offset, HERO_TIME) for offset in reading_offsets(camera, fit)]
                self.assertTrue(all(a < b for a, b in zip(letters, letters[1:])))
                self.assertGreater(letters[0], 2)
                self.assertLess(letters[-1], grid[0] - 2)
                self.assertGreater(column(0, HERO_TIME - .2), column(0, HERO_TIME + .2))
                self.assertLess(column(0, HERO_TIME + 8.8), column(0, HERO_TIME + 9.2))

    def test_tree_depth_occludes_rear_greeting(self):
        scene = ChristmasSceneM8(quality="low", adaptive=False)
        frame = Framebuffer(144, 44)
        scene.render_at(frame, HERO_TIME + 9)
        source = scene._work
        text = np.isin(source.material_ids, (FACE, BEVEL, SIDE))
        tree_region = scene._regions["canopy"]
        tree_and_text = text.copy()
        tree_and_text[tree_region] = True
        renderer = scene._renderer

        def visible(mask):
            material_ids = source.material_ids[mask]
            cloud = PointCloud(source.positions[mask], source.normals[mask],
                               source.colors[mask], material_ids)
            renderer.render(cloud, scene._camera, frame)
            owners = renderer._owners[np.isfinite(renderer._depth)]
            return np.count_nonzero(np.isin(material_ids[owners], (FACE, BEVEL, SIDE)))

        isolated = visible(text)
        clipped = visible(tree_and_text)
        self.assertGreater(isolated, 20)
        self.assertLess(clipped, isolated * .65)

    def test_seek_resize_and_cli_capture(self):
        scene = ChristmasSceneM8(quality="low", adaptive=False)
        frame = Framebuffer(80, 28)
        scene.render_at(frame, HERO_TIME)
        ansi = encode_frame(frame, "truecolor")
        scene.render_at(Framebuffer(135, 120), 15.3)
        scene.render_at(frame, .75)
        scene.render_at(frame, HERO_TIME)
        self.assertEqual(ansi, encode_frame(frame, "truecolor"))
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "m8.ans"
            code = main(["--animation", "christmas-m8", "--quality", "low", "--capture",
                         str(path), "--columns", "80", "--rows", "28", "--time", str(HERO_TIME)])
            self.assertEqual(code, 0)
            self.assertIn(b"\x1b[38;2;", path.read_bytes())
