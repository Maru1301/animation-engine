import math
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from terminal_animation.animations.christmas_text import GREETING, ORBIT_PERIOD, TEXT_SURFACE
from terminal_animation.animations.christmas_v2 import ChristmasSceneV2
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.frame import ColorFramebuffer, channels, rgb, write_png
from terminal_animation.graphics3d.math3d import Camera3D, Mat3, Vec3
from terminal_animation.graphics3d.raster import SoftwareRenderer
from terminal_animation.graphics3d.terminal import TerminalPresenter
from terminal_animation.renderer import encode_frame


class RenderingTests(unittest.TestCase):
    def test_perspective_and_camera_rotation(self):
        camera = Camera3D(Vec3(0, 0, 10), Vec3(0, 0, 0), 100, 80)
        self.assertEqual(camera.project(Vec3(0, 0, 0)), (50, 40, 10))
        near_x, _, _ = camera.project(Vec3(1, 0, 5))
        far_x, _, _ = camera.project(Vec3(1, 0, 0))
        self.assertAlmostEqual(near_x - 50, (far_x - 50) * 2)
        self.assertIsNone(camera.project(Vec3(0, 0, 11)))
        rotated = Mat3.yaw_pitch(math.pi / 2).apply(Vec3(0, 0, 1))
        self.assertAlmostEqual(rotated.x, 1)
        self.assertAlmostEqual(rotated.z, 0)

    def test_triangle_depth_occludes_in_either_draw_order(self):
        for depths in ((8, 4), (4, 8)):
            frame = ColorFramebuffer(7, 7)
            camera = Camera3D(Vec3(0, 0, 10), Vec3(0, 0, 0), 7, 7)
            renderer = SoftwareRenderer(frame, camera)
            for z in depths:
                renderer.triangle((0, 0, z), (7, 0, z), (0, 7, z), z, z)
            self.assertEqual(frame.pixels[2 * 7 + 2], 4)
            self.assertAlmostEqual(frame.depth.values[2 * 7 + 2], 4)
            self.assertEqual(frame.surfaces[2 * 7 + 2], 4)

    def test_blend_modes_and_half_block_sgr(self):
        pixels = ColorFramebuffer(1, 2)
        pixels.pixels[:] = [rgb(20, 40, 60), rgb(0, 0, 70)]
        pixels.blend(0, (40, 60, 80), 0.5)
        pixels.blend(0, (10, 20, 30), 0.5, additive=True)
        self.assertEqual(channels(pixels.pixels[0]), (35, 60, 85))
        terminal = Framebuffer(1, 1)
        TerminalPresenter.present(pixels, terminal)
        self.assertEqual(
            encode_frame(terminal, "truecolor"),
            "\x1b[39m\x1b[1;1H\x1b[38;2;35;60;85;48;2;0;0;70m\u2580\x1b[49m",
        )


class ChristmasV2Tests(unittest.TestCase):
    def test_orbit_occlusion_and_repeatable_capture(self):
        scene = ChristmasSceneV2()
        self.assertEqual("".join(letter.glyph for letter in scene.text.letters),
                         GREETING.replace(" ", ""))
        letter = scene.text.letters[4]
        front, _ = scene.text.placement(letter, 0)
        rear, _ = scene.text.placement(letter, ORBIT_PERIOD / 2)
        self.assertGreater(front.z, 0)
        self.assertLess(rear.z, 0)
        looped, _ = scene.text.placement(letter, ORBIT_PERIOD)
        self.assertEqual(front, looped)

        frame = scene.render_pixels(96, 36, 0)
        front_pixels = frame.surfaces.count(TEXT_SURFACE)
        with TemporaryDirectory() as temp:
            image = Path(temp) / "frame.png"
            write_png(frame, image, scale=1)
            first = image.read_bytes()
            self.assertEqual(first[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", first[16:24]), (96, 72))
            back = scene.render_pixels(96, 36, ORBIT_PERIOD / 2)
            self.assertGreater(front_pixels, 2 * back.surfaces.count(TEXT_SURFACE))
            write_png(scene.render_pixels(96, 36, 0), image, scale=1)
            self.assertEqual(first, image.read_bytes())
