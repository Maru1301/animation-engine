"""Regression coverage for the bouquet and its shared point workspace."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from terminal_animation.__main__ import main
from terminal_animation.animations.rose_bouquet import BLOOM_END, RoseBouquet
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.ascii import np

if np is not None:
    from terminal_animation.animations.rose_geometry import GREETING, LEAF, PAPER, RIBBON
    from terminal_animation.graphics3d.deform import assemble_point_groups, radial_bend
    from terminal_animation.graphics3d.geometry import sphere


@unittest.skipIf(np is None, "The shared point renderer requires NumPy")
class RoseBouquetTests(unittest.TestCase):
    def setUp(self):
        self.scene = RoseBouquet(quality="medium")
        self.frame = Framebuffer(144, 44)

    def image(self, seconds):
        self.scene.render_at(self.frame, seconds)
        return tuple(tuple(row) for row in self.frame.rows())

    def owners(self, key):
        region = self.scene._regions[key]
        owners = self.scene._renderer._owners
        return (owners >= region.start) & (owners < region.stop)

    def test_rose_heads_unfurl_independently_and_seek_deterministically(self):
        early = self.image(.45)
        work = self.scene._work
        spans = {}
        for i in range(len(self.scene._flowers)):
            key = f"rose{i}"
            region = self.scene._regions[key]
            spans[key] = np.ptp(work.positions[region, 0])
        sample = self.scene._timeline.sample(1.2)
        self.assertGreater(sample["rose1"], sample["rose4"])
        self.assertFalse(self.owners("title").any())

        late = self.image(BLOOM_END)
        self.assertNotEqual(early, late)
        for key, width in spans.items():
            region = self.scene._regions[key]
            self.assertGreater(np.ptp(work.positions[region, 0]), 1.65 * width)
            self.assertTrue(self.owners(key).any())
        self.assertEqual(early, self.image(.45))
        self.assertEqual(late, self.image(BLOOM_END))

    def test_ribbon_wrapping_and_leaves_share_scene_depth(self):
        self.image(6.25)
        owners = self.scene._renderer._owners[self.owners("bouquet")]
        visible_materials = self.scene._work.material_ids[owners]
        for material in (LEAF, PAPER, RIBBON):
            self.assertGreater(np.count_nonzero(visible_materials == material), 7)

    def test_petals_tumble_and_title_has_depth_at_multiple_sizes(self):
        self.image(6.25)
        work = self.scene._work
        fall = self.scene._regions["fall0"]
        title = self.scene._regions["title"]
        self.assertEqual(GREETING, "FOR YOU")
        self.assertGreater(np.ptp(work.source.positions[title, 2]), .17)
        self.assertGreater(self.owners("title").sum(), 40)
        self.assertTrue(any(self.owners(f"fall{i}").any() for i in range(8)))

        phase, life, *_ = self.scene._atmosphere.falls[0]
        seconds = life * .45 - phase + life + 3
        self.image(seconds)
        before = work.positions[fall].mean(axis=0)
        self.image(seconds + .17)
        after = work.positions[fall].mean(axis=0)
        self.assertLess(after[1], before[1])
        self.frame.resize(80, 28)
        image = self.image(6.25)
        self.assertEqual((len(image[0]), len(image)), (80, 28))
        self.assertGreater(self.owners("title").sum(), 20)
        self.assertTrue(all(" " <= char <= "~" for row in image for char, *_ in row))

    def test_cli_captures_repeatable_ansi_and_text(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bouquet.ans"
            args = ["--animation", "rose-bouquet", "--quality", "medium", "--time", "6.25",
                    "--columns", "80", "--rows", "28", "--capture"]
            self.assertEqual(main([*args, str(path)]), 0)
            first = path.read_bytes()
            self.assertIn(b"38;2;", first)
            self.assertEqual(main([*args, str(path)]), 0)
            self.assertEqual(first, path.read_bytes())
            text = path.with_suffix(".txt")
            self.assertEqual(main([*args, str(text)]), 0)
            self.assertEqual(len(text.read_bytes().splitlines()), 28)

    def test_shared_group_packing_and_radial_bend(self):
        cloud = sphere(samples=(8, 5))
        work, groups = assemble_point_groups((("first", cloud), ("second", cloud)))
        start = len(cloud.positions)
        self.assertEqual(groups["second"], slice(start, 2*start))
        work.evaluate(0, warp=lambda p, _: radial_bend(p, .5, 1.3, .22), region=groups["second"])
        np.testing.assert_array_equal(work.positions[groups["first"]], cloud.positions)
        np.testing.assert_allclose(work.positions[groups["second"], 0], cloud.positions[:, 0] * .5)
        with self.assertRaises(ValueError):
            assemble_point_groups((("dup", cloud), ("dup", cloud)))
