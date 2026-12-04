import random
import unittest
from dataclasses import replace
from unittest.mock import patch

from main import main
from terminal_animation.animations.christmas import ChristmasScene
from terminal_animation.animations.snow import Snowfall, Snowflake
from terminal_animation.framebuffer import Framebuffer


class SnowTests(unittest.TestCase):
    def test_particle_motion_is_independent_of_step_size_and_wraps(self):
        flake = Snowflake(19.9, 3.0, 6.0, 2.0, 0.7, True)
        stepped = replace(flake)
        flake.advance(0.5, 20)
        for _ in range(15):
            stepped.advance(1 / 30, 20)
        self.assertLess(flake.x, 3)
        self.assertAlmostEqual(stepped.x, flake.x)
        self.assertAlmostEqual(stepped.y, flake.y)
        self.assertAlmostEqual(stepped.phase, flake.phase)

    def test_landing_respawns_and_preserves_remaining_time(self):
        snowfall = Snowfall(random.Random(12), 2, 5)
        flake = Snowflake(0.4, 4.5, 5.0, 0.0, 0.0, False)
        snowfall.flakes = [flake]
        self.assertEqual(list(snowfall.advance(0.2)), [0])
        self.assertIsNot(snowfall.flakes[0], flake)
        self.assertLess(snowfall.flakes[0].y, 0)


class ChristmasTests(unittest.TestCase):
    def setUp(self):
        self.scene = ChristmasScene(rng=random.Random(1234))
        self.frame = Framebuffer(81, 25)
        self.scene.draw(self.frame, 0)

    def greeting(self):
        rows = [list(row) for row in self.frame.rows()]
        return [row for row in rows if "Merry X'mas" in "".join(glyph for glyph, _ in row)]

    def test_centered_greeting_has_shimmer_and_stays_below_golden_star(self):
        row, = self.greeting()
        greeting = row[35:46]
        self.assertEqual("".join(glyph for glyph, _ in greeting), "Merry X'mas")
        self.assertGreater(len({color for _, color in greeting}), 4)
        star = self.frame.get(40, self.scene._star_y)
        self.assertEqual(star[0], "*")
        self.assertGreater(star[1][1], star[1][2])

        self.frame.clear()
        self.scene.draw(self.frame, 0.5)
        next_row, = self.greeting()
        self.assertNotEqual(row[35:46], next_row[35:46])

    def test_snow_accumulates_and_scene_reflows_on_resize(self):
        for _ in range(150):
            self.frame.clear()
            self.scene.draw(self.frame, 1 / 30)
        self.assertGreater(sum(self.scene._snowbank), 0)
        self.frame.resize(37, 14)
        self.scene.draw(self.frame, 0)
        row, = self.greeting()
        self.assertEqual("".join(glyph for glyph, _ in row[13:24]), "Merry X'mas")
        self.assertGreater(sum(self.scene._snowbank), 0)

        self.frame.resize(1, 1)
        self.scene.draw(self.frame, 1 / 30)
        self.assertEqual(len(list(next(self.frame.rows()))), 1)

    def test_requested_cli_and_fps_default(self):
        for args in (["--animation", "christmas", "--fps", "30"], ["christmas"]):
            with self.subTest(args=args), patch("terminal_animation.__main__.AnimationEngine") as engine:
                self.assertEqual(main(args), 0)
                self.assertEqual(engine.call_args.args[1], 30)
                animation, = engine.return_value.run.call_args.args
                self.assertIsInstance(animation, ChristmasScene)
