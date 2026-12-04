import unittest

from terminal_animation.timing import FrameTimer


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def read(self):
        return self.now

    def sleep(self, duration):
        self.sleeps.append(duration)
        self.now += duration


class TimingTests(unittest.TestCase):
    def test_draw_time_counts_toward_frame_interval(self):
        clock = FakeClock()
        timer = FrameTimer(60, clock=clock.read, sleep=clock.sleep)
        self.assertEqual(timer.tick(), 0)
        clock.now += 0.010
        self.assertAlmostEqual(timer.tick(), 1 / 60)
        self.assertAlmostEqual(clock.sleeps[-1], 1 / 60 - 0.010)

    def test_overrun_skips_deadlines_and_bounds_elapsed(self):
        clock = FakeClock()
        timer = FrameTimer(30, clock=clock.read, sleep=clock.sleep)
        timer.tick()
        clock.now = 0.205
        self.assertEqual(timer.tick(), 0.1)
        self.assertEqual(clock.sleeps, [])
        self.assertAlmostEqual(timer.tick(), 7 / 30 - 0.205)
        self.assertGreater(clock.sleeps[-1], 0)

    def test_rejects_rates_outside_supported_range(self):
        for fps in (29, 61):
            with self.subTest(fps=fps), self.assertRaises(ValueError):
                FrameTimer(fps)
