import contextlib
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from reference_foundation import launcher, regression
from reference_foundation.compositing_review import gaussian, small_case
from reference_foundation.glyph_review import inspect_fonts
from reference_foundation.trail_review import CONTROLS, TRAIL_ARTWORKS, instrument, snapshot, window_trace


pygame = launcher.pygame


class FoundationTests(unittest.TestCase):
    def test_contour_candidates_execute_shared_operations(self):
        from ascii_engine.visibility import contours

        names = ("part_depth_neighbor", "occupied_other_part", "beyond_depth_gap", "outline_letter")
        expected = {
            "BETTA-FISH": set(names), "DUO-OWL": set(names), "CAPYBARA": set(names), "SNOW-GLOBE": set(names),
            "EIFFEL-TOWER": {"part_depth_neighbor", "outline_letter"},
            "ROSE-BOUQUET": {"part_depth_neighbor", "beyond_depth_gap", "outline_letter"},
        }
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            launcher.init_headless()
            try:
                for artwork in launcher.ARTWORKS:
                    with self.subTest(artwork=artwork), contextlib.ExitStack() as stack:
                        calls = {name: stack.enter_context(patch.object(contours, name, wraps=getattr(contours, name)))
                                 for name in names}
                        module = launcher.load_artwork(artwork, launcher.CANDIDATE)
                        module.Renderer().draw(8.0)
                        self.assertEqual({name for name, mocked in calls.items() if mocked.called},
                                         expected.get(artwork, set()))
            finally:
                pygame.quit()

    def test_betta_coverage_uses_nonwinning_weights_and_preserves_explicit_mark(self):
        import numpy as np
        from reference_foundation.contour_review import ContourTrace, load_probed

        old, new = (load_probed("BETTA-FISH", root) for root in (launcher.UPSTREAM, launcher.CANDIDATE))
        x = np.array([0.25, .75, 1.25, 1.75, 2.25, 2.75])
        y = np.full_like(x, .5)
        z = np.array([1.2, 1, 1.2, 1, 1.2, 1])
        tags = np.zeros(6, int)
        glyph = np.array([-1, old.C("*"), -1, -1, -1, -1])
        weights = np.array([.25, .5, .25, .75, .75, .5])
        trace = ContourTrace()
        actual = ContourTrace(trace.samples)
        for module, probe in ((old, trace), (new, actual)):
            module._contour_record = probe.record
            module._contour_snapshot = probe.snapshot
            char, rgb, depth = module.bodies(x, y, z, np.ones(6), np.ones((6, 3)), tags, glyph,
                                             weights, 4, 2, 8.)
            probe.record("return", (char, rgb, depth))
            self.assertEqual(char[0, 0], old.C("*"))
        self.assertEqual(actual.counts, trace.counts)
        raw = np.frombuffer(trace.samples["coverage.accumulated"][0][2], np.float64).reshape(2, 4)
        cover = np.frombuffer(trace.samples["bodies.cover"][0][2], np.float64).reshape(2, 4)
        np.testing.assert_array_equal(raw, [[.75, 1., 1.25, 0.], [0., 0., 0., 0.]])
        np.testing.assert_array_equal(cover, [[.75, 1., 1., 0.], [0., 0., 0., 0.]])

    def test_visibility_candidates_execute_shared_sort_and_stamps(self):
        from ascii_engine import visibility

        consumers = {"BETTA-FISH", "DUO-OWL", "CAPYBARA", "EIFFEL-TOWER", "ROSE-BOUQUET", "SNOW-GLOBE"}
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            launcher.init_headless()
            try:
                for name in launcher.ARTWORKS:
                    with (self.subTest(artwork=name),
                          patch.object(visibility, "far_to_near", wraps=visibility.far_to_near) as sorting,
                          patch.object(visibility, "stamp_ordered", wraps=visibility.stamp_ordered) as stamp):
                        candidate = launcher.load_artwork(name, launcher.CANDIDATE)
                        candidate.Renderer().draw(8.0)
                        self.assertEqual(bool(sorting.call_count), name in consumers)
                        self.assertEqual(bool(stamp.call_count), name in consumers - {"ROSE-BOUQUET"})
            finally:
                pygame.quit()

    def test_authored_point_renderers_keep_actual_winners_at_collisions(self):
        import numpy as np
        from reference_foundation.visibility_review import OwnershipTrace, load_probed

        for name in ("BETTA-FISH", "DUO-OWL"):
            with self.subTest(artwork=name):
                modules = [load_probed(name, root) for root in (launcher.UPSTREAM, launcher.CANDIDATE)]
                z = np.resize(np.array([1., 3., 1., 1., np.nextafter(1., 0.), -.1, +0., -0.]), 72)
                sx, sy = np.arange(len(z)) % 3 + .24, np.arange(len(z)) % 2 + .66
                part = np.arange(len(z)) // 6 % 3
                glyph = np.array([modules[0].C(c) for c in ("*", ".", "/")])[part]
                ties = (sx == sx[0]) & (sy == sy[0]) & (z == z[0])
                self.assertGreater(len(np.unique(glyph[ties])), 1)
                lum = np.linspace(.3, 2., len(z))
                rgb = np.random.default_rng(26).random((len(z), 3))
                expected = OwnershipTrace()
                actual = OwnershipTrace(expected.samples)
                for module, trace in zip(modules, (expected, actual), strict=True):
                    module._visibility_record = trace.record
                    module._visibility_cells = trace.cells
                    module._visibility_winners = trace.winners
                    if name == "BETTA-FISH":
                        result = module.bodies(sx, sy, z, lum, rgb, part, glyph, np.ones_like(z), 4, 4, 7.)
                    else:
                        with patch.object(module, "project_cam", return_value=(sx, sy, z)):
                            result = module.bodies(np.empty((len(z), 3)), lum, rgb, part, glyph, 4, 4, .7, 7.)
                    trace.record("returns", result)
                self.assertEqual(actual.counts, expected.counts)
                self.assertGreater(actual.collisions["equal_depth_pairs"], 0)
                self.assertGreater(actual.collisions["peak_multiplicity"], 1)

    def test_spatial_candidates_invoke_proven_helpers(self):
        from contextlib import ExitStack
        from ascii_engine import camera

        expected = {
            "BETTA-FISH": ("camera_basis", "transform_with_eye_offset", "project_grid"),
            "DUO-OWL": ("camera_basis", "transform_with_eye_offset", "project_grid"),
            "EIFFEL-TOWER": ("transform_with_eye_offset", "project_grid"),
            "CAPYBARA": ("camera_basis", "transform_relative_to_eye", "project_grid"),
            "SNOW-GLOBE": ("camera_basis", "transform_with_eye_offset", "project_grid"),
            "UNIVERSE": ("transform_relative_to_eye",),
        }
        names = ("camera_basis", "transform_with_eye_offset", "transform_relative_to_eye", "project_grid")
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            launcher.init_headless()
            try:
                for artwork_name in launcher.ARTWORKS:
                    with self.subTest(artwork=artwork_name), ExitStack() as stack:
                        observed = {name: stack.enter_context(patch.object(camera, name, wraps=getattr(camera, name)))
                                    for name in names}
                        candidate = launcher.load_artwork(artwork_name, launcher.CANDIDATE)
                        candidate.Renderer().draw(6.0)
                        self.assertEqual({name for name, mock in observed.items() if mock.called},
                                         set(expected.get(artwork_name, ())))
            finally:
                pygame.quit()

    def test_candidates_build_selection_tables_once_and_execute_shared_operators(self):
        from ascii_engine.glyphs import selection

        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            launcher.init_headless()
            try:
                for name in launcher.ARTWORKS:
                    with self.subTest(artwork=name), patch.object(
                            selection, "build_pool_table", wraps=selection.build_pool_table) as table:
                        artwork = launcher.load_artwork(name, launcher.CANDIDATE)
                        expected = len(artwork.POOLS) + 1 if name == "SNOW-GLOBE" else 1
                        self.assertEqual(table.call_count, expected)
                        renderer = artwork.Renderer()
                        if name in {"CAPYBARA", "HEART"}:
                            renderer.draw(6.0)
                            renderer.draw(6.0 + 1 / 30)
                        else:
                            with patch.object(artwork, "quantize_pool", wraps=selection.quantize_pool) as quantize:
                                renderer.draw(6.0)
                                renderer.draw(6.0 + 1 / 30)
                            self.assertGreaterEqual(quantize.call_count, 2)
                        self.assertEqual(table.call_count, expected)
            finally:
                pygame.quit()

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
            artwork = SimpleNamespace(COLS=2, ROWS=1, CW=2, CH=3, Renderer=Mock(return_value=renderer))
            encoder = Mock(side_effect=lambda frames, path, **settings: {"frames": len(list(frames))})
            args = ["launcher", "universe", "export", "--seconds", "0.1",
                    "--output-dir", str(output), "--ffmpeg", "custom-ffmpeg"]
            with (patch("sys.argv", args), patch.dict(os.environ),
                  patch.object(launcher, "init_headless"),
                  patch.object(launcher, "load_artwork", return_value=artwork) as load,
                  patch.object(launcher, "encode_video", encoder),
                  contextlib.redirect_stdout(io.StringIO()) as report):
                launcher.main()
            load.assert_called_once_with("UNIVERSE", launcher.CANDIDATE)
            artwork.Renderer.assert_called_once_with(show_diagnostics=False)
            self.assertTrue(output.is_dir())
            self.assertEqual(encoder.call_args.args[1], output / "universe.mp4")
            self.assertEqual(encoder.call_args.kwargs,
                             {"width": 4, "height": 3, "fps": 30, "ffmpeg": "custom-ffmpeg"})
            self.assertIn('"frames": 3', report.getvalue())

    def test_production_skips_debug_layers_for_every_candidate(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"):
            launcher.init_headless()
            self.addCleanup(pygame.quit)
            for name in launcher.ARTWORKS:
                with self.subTest(artwork=name):
                    artwork = launcher.load_artwork(name, launcher.CANDIDATE)
                    production = launcher.create_renderer(artwork, show_diagnostics=False)
                    production.small = Mock(wraps=production.small)
                    if name == "HEART":
                        production.k_up = Mock(wraps=production.k_up)
                    method = "bloom" if name == "POOLROOMS" else "glow"
                    glow = getattr(production, method)
                    composited = []

                    def capture(*args):
                        glow(*args)
                        composited.append(pygame.image.tobytes(production.out, "RGB"))

                    with patch.object(production, method, side_effect=capture):
                        clean = production.draw(9.0)
                    self.assertEqual([pygame.image.tobytes(clean, "RGB")], composited)
                    production.small.render.assert_not_called()
                    if name == "HEART":
                        production.k_up.render.assert_not_called()
                    development = launcher.create_renderer(artwork)
                    development.small = Mock(wraps=development.small)
                    development.draw(9.0)
                    labels = [call.args[0] for call in development.small.render.call_args_list]
                    self.assertIn(artwork.CREDIT, labels)
                    self.assertTrue(any("t 09.00s" in label for label in labels))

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
                    adapted = launcher.load_artwork(name, launcher.CANDIDATE)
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

    def test_each_candidate_executes_shared_atlas_and_raster_operations(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            launcher.init_headless()
            self.addCleanup(pygame.quit)
            for name in launcher.ARTWORKS:
                with self.subTest(name=name):
                    artwork = launcher.load_artwork(name, launcher.CANDIDATE)
                    self.assertTrue(Path(artwork.__file__).is_relative_to(launcher.CANDIDATE))
                    palette = name in {"HEART", "ROSE-BOUQUET"}
                    build = "build_grayscale_atlas" if palette else "build_rgb_atlas"
                    raster = "blit_palettized_glyphs" if palette else "blit_rgb_glyphs"
                    with (patch.object(artwork, build, wraps=getattr(artwork, build)) as atlas,
                          patch.object(artwork, raster, wraps=getattr(artwork, raster)) as blit):
                        renderer = artwork.Renderer()
                        renderer.draw(3.0)
                        renderer.draw(3.0 + 1/30)
                    atlas.assert_called_once()
                    self.assertEqual(blit.call_count, 2)

    def test_candidate_font_resolution_preserves_regular_and_bold_requests(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"):
            launcher.init_headless()
            self.addCleanup(pygame.quit)
            for name, bold in (("BETTA-FISH", False), ("HEART", True)):
                with self.subTest(name=name):
                    original = launcher.load_artwork(name)
                    candidate = launcher.load_artwork(name, launcher.CANDIDATE)
                    _, original_fonts = inspect_fonts(original)
                    _, candidate_fonts = inspect_fonts(candidate)
                    self.assertEqual(original_fonts, candidate_fonts)
                    self.assertEqual(candidate_fonts[0]["bold"], bold)
                    self.assertEqual(candidate_fonts[0]["size"], original.FONT_PX)

    def test_all_candidates_call_shared_glow_with_tight_layer_feeding_wide(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"):
            launcher.init_headless()
            self.addCleanup(pygame.quit)
            for name in launcher.ARTWORKS:
                with self.subTest(name=name):
                    artwork = launcher.load_artwork(name, launcher.CANDIDATE)
                    renderer = artwork.Renderer()
                    layers = []
                    actual_blur = artwork.downsample_blur

                    def record(surface, size, radius):
                        result = actual_blur(surface, size, radius)
                        layers.append(result)
                        return result

                    with (patch.object(artwork, "downsample_blur", side_effect=record) as blur,
                          patch.object(artwork, "add_weighted_glow", wraps=artwork.add_weighted_glow) as add):
                        renderer.draw(3.0)
                    self.assertEqual(blur.call_count, 2)
                    self.assertEqual(add.call_count, 2)
                    self.assertIs(blur.call_args_list[0].args[0],
                                  renderer.art if name == "SNOW-GLOBE" else renderer.out)
                    self.assertIs(blur.call_args_list[1].args[0], layers[0])
                    for call, surface in zip(add.call_args_list, layers):
                        self.assertIs(call.args[0], renderer.out)
                        self.assertIs(call.args[1], surface)

    def test_poolrooms_subtracts_threshold_between_tight_and_wide_in_both_modes(self):
        original = launcher.load_artwork("POOLROOMS")
        candidate = launcher.load_artwork("POOLROOMS", launcher.CANDIDATE)
        for enabled in (False, True):
            with self.subTest(enabled=enabled), gaussian(enabled):
                expected = small_case(original, "POOLROOMS")
                actual = small_case(candidate, "POOLROOMS")
                self.assertEqual(expected, actual)
                stages = actual["stages"]
                tight = stages["tight_blurred"] if actual["gaussian_radii"] else stages["tight_downsampled"]
                wide_source = stages["wide_input"]
                expected_rgba = bytes(value if i % 4 == 3 else max(0, value-96)
                                      for i, value in enumerate(tight.rgba))
                self.assertEqual(wide_source.rgba, expected_rgba)

    def test_trail_candidates_use_shared_operations_on_their_own_surfaces(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"):
            launcher.init_headless()
            self.addCleanup(pygame.quit)
            for name in launcher.ARTWORKS:
                with self.subTest(artwork=name):
                    artwork = launcher.load_artwork(name, launcher.CANDIDATE)
                    renderer = artwork.Renderer()
                    renderer.draw(10)
                    if name in CONTROLS:
                        self.assertFalse(hasattr(renderer, "trail"))
                        continue
                    history = renderer.trail
                    sibling = artwork.Renderer()
                    sibling_rgba = pygame.image.tobytes(sibling.trail, "RGBA")
                    with (patch.object(artwork, "attenuate_history", wraps=artwork.attenuate_history) as fade,
                          patch.object(artwork, "merge_history", wraps=artwork.merge_history) as merge):
                        renderer.draw(10 + 1/30)
                    fade.assert_called_once()
                    merge.assert_called_once()
                    self.assertIs(fade.call_args.args[0], history)
                    self.assertIs(merge.call_args.args[0], history)
                    self.assertIs(renderer.trail, history)
                    self.assertIsNot(sibling.trail, history)
                    self.assertEqual(pygame.image.tobytes(sibling.trail, "RGBA"), sibling_rgba)
                    self.assertIsNone(sibling.last_t)

    def test_history_transitions_match_upstream_including_universe_shots(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"):
            launcher.init_headless()
            self.addCleanup(pygame.quit)
            for name in TRAIL_ARTWORKS:
                with self.subTest(artwork=name):
                    before = instrument(launcher.load_artwork(name))
                    after = instrument(launcher.load_artwork(name, launcher.CANDIDATE))
                    times = (8.16, 8.16, 8.55, 9.0, 7.0, 17.5, 24.2) if name == "UNIVERSE" else (
                        7.0, 7.0, 7.2, 9.25, 7.0, 14.1)
                    decisions = []
                    gains = []
                    for time in times:
                        expected = snapshot(before, time)
                        actual = snapshot(after, time)
                        self.assertEqual(actual, expected)
                        decisions.append(actual[1]["reset"])
                        gains.append(actual[1]["retention_byte"])
                    self.assertEqual(decisions[:5], [True, False, False, False, True])
                    if name == "UNIVERSE":
                        self.assertGreater(len(set(gains)), 2)

    def test_restart_after_pause_matches_original_window_clock(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            self.addCleanup(pygame.quit)
            first = window_trace("BETTA-FISH", launcher.load_artwork("BETTA-FISH"), candidate=False)
            second = window_trace("BETTA-FISH", launcher.load_artwork("BETTA-FISH", launcher.CANDIDATE),
                                  candidate=True)
            self.assertEqual(first, second)
            self.assertEqual(first["displayed"][1], first["displayed"][3])
            self.assertEqual(first["draws"][-2][0], 0.0)


if __name__ == "__main__":
    unittest.main()
