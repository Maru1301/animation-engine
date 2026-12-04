import math
import random
import unittest

from terminal_animation.animations import ANIMATIONS, NUMPY_ANIMATIONS
from terminal_animation.animations.geometry import line, project, rotate
from terminal_animation.animations.m3_demo import TimelineDemo
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.ascii import np


class GeometryTests(unittest.TestCase):
    def test_rotation_preserves_length_and_rotates_about_expected_axis(self):
        point = rotate((0, 2, 0), math.sin(math.pi / 2), math.cos(math.pi / 2), 0, 1)
        for actual, expected in zip(point, (0, 0, 2)):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(math.hypot(*point), 2)
        self.assertEqual(rotate((1, 2, 3), 0, 1, 1, 0), (3, 2, -1))

    def test_perspective_and_character_cell_aspect(self):
        self.assertEqual(project((0, 0, 4), 81, 25, 12), (40, 12))
        self.assertEqual(project((1, 1, 4), 81, 25, 12), (46, 9))
        self.assertEqual(project((1, 1, 12), 81, 25, 12), (42, 11))

    def test_line_includes_ends_for_all_octants(self):
        for end in [(0, 0), (0, 4), (-3, 0), (5, 2), (2, 5), (-2, 5),
                    (-5, 2), (-5, -2), (-2, -5), (2, -5), (5, -2)]:
            with self.subTest(end=end):
                points = list(line((0, 0), end))
                self.assertEqual(points[0], (0, 0))
                self.assertEqual(points[-1], end)
                self.assertEqual(len(points), max(map(abs, end)) + 1)
                for (x1, y1), (x2, y2) in zip(points, points[1:]):
                    self.assertEqual(max(abs(x2 - x1), abs(y2 - y1)), 1)


class AnimationTests(unittest.TestCase):
    def test_builtins_draw_move_and_handle_small_terminal(self):
        for name, animation_type in ANIMATIONS.items():
            with self.subTest(animation=name):
                if name in NUMPY_ANIMATIONS and np is None:
                    continue
                animation = animation_type()
                if hasattr(animation, "_random"):
                    animation._random = random.Random(123)
                frame = Framebuffer(81, 25)
                start = 0.75 if isinstance(animation, TimelineDemo) else 0
                animation.draw(frame, start)
                before = [list(row) for row in frame.rows()]
                self.assertTrue(any(cell[0] != " " for row in before for cell in row))
                for _ in range(12):
                    frame.clear()
                    animation.draw(frame, 1 / 45)
                self.assertNotEqual(before, [list(row) for row in frame.rows()])
                frame.resize(1, 1)
                animation.draw(frame, 1 / 30)
                self.assertEqual(len(list(next(frame.rows()))), 1)
