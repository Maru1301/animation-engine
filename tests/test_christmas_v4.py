import math
import unittest
from unittest.mock import patch

from terminal_animation.__main__ import main
from terminal_animation.animations.christmas_ascii_text import rotation_angle
from terminal_animation.animations.christmas_v3 import EYE, FOV, TARGET
from terminal_animation.animations.christmas_v4 import ChristmasSceneV4, ForegroundGreeting
from terminal_animation.graphics3d.math3d import Camera3D


class ChristmasV4Tests(unittest.TestCase):
    def test_front_letter_bounds_are_separated_and_fit_review_viewports(self):
        greeting = ForegroundGreeting()
        self.assertEqual("".join(glyph for glyph, _, _ in greeting.letters), "MerryX'mas")
        for columns, rows in ((144, 44), (240, 80)):
            camera = Camera3D(EYE, TARGET, columns, rows, FOV, pixel_aspect=2)
            previous_right = 0
            for glyph, offset, mesh in greeting.letters:
                with self.subTest(columns=columns, glyph=glyph):
                    position, transform = greeting.placement(offset, 0)
                    x = [camera.project(position + transform.apply(p))[0] for p in mesh.vertices]
                    self.assertGreater(min(x), previous_right)
                    self.assertLess(max(x), columns)
                    previous_right = max(x)

    def test_orbit_keeps_near_and_far_screen_directions(self):
        greeting = ForegroundGreeting()
        _, offset, _ = greeting.letters[4]
        camera = Camera3D(EYE, TARGET, 144, 44, FOV, pixel_aspect=2)
        turn = rotation_angle(0.12, 20, "left")
        for start, sign in ((0, -1), (math.pi, 1)):
            a, _ = greeting.placement(offset, start)
            b, _ = greeting.placement(offset, start + turn)
            self.assertGreater(sign * (camera.project(b)[0] - camera.project(a)[0]), 0)

    def test_cli_reuses_quality_and_rotation_options(self):
        with patch("terminal_animation.__main__.AnimationEngine") as engine:
            self.assertEqual(main(["--animation", "christmas-v4", "--quality", "low",
                                   "--tree-speed", "9", "--greeting-direction", "right"]), 0)
            engine.assert_called_once()
            self.assertEqual(engine.call_args.args[1], 30)
            scene, = engine.return_value.run.call_args.args
        self.assertIsInstance(scene, ChristmasSceneV4)
        self.assertEqual(scene.quality, "low")
        self.assertEqual(scene.tree_speed, 9)
        self.assertEqual(scene.greeting_direction, "right")
