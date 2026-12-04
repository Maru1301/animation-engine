"""Visual and animation regressions for the shared-renderer Christmas scene."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from terminal_animation.__main__ import main
from terminal_animation.animations.christmas_m4 import ChristmasSceneM4
from terminal_animation.framebuffer import Framebuffer
from terminal_animation.graphics3d.ascii import np

if np is not None:
    from terminal_animation.animations.christmas_m4_geometry import GROWTH_SECONDS
    from terminal_animation.graphics3d.deform import PointWorkspace, Transform
    from terminal_animation.graphics3d.geometry import sphere


@unittest.skipIf(np is None, "The shared point renderer requires NumPy")
class ChristmasM4Tests(unittest.TestCase):
    def setUp(self):
        self.scene = ChristmasSceneM4(quality="medium", adaptive=False)
        self.frame = Framebuffer(144, 44)

    def pixels(self, seconds):
        self.scene.render_at(self.frame, seconds)
        return tuple(tuple(row) for row in self.frame.rows())

    def owner_count(self, region):
        owners = self.scene._renderer._owners
        return np.count_nonzero((owners >= region.start) & (owners < region.stop))

    def test_growth_increases_canopy_coverage_and_frames_seek_deterministically(self):
        early = self.pixels(1.25)
        tree = self.scene._regions["tree"]
        initial = self.owner_count(tree)
        self.assertGreater(initial, 15)
        self.assertEqual(self.owner_count(self.scene._regions["star"]), 0)
        self.assertTrue(all(self.owner_count(self.scene._regions[i]) == 0
                            for i in range(len(self.scene._letters))))

        late = self.pixels(GROWTH_SECONDS)
        self.assertGreater(self.owner_count(tree), 2 * initial)
        self.assertGreater(self.owner_count(self.scene._regions["star"]), 10)
        self.assertNotEqual(early, late)

        self.pixels(3.8)  # Exercise the active warm wave before seeking back.
        self.assertEqual(early, self.pixels(1.25))
        self.assertEqual(late, self.pixels(GROWTH_SECONDS))

    def test_projected_motion_and_greeting_occlusion(self):
        scene = self.scene
        self.pixels(GROWTH_SECONDS)
        tree = scene._regions["tree"]
        letters = [scene._regions[i] for i in range(len(scene._letters))]
        middle = letters[len(letters) // 2]
        self.assertTrue(all(self.owner_count(region) for region in letters))
        before = scene._work.positions.copy()
        self.pixels(GROWTH_SECONDS + .12)
        after = scene._work.positions

        # Test actual projected motion, away from near-hemisphere edge foreshortening.
        candidates = (before[tree, 2] > 1.2) & (np.abs(before[tree, 0]) < .65)
        self.assertGreater(np.count_nonzero(candidates), 40)
        project = scene._camera.project_points
        near_x = project(after[tree][candidates])[:, 0] - project(before[tree][candidates])[:, 0]
        self.assertLess(np.median(near_x), 0)
        near_letter = project(after[middle].mean(axis=0)[None, :])[0, 0]
        self.assertLess(near_letter, project(before[middle].mean(axis=0)[None, :])[0, 0])

        rear_time = GROWTH_SECONDS + 9
        self.pixels(rear_time)
        behind = project(scene._work.positions[middle].mean(axis=0)[None, :])[0, 0]
        obscured = sum(self.owner_count(region) for region in letters)
        scene._work.positions[tree] = (0, 0, 30)
        scene._renderer.render(scene._work, scene._camera, self.frame, seconds=rear_time)
        unobscured = sum(self.owner_count(region) for region in letters)
        self.assertGreater(unobscured, 20)
        self.assertLess(obscured, .86 * unobscured)

        self.pixels(rear_time + .12)
        rear_letter = project(scene._work.positions[middle].mean(axis=0)[None, :])[0, 0]
        self.assertGreater(rear_letter, behind)

    def test_snow_and_sparks_share_depth_while_scene_resizes(self):
        self.pixels(3.8)
        regions = self.scene._regions
        self.assertGreater(self.owner_count(regions["spark"]), 3)
        self.assertGreater(self.owner_count(regions["snow"]), 8)
        self.frame.resize(80, 28)
        pixels = self.pixels(GROWTH_SECONDS)
        self.assertEqual((len(pixels[0]), len(pixels)), (80, 28))
        self.assertTrue(all(" " <= char <= "~" for row in pixels for char, *_ in row))
        letters = (regions[i] for i in range(len(self.scene._letters)))
        self.assertTrue(all(self.owner_count(region) for region in letters))

    def test_cli_capture_at_a_fixed_time(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "christmas-m4.txt"
            args = ["--animation", "christmas-m4", "--quality", "medium", "--capture", str(path),
                    "--time", "4.8", "--columns", "80", "--rows", "28"]
            self.assertEqual(main(args), 0)
            first = path.read_bytes()
            self.assertEqual(main(args), 0)
            self.assertEqual(first, path.read_bytes())
            self.assertEqual(len(first.splitlines()), 28)

    def test_workspace_transforms_and_restores_only_requested_region(self):
        source = sphere(samples=(8, 5))
        work = PointWorkspace(source)
        selected = slice(2, 7)
        pose = Transform.from_pose(translation=(0, 3, 0), scale=2)
        work.evaluate(1, transform=pose, region=selected)
        np.testing.assert_allclose(work.positions[selected], source.positions[selected] * 2 + (0, 3, 0))
        np.testing.assert_array_equal(work.positions[7:], source.positions[7:])
        work.evaluate(0, region=slice(0, 5))
        np.testing.assert_array_equal(work.positions[:5], source.positions[:5])
        self.assertFalse(np.array_equal(work.positions[5:7], source.positions[5:7]))
