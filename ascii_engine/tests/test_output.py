import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from ascii_engine.output import encode_video, write_png


FFMPEG = os.environ.get("ASCII_ENGINE_TEST_FFMPEG") or shutil.which("ffmpeg")


class OutputTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_png_preserves_rgb_and_requires_explicit_overwrite(self):
        path = self.root / "nested" / "sample.png"
        pixels = bytes(range(36))
        self.assertEqual(write_png(pixels, path, width=4, height=3), path)
        with self.assertRaises(FileExistsError):
            write_png(pixels[::-1], path, width=4, height=3)
        with Image.open(path) as image:
            self.assertEqual((image.mode, image.size, image.tobytes()), ("RGB", (4, 3), pixels))
        write_png(pixels[::-1], path, width=4, height=3, overwrite=True)
        with Image.open(path) as image:
            self.assertEqual(image.tobytes(), pixels[::-1])
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_rejects_invalid_dimensions_data_and_file_names(self):
        with self.assertRaises(ValueError):
            encode_video([], self.root / "bad.mp4", width=0, height=2, fps=30)
        with self.assertRaises(ValueError):
            encode_video([], self.root / "bad.mp4", width=2, height=2, fps=0)
        with self.assertRaises(ValueError):
            write_png(b"", self.root / "bad.png", width=-1, height=2)
        with self.assertRaises(ValueError):
            write_png(b"123", self.root / "bad.png", width=2, height=2)
        with self.assertRaises(TypeError):
            write_png("RGB", self.root / "bad.png", width=1, height=1)
        with self.assertRaises(ValueError):
            write_png(b"123", self.root / "bad.jpg", width=1, height=1)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_early_encoder_failure_reports_diagnostics_and_cleans_staging(self):
        process = Mock()
        process.stdin.write.side_effect = BrokenPipeError
        process.wait.return_value = process.poll.return_value = 17

        def start(*args, stderr, **kwargs):
            stderr.write(b"simulated encoder diagnostic")
            return process

        with patch("ascii_engine.output.video.subprocess.Popen", side_effect=start):
            with self.assertRaisesRegex(RuntimeError, "exit 17.*simulated encoder diagnostic"):
                encode_video([bytes(12)], self.root / "out.mp4", width=2, height=2, fps=30)
        process.stdin.close.assert_called_once()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_later_frame_kills_and_reaps_encoder_preserving_destination(self):
        process = Mock()
        process.poll.return_value = None
        path = self.root / "out.mp4"
        path.write_bytes(b"existing")
        with patch("ascii_engine.output.video.subprocess.Popen", return_value=process):
            with self.assertRaisesRegex(ValueError, "Expected 12 RGB24 bytes"):
                encode_video([bytes(12), bytes(11)], path, width=2, height=2, fps=30)
        process.kill.assert_called_once()
        process.wait.assert_called_once()
        process.stdin.close.assert_called_once()
        self.assertEqual(path.read_bytes(), b"existing")
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_rejects_wrong_decoded_frame_count(self):
        decoded = subprocess.CompletedProcess([], 0, "frame=1\nprogress=end\n", "")
        process = Mock()
        process.poll.return_value = process.wait.return_value = 0
        with (patch("ascii_engine.output.video.subprocess.Popen", return_value=process),
              patch("ascii_engine.output.video.subprocess.run", return_value=decoded)):
            with self.assertRaisesRegex(RuntimeError, "Expected 2 decoded frames, got 1"):
                encode_video([bytes(12)] * 2, self.root / "out.mp4", width=2, height=2, fps=30)
        self.assertEqual(list(self.root.iterdir()), [])

    @unittest.skipUnless(FFMPEG, "FFmpeg not available")
    def test_real_encoding_and_full_decode_preserve_shape_timing_and_explicit_padding(self):
        for width, height in ((14, 10), (13, 9)):
            with self.subTest(width=width, height=height):
                path = self.root / "nested" / "out.mp4"
                frame = bytes((240, 0, 8)) * width * height
                report = encode_video([frame] * 3, path, width=width, height=height, fps=12, ffmpeg=FFMPEG)
                self.assertEqual(report["decoded_frames"], 3)
                self.assertEqual(report["duration_seconds"], .25)
                self.assertEqual(report["canvas"], [14, 10])
                self.assertEqual(report["padding_right_bottom"], [14-width, 10-height])
                self.assertGreater(path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
