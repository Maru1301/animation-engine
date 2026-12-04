import io
import os
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from terminal_animation.animation import Animation
from terminal_animation.colors import detect_color_mode, foreground, palette_to_rgb, rgb_to_256
from terminal_animation.engine import AnimationEngine
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.renderer import TerminalRenderer, encode_frame


class ColorTests(unittest.TestCase):
    def test_converts_palette_and_grayscale(self):
        self.assertEqual(rgb_to_256((255, 0, 0)), 196)
        self.assertEqual(rgb_to_256((128, 128, 128)), 244)
        self.assertEqual(rgb_to_256((255, 255, 255)), 231)
        self.assertEqual(palette_to_rgb(33), (0, 135, 255))
        self.assertEqual(palette_to_rgb(255), (238, 238, 238))

    def test_encodes_both_modes(self):
        self.assertEqual(foreground((1, 2, 3), "truecolor"), "\x1b[38;2;1;2;3m")
        self.assertEqual(foreground((255, 0, 0), "256"), "\x1b[38;5;196m")
        self.assertEqual(foreground(196, "256"), "\x1b[38;5;196m")
        self.assertEqual(foreground(196, "truecolor"), "\x1b[38;2;255;0;0m")
        self.assertEqual(foreground(None, "256"), "\x1b[39m")

    def test_auto_color_detection(self):
        self.assertEqual(detect_color_mode({"WT_SESSION": "abc"}), "truecolor")
        self.assertEqual(detect_color_mode({"COLORTERM": "24BIT"}), "truecolor")
        self.assertEqual(detect_color_mode({}), "256")


class RecordingTerminal(io.StringIO):
    def __init__(self):
        super().__init__()
        self.writes = []
        self.flushes = 0

    def isatty(self):
        return True

    def write(self, payload):
        self.writes.append(payload)
        return super().write(payload)

    def flush(self):
        self.flushes += 1
        super().flush()


class SingleGlyph(Animation):
    def draw(self, frame, elapsed):
        frame.put(frame.width - 1, frame.height - 1, "X", 196)


class RendererTests(unittest.TestCase):
    def test_frame_positions_each_row_and_groups_consecutive_colors(self):
        frame = Framebuffer(3, 2)
        frame.put(0, 0, "A", 196)
        frame.put(1, 0, "B", 196)
        frame.put(1, 1, "C")
        self.assertEqual(
            encode_frame(frame, "256"),
            "\x1b[39m\x1b[1;1H\x1b[38;5;196mAB\x1b[39m \x1b[2;1H C ",
        )

    def test_engine_resizes_and_restores_terminal_on_interrupt(self):
        output = RecordingTerminal()
        renderer = TerminalRenderer(output, "256")
        sizes = [os.terminal_size((4, 2)), os.terminal_size((4, 2)), os.terminal_size((2, 1))]
        with (
            patch("terminal_animation.renderer._windows_console_mode", return_value=nullcontext()),
            patch("terminal_animation.engine.FrameTimer") as timer,
            patch.object(renderer, "size", side_effect=[*sizes, KeyboardInterrupt]),
            self.assertRaises(KeyboardInterrupt),
        ):
            timer.return_value.tick.return_value = 1 / 60
            AnimationEngine(renderer, 60).run(SingleGlyph())

        enter, first, resized, exit_sequence = output.writes
        self.assertEqual(output.flushes, 4)
        self.assertIn("\x1b[?1049h\x1b[?25l", enter)
        self.assertIn("\x1b[2J", first)
        self.assertIn("\x1b[2;1H   \x1b[38;5;196mX", first)
        self.assertIn("\x1b[2J", resized)
        self.assertNotIn("\x1b[2;1H", resized)
        self.assertTrue(resized.endswith(" \x1b[38;5;196mX"))
        self.assertEqual(exit_sequence, "\x1b[0m\x1b[?1049l\x1b[?25h")

    def test_render_writes_only_changed_spans_and_erases_removed_cells(self):
        output = RecordingTerminal()
        renderer = TerminalRenderer(output, "truecolor")
        frame = Framebuffer(24, 2)
        frame.put(22, 0, "X")
        renderer.render(frame)
        frame.put(1, 0, "Y", (1, 2, 3))
        frame.put(22, 0, " ")
        renderer.render(frame)
        renderer.render(frame)
        self.assertEqual(len(output.writes), 2)
        self.assertEqual(
            output.writes[1],
            "\x1b[39m\x1b[1;2H\x1b[38;2;1;2;3mY\x1b[1;23H\x1b[39m ",
        )

    def test_rejects_redirected_output_before_emitting_ansi(self):
        output = io.StringIO()
        renderer = TerminalRenderer(output, "256")
        with self.assertRaisesRegex(OSError, "interactive terminal"), renderer.session():
            self.fail("Redirected output should never enter the render loop")
        self.assertEqual(output.getvalue(), "")
