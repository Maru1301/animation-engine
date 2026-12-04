import math
import unittest

from terminal_animation.timeline import (
    Keyframe, Timeline, TimelinePlayer, Track, clip, ease_in, ease_in_out,
    ease_out, parallel, sequence, smoothstep,
)


class TimelineTests(unittest.TestCase):
    def test_scalar_and_vector_interpolation(self):
        track = Track([Keyframe(1, (0, 12), ease_in), Keyframe(3, (8, 4)),
                       Keyframe(5, (0, 0))])
        self.assertEqual(track.sample(0), (0, 12))
        self.assertEqual(track.sample(2), (1, 11))
        self.assertEqual(track.sample(3), (8, 4))
        self.assertEqual(track.sample(4), (4, 2))
        self.assertEqual(track.sample(6), (0, 0))
        scalar = Track([Keyframe(0, 0, smoothstep), Keyframe(1, 1)])
        self.assertEqual(scalar.sample(0.25), 0.15625)
        self.assertEqual(ease_out(0.5), 0.875)
        self.assertEqual(ease_in_out(0.75), 0.9375)

    def test_sequence_parallel_holds_and_overwrites(self):
        rise = Track([Keyframe(0, 0), Keyframe(1, 2)])
        fall = Track([Keyframe(0, 2), Keyframe(1, -2)])
        body = parallel(
            sequence(clip(1, height=rise), clip(0, enabled=Track([Keyframe(0, 1)])),
                     clip(1, height=fall)),
            clip(3, angle=rise),
        )
        timeline = Timeline(body, markers={"turn": 1})
        self.assertEqual(timeline.sample(0.5), {"height": 1, "angle": 1})
        self.assertEqual(timeline.sample(1), {"height": 2, "angle": 2, "enabled": 1})
        self.assertEqual(timeline.sample(1.5), {"height": 0, "angle": 2, "enabled": 1})
        self.assertEqual(timeline.sample(100), {"height": -2, "angle": 2, "enabled": 1})
        self.assertFalse(timeline.reached("turn", 0.99))
        self.assertTrue(timeline.reached("turn", 1))

    def test_loop_and_player_agree_with_absolute_sampling(self):
        track = Track([Keyframe(0, 0), Keyframe(2, 8)])
        timeline = Timeline(clip(2, x=track), loop=True, markers={"beat": 0.5})
        player = TimelinePlayer(timeline)
        for t in (0.75, 2, 2.25, 6.5):
            self.assertEqual(player.advance(t - player.seconds), timeline.sample(t))
        self.assertEqual(timeline.sample(2), {"x": 0})
        self.assertEqual(timeline.sample(2.25), {"x": 1})
        self.assertTrue(timeline.reached("beat", 6.5))
        self.assertFalse(timeline.reached("beat", 2))
        self.assertEqual(player.seek(0.25), {"x": 1})
        with self.assertRaises(ValueError):
            player.seek(math.nan)
        self.assertEqual(player.seconds, 0.25)
        with self.assertRaises(ValueError):
            player.advance(-1)

    def test_invalid_track_and_composition(self):
        with self.assertRaises(ValueError):
            Track([Keyframe(1, 0), Keyframe(1, 1)])
        with self.assertRaises(ValueError):
            Track([Keyframe(0, (0, 2)), Keyframe(1, (1,))])
        track = Track([Keyframe(0, 1), Keyframe(1, 2)])
        with self.assertRaises(ValueError):
            clip(0.5, x=track)
        with self.assertRaises(ValueError):
            parallel(clip(1, x=track), clip(1, x=track))
        with self.assertRaises(ValueError):
            Timeline(clip(0), loop=True)
        with self.assertRaises(ValueError):
            Timeline(clip(1), loop=True, markers={"end": 1})
