import unittest

from terminal_animation.framebuffer import Framebuffer


class FramebufferTests(unittest.TestCase):
    def test_stores_glyph_and_color_without_affecting_other_cells(self):
        frame = Framebuffer(3, 2)
        frame.put(1, 0, "A", (1, 2, 3))
        frame.put(2, 1, "*", 196)
        self.assertEqual(frame.get(1, 0), ("A", (1, 2, 3)))
        self.assertEqual(frame.get(2, 1), ("*", 196))
        self.assertEqual(frame.get(1, 1), (" ", None))

    def test_draw_clips_both_axes(self):
        frame = Framebuffer(2, 2)
        for x, y in [(-1, 0), (0, -1), (2, 0), (0, 2)]:
            with self.subTest(x=x, y=y):
                frame.put(x, y, "X")
                with self.assertRaises(IndexError):
                    frame.get(x, y)
        self.assertEqual([list(row) for row in frame.rows()], [[(" ", None)] * 2] * 2)

    def test_clear_and_resize_discard_existing_cells(self):
        frame = Framebuffer(2, 2)
        frame.put(1, 1, "A")
        frame.clear()
        self.assertEqual(frame.get(1, 1), (" ", None))
        frame.put(0, 0, "B")
        frame.resize(1, 3)
        self.assertEqual((frame.width, frame.height), (1, 3))
        self.assertEqual([list(row) for row in frame.rows()], [[(" ", None)]] * 3)

    def test_rejects_invalid_size_and_glyphs(self):
        with self.assertRaises(ValueError):
            Framebuffer(0, 2)
        frame = Framebuffer(1, 1)
        for glyph in ("", "ab", "\x1b", "\n", "界"):
            with self.subTest(glyph=glyph), self.assertRaises(ValueError):
                frame.put(0, 0, glyph)
