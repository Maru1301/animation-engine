import importlib.util
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from terminal_animation.__main__ import main
from terminal_animation.engine import AnimationEngine
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.offline import export
from terminal_animation.window import WindowOutput

HAS_PILLOW = importlib.util.find_spec("PIL") is not None
HAS_PYGAME = importlib.util.find_spec("pygame") is not None


class Mark:
    def __init__(self):
        self.samples = []

    def render_at(self, frame, seconds):
        self.samples.append(seconds)
        frame.put(1, 1, "O" if seconds < .4 else "X", 196)

    def draw(self, frame, elapsed):
        self.render_at(frame, elapsed)


@unittest.skipUnless(HAS_PILLOW, "Graphical output uses optional Pillow")
class GlyphImageTests(unittest.TestCase):
    def test_selective_glow_preserves_glyph_cores_and_only_lights_selected_cells(self):
        from PIL import Image, ImageChops

        painter = GlyphImage(15, glow=1)
        plain = GlyphImage(15)
        frame = Framebuffer(18, 7)
        frame.put(0, 3, "@", (255, 150, 90))
        frame.put(17, 3, "@", (255, 150, 90))
        cw, ch = painter.cell_width, painter.cell_height
        core = Image.new("L", (cw, ch))
        core.paste(255, (cw // 3, ch // 3, cw * 2 // 3, ch * 2 // 3))
        painter._masks["@"] = plain._masks["@"] = core
        size = cw * frame.width, ch * frame.height
        baseline = plain.render(frame, size)
        tight = painter.render(frame, size, emissive={(0, 3): 1})
        dual = painter.render(frame, size, emissive={(0, 3): 1}, wide_glow=1)
        self.assertEqual(baseline.tobytes(), painter.render(frame, size, emissive={}).tobytes())
        self.assertIsNotNone(ImageChops.difference(tight, dual).getbbox())
        self.assertEqual(dual.tobytes(), painter.render(frame, size, emissive={(0, 3): 1}, wide_glow=1).tobytes())
        delta = ImageChops.difference(baseline, dual)
        self.assertLess(delta.getbbox()[2], 9 * cw)
        hard_ink = [(x, y) for y in range(ch) for x in range(cw) if core.getpixel((x, y)) == 255]
        self.assertTrue(hard_ink)
        self.assertTrue(all(delta.getpixel((x, 3 * ch + y)) == (0, 0, 0) for x, y in hard_ink))

    def test_draws_ink_and_leaves_a_hole_in_the_glyph(self):
        painter = GlyphImage(20)
        width, height = painter.cell_width, painter.cell_height
        self.assertEqual(height, 2 * width)
        frame = Framebuffer(2, 1)
        fill = (9, 12, 15)
        frame.put(0, 0, "O", 196, background=fill)
        frame.put(1, 0, " ", background=fill)
        image = painter.render(frame, (2 * width + 2, height + 2))
        self.assertEqual(image.getpixel((0, 0)), (3, 5, 8))
        self.assertEqual(image.getpixel((1 + width // 2, 1 + height // 2)), fill)
        self.assertEqual(image.getpixel((1 + width + width // 2, 1 + height // 2)), fill)
        self.assertTrue(any(r > 100 and g < 12 for _, (r, g, _) in image.crop((1, 1, 1 + width, 1 + height)).getcolors(width * height)))

    def test_optional_glow_and_overlay_keep_the_source_cells_intact(self):
        frame = Framebuffer(8, 6)
        frame.put(3, 3, "X", (255, 170, 80))
        plain = GlyphImage(16)
        styled = GlyphImage(16, glow=.8, overlays=("Title",))
        size = (plain.cell_width * 8, plain.cell_height * 6)
        base = plain.render(frame, size)
        edited = styled.render(frame, size)
        self.assertNotEqual(base.tobytes(), edited.tobytes())
        banner = (0, 0, size[0], plain.cell_height * 2)
        self.assertNotEqual(base.crop(banner).tobytes(), edited.crop(banner).tobytes())
        self.assertEqual(frame.get(3, 3), ("X", (255, 170, 80)))

    def test_cropped_glow_matches_full_canvas_at_center_and_edges(self):
        from PIL import Image, ImageChops, ImageFilter

        painter = GlyphImage(19, glow=.8)
        frame = Framebuffer(30, 24)
        size = (frame.width * painter.cell_width, frame.height * painter.cell_height)

        def full_glow(image, light):
            blur = light.filter(ImageFilter.GaussianBlur(painter.cell_width * .55))
            return Image.blend(image, ImageChops.add(image, blur), painter.glow * .60)

        for x, y in ((16, 12), (0, 0), (frame.width - 1, frame.height - 1)):
            with self.subTest(cell=(x, y)):
                frame.clear(background=(12, 8, 15))
                frame.put(x, y, "X", (244, 180, 224), background=(12, 8, 15))
                actual = painter.render(frame, size)
                with patch.object(painter, "_apply_glow", side_effect=full_glow):
                    expected = painter.render(frame, size)
                self.assertTrue(expected.tobytes() == actual.tobytes())

    def test_export_samples_absolute_time_and_repeats_png_bytes(self):
        from PIL import Image

        with TemporaryDirectory() as folder:
            root = Path(folder)
            first, second = root / "take", root / "repeat"
            scene = Mark()
            painter = GlyphImage(12)
            for destination in (first, second):
                export(scene, painter, destination, size=(100, 80), fps=8, count=3, start=.25)
            self.assertEqual(scene.samples, [.25, .375, .5] * 2)
            frames = sorted(first.glob("*.png"))
            self.assertEqual([path.name for path in frames], [f"frame-{i:06d}.png" for i in range(3)])
            for frame in frames:
                self.assertEqual(frame.read_bytes(), (second / frame.name).read_bytes())
                with Image.open(frame) as image:
                    self.assertEqual(image.size, (100, 80))
            self.assertNotEqual(frames[0].read_bytes(), frames[-1].read_bytes())
            with self.assertRaises(FileExistsError):
                export(scene, painter, first, size=(100, 80), fps=8, count=3)

    def test_failed_sequence_removes_its_staging_directory(self):
        class InterruptedScene(Mark):
            def render_at(self, frame, seconds):
                if seconds > 0:
                    raise RuntimeError("scene interrupted")
                super().render_at(frame, seconds)

        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(RuntimeError, "scene interrupted"):
                export(InterruptedScene(), GlyphImage(12), root / "incomplete",
                       size=(100, 80), fps=8, count=3)
            self.assertEqual(list(root.iterdir()), [])

    def test_missing_encoder_reports_error_without_making_video(self):
        with TemporaryDirectory() as folder:
            destination = Path(folder) / "clip.mp4"
            with patch("terminal_animation.offline.shutil.which", return_value=None):
                with self.assertRaisesRegex(OSError, "requires FFmpeg"):
                    export(Mark(), GlyphImage(12), destination, size=(100, 80), fps=24, count=2)
            self.assertFalse(destination.exists())

    def test_cli_writes_png_at_export_fps(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "frame.png"
            with (
                patch.dict("terminal_animation.__main__.ANIMATIONS", {"torus-3d": Mark}),
                patch("terminal_animation.__main__.np", object()),
            ):
                result = main(["torus-3d", "--export", str(target), "--width", "100", "--height", "80",
                               "--fps", "24", "--font-size", "12"])
            self.assertEqual(result, 0)
            self.assertTrue(target.read_bytes().startswith(b"\x89PNG"))

    @unittest.skipUnless(HAS_PYGAME, "The window needs optional pygame-ce")
    def test_window_presents_and_exits_through_the_live_engine(self):
        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "PYGAME_HIDE_SUPPORT_PROMPT": "1"}):
            import pygame

            scene = Mark()
            painter = GlyphImage(12)
            output = WindowOutput((160, 100), painter)
            render = output.render
            sizes = []

            def check_frame(frame):
                render(frame)
                surface = pygame.display.get_surface()
                size = surface.get_size()
                sizes.append(size)
                expected = painter.render(frame, size)
                self.assertTrue(expected.tobytes() == pygame.image.tobytes(surface, "RGB"))
                if len(sizes) == 1:
                    pygame.display.set_mode((36, 28), pygame.RESIZABLE)
                    render(frame)
                    pygame.display.set_mode((200, 120), pygame.RESIZABLE)
                else:
                    pygame.event.post(pygame.event.Event(pygame.QUIT))

            with patch.object(output, "render", side_effect=check_frame):
                AnimationEngine(output, 60).run(scene)
            self.assertEqual(sizes, [(160, 100), (200, 120)])
            self.assertEqual(len(scene.samples), 2)
            self.assertFalse(pygame.display.get_init())
