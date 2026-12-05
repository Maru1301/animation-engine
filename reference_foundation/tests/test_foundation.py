import contextlib
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from reference_foundation import launcher, regression


pygame = launcher.pygame


class FoundationTests(unittest.TestCase):
    def test_manifest_covers_every_import_byte_for_byte(self):
        self.assertEqual(set(launcher.ARTWORKS), set(regression.PHASES))
        self.assertEqual(len(launcher.ARTWORKS), 9)
        files = launcher.MANIFEST["files"]
        for path, entry in files.items():
            with self.subTest(path=path):
                payload = (launcher.UPSTREAM / path).read_bytes()
                self.assertEqual(regression.sha256(payload), entry["sha256"])
        actual = {path.relative_to(launcher.UPSTREAM).as_posix()
                  for path in launcher.UPSTREAM.rglob("*")
                  if path.is_file() and path.name != ".gitattributes" and path.suffix != ".pyc"}
        self.assertEqual(actual, set(files))

    def test_launch_arguments_validate_time(self):
        args = launcher.parse_args(["rose-bouquet", "screenshot", "--time", "2.5"])
        self.assertEqual((args.artwork, args.time), ("ROSE-BOUQUET", 2.5))
        with contextlib.redirect_stderr(io.StringIO()):
            for value in ("-1", "nan", "inf"):
                with self.subTest(value=value), self.assertRaises(SystemExit):
                    launcher.parse_args(["HEART", "screenshot", "--time", value])

    def test_loop_ownership_and_regression_schedule(self):
        pool = SimpleNamespace(__name__="reference_POOLROOMS", LOOP=20.0)
        heart = SimpleNamespace(__name__="reference_HEART", LOOP=20.0)
        singleshot = SimpleNamespace(__name__="reference_SNOW-GLOBE")
        self.assertAlmostEqual(launcher.advance(pool, 19.99, .02), .01)
        self.assertEqual(launcher.advance(heart, 19.99, .02), 0.0)
        self.assertEqual(launcher.advance(heart, 19.5, .5), 20.0)
        self.assertEqual(launcher.advance(singleshot, 29.5, .5), 30.0)
        windows = list(regression.schedule("POOLROOMS", pool))
        self.assertEqual(windows[-1][0], "Loop boundary")
        self.assertTrue(any(t < .01 for t in windows[-1][1]))
        for _, times, preroll in windows:
            self.assertEqual(len(times) - preroll, regression.CLIP_TICKS)

    def test_pixel_comparison_counts_pixels_and_handles_unsigned_values(self):
        expected = bytes((0, 30, 255, 0, 125, 10))
        actual = bytes((255, 30, 0, 0, 125, 10))
        self.assertEqual(regression.compare_bytes(expected, expected, (2, 1)),
                         {"different_pixels": 0, "max_channel_delta": 0})
        self.assertEqual(regression.compare_bytes(expected, actual, (2, 1)),
                         {"different_pixels": 1, "max_channel_delta": 255})

    def test_screenshot_replays_history_and_hits_off_grid_time(self):
        seen = []

        def draw(timestamp):
            seen.append(timestamp)
            return pygame.Surface((4, 3))

        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "frame.png"
            launcher.screenshot(SimpleNamespace(draw=draw), .081, image)
            self.assertEqual(seen, [0, 1/30, 2/30, .081])
            self.assertEqual(pygame.image.load(image).get_size(), (4, 3))

    def test_launcher_export_keeps_existing_flags_and_uses_native_rgb_frames(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested"
            renderer = SimpleNamespace(draw=lambda _: pygame.Surface((4, 3)))
            artwork = SimpleNamespace(COLS=2, ROWS=1, CW=2, CH=3, Renderer=lambda: renderer)
            encoder = Mock(side_effect=lambda frames, path, **settings: {"frames": len(list(frames))})
            args = ["launcher", "universe", "export", "--seconds", "0.1",
                    "--output-dir", str(output), "--ffmpeg", "custom-ffmpeg"]
            with (patch("sys.argv", args), patch.dict(os.environ),
                  patch.object(launcher, "init_headless"),
                  patch.object(launcher, "load_artwork", return_value=artwork),
                  patch.object(launcher, "encode_video", encoder),
                  contextlib.redirect_stdout(io.StringIO()) as report):
                launcher.main()
            self.assertTrue(output.is_dir())
            self.assertEqual(encoder.call_args.args[1], output / "universe.mp4")
            self.assertEqual(encoder.call_args.kwargs,
                             {"width": 4, "height": 3, "fps": 30, "ffmpeg": "custom-ffmpeg"})
            self.assertIn('"frames": 3', report.getvalue())

    def test_original_and_adapted_window_draw_exactly_the_same_first_frames(self):
        # Fixed clock and desktop geometry. Exercise the original main, adapter loop, and
        # adapter screenshot control using SDL's in-memory display.
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            for name in launcher.ARTWORKS:
                with self.subTest(artwork=name), tempfile.TemporaryDirectory() as directory:
                    output = Path(directory)

                    def play_window(run):
                        seen = []

                        def events():
                            if len(seen) == 1:
                                return [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s)]
                            if len(seen) == 2:
                                return [pygame.event.Event(pygame.QUIT)]
                            return []

                        def flip():
                            seen.append(pygame.image.tobytes(pygame.display.get_surface(), "RGB"))

                        try:
                            with (patch.object(pygame.event, "get", events),
                                  patch.object(pygame.display, "flip", flip),
                                  patch.object(pygame.time, "Clock", return_value=SimpleNamespace(tick=lambda _: 33))):
                                run()
                        finally:
                            pygame.quit()
                        return seen

                    original = launcher.load_artwork(name)
                    adapted = launcher.load_artwork(name)
                    original_capture = []
                    with patch.object(pygame.image, "save", side_effect=lambda image, _: original_capture.append(
                            pygame.image.tobytes(image, "RGB"))):
                        upstream_frames = play_window(original.main)
                    adapter_frames = play_window(lambda: launcher.play(name, adapted, output))
                    self.assertEqual(len(upstream_frames), 2)
                    self.assertEqual(upstream_frames, adapter_frames)
                    image, = output.glob("*.png")
                    native = pygame.image.load(image)
                    self.assertEqual(native.get_size(), (original.COLS*original.CW, original.ROWS*original.CH))
                    self.assertEqual([pygame.image.tobytes(native, "RGB")], original_capture)


if __name__ == "__main__":
    unittest.main()
