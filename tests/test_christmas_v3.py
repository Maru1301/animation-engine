import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from terminal_animation.animations.christmas_ascii_text import AsciiGreeting, rotation_angle
from terminal_animation.animations.christmas_v3 import ChristmasSceneV3, EYE, FOV, TARGET
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.ascii import (
    AsciiPresenter, AsciiSamples, BACKGROUND, PINE_UP, TEXT_FACE,
    density_character, validate_ramp, write_ascii_capture,
)
from terminal_animation.graphics3d.frame import rgb
from terminal_animation.graphics3d.math3d import Camera3D, Mat3, Vec3


class AsciiRenderingTests(unittest.TestCase):
    def test_density_ramp_is_ordered_and_ascii_only(self):
        self.assertEqual([density_character(n, " .x#") for n in (0, .3, .6, 1)], list(" .x#"))
        self.assertEqual(density_character(-.1, " .x#"), " ")
        with self.assertRaises(ValueError):
            validate_ramp(" .\u2580")

    def test_same_projection_at_different_sampling_presets(self):
        scene_point = Vec3(1.5, 3.9, 2)
        cells = Camera3D(EYE, TARGET, 240, 80, FOV, pixel_aspect=2)
        samples = Camera3D(EYE, TARGET, 720, 480, FOV, pixel_aspect=1)
        a, b, c = cells.project(scene_point)
        x, y, z = samples.project(scene_point)
        self.assertAlmostEqual(a, x / 3)
        self.assertAlmostEqual(b, y / 6)
        self.assertAlmostEqual(c, z)

    def test_near_material_owns_cell_and_sparse_silhouette_survives(self):
        frame = AsciiSamples(2, 4)
        cells = Framebuffer(1, 1)
        for i in range(8):
            frame.opaque(i, 9, rgb(10, 120, 60), PINE_UP)
        frame.opaque(0, 4, rgb(255, 170, 40), TEXT_FACE)
        frame.opaque(0, 8, rgb(10, 140, 50), PINE_UP)
        AsciiPresenter().present(frame, cells, 2, 4)
        glyph, ink, background = cells.get(0, 0)
        self.assertNotEqual(glyph, " ")
        self.assertGreater(ink[0], ink[1])
        self.assertEqual(background, BACKGROUND)


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.camera = Camera3D(EYE, TARGET, 240, 80, FOV, pixel_aspect=2)

    def x(self, point):
        return self.camera.project(point)[0]

    def test_greeting_near_moves_left_and_far_moves_right(self):
        greeting = AsciiGreeting()
        _, offset, _ = greeting.letters[len(greeting.letters)//2]
        after = rotation_angle(0.15, 20, "left")
        for orbit, expected_sign in ((0.0, -1), (math.pi, 1)):
            p, _ = greeting.placement(offset, orbit)
            q, _ = greeting.placement(offset, orbit + after)
            self.assertGreater((self.x(q) - self.x(p)) * expected_sign, 0)
        front = [self.x(greeting.placement(offset, 0)[0]) for _, offset, _ in greeting.letters]
        self.assertEqual(front, sorted(front))
        self.assertEqual("".join(char for char, _, _ in greeting.letters), "MerryX'mas")

    def test_tree_rotation_is_independent_and_both_directions_project_correctly(self):
        branch = Vec3(0.40, 1.0, 1.0)
        other_side = Vec3(0.40, 1.0, -1.0)
        left = Mat3.yaw_pitch(rotation_angle(0.3, 6.4, "left"))
        right = Mat3.yaw_pitch(rotation_angle(0.3, 6.4, "right"))
        self.assertLess(self.x(left.apply(branch)), self.x(branch))
        self.assertGreater(self.x(left.apply(other_side)), self.x(other_side))
        self.assertGreater(self.x(right.apply(branch)), self.x(branch))
        self.assertGreater(abs(rotation_angle(0.3, 20, "left")), abs(rotation_angle(0.3, 6.4, "left")))

    def test_scene_capture_only_contains_ascii_visible_cells(self):
        scene = ChristmasSceneV3(quality="medium", adaptive=False)
        cells = Framebuffer(120, 40)
        scene.render_at(cells, 0)
        drawn = [cell for row in cells.rows() for cell in row if cell[0] != " "]
        self.assertTrue(drawn)
        self.assertTrue(all("!" <= cell[0] <= "~" and cell[2] == BACKGROUND for cell in drawn))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "frame.ans"
            write_ascii_capture(cells, path)
            self.assertIn(b"38;2;", path.read_bytes())
