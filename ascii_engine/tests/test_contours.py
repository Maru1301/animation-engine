import unittest

import numpy as np

from ascii_engine.visibility.contours import beyond_depth_gap, occupied_other_part, outline_letter, part_depth_neighbor


class ContourTests(unittest.TestCase):
    def test_neighbor_uses_padding_at_every_border_and_returns_views(self):
        for rows, cols in ((3, 4), (1, 4), (3, 1), (1, 1)):
            part = np.arange(rows * cols, dtype=np.int32).reshape(rows, cols)
            depth = (part * .25).astype(np.float32)
            pp = np.pad(part, 1, constant_values=-1)
            pd = np.pad(depth, 1, constant_values=99)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, 1), (1, -1), (1, 1), (-1, -1)):
                neighbor, distance = part_depth_neighbor(pp, pd, rows, cols, dy, dx)
                for row, col in ((0, 0), (rows - 1, cols - 1), (0, cols - 1), (rows - 1, 0)):
                    r, c = row + dy, col + dx
                    inside = 0 <= r < rows and 0 <= c < cols
                    self.assertEqual(neighbor[row, col], part[r, c] if inside else -1)
                    self.assertEqual(distance[row, col], depth[r, c] if inside else 99)
                self.assertTrue(np.shares_memory(neighbor, pp))
                self.assertTrue(np.shares_memory(distance, pd))
                self.assertEqual(neighbor.dtype, pp.dtype)
                self.assertEqual(distance.dtype, pd.dtype)

    def test_occupied_other_part_preserves_boolean_priority(self):
        part = np.array([[-1, 1, 2], [2, 0, 1]], np.int32)
        neighbor = np.array([[-1, -1, 1], [2, 0, 0]], np.int32)
        result = occupied_other_part(neighbor, part)
        self.assertEqual(result.dtype, np.dtype(bool))
        np.testing.assert_array_equal(result, [[False, False, True], [False, False, True]])
        self.assertFalse(occupied_other_part(np.full((2, 3), -1), part).any())
        self.assertFalse(occupied_other_part(part, part).any())

    def test_depth_comparison_keeps_original_strict_threshold_and_dtype(self):
        for dtype in (np.float32, np.float64):
            for gap in (.035, .12):
                z = np.full(5, 2, dtype)
                threshold = (z + gap)[0]
                n = np.array([z[0], np.nextafter(threshold, dtype(-np.inf)), threshold,
                              np.nextafter(threshold, dtype(np.inf)), dtype(np.inf)], dtype)
                actual = beyond_depth_gap(n, z, gap)
                self.assertEqual(actual.dtype, np.dtype(bool))
                np.testing.assert_array_equal(actual, [False, False, False, True, True])

    def test_directional_glyph_precedence_at_strict_axis_and_sign_ties(self):
        gx = np.array([0, 3, 1, 1, 2, -2, -1, -1, 1, 1], np.float32)
        gy = np.array([0, 1, 3, -3, 1, 1, -2, 2, 1, -1], np.float32)
        result = outline_letter(gx, gy)
        expected = np.array([ord(c) - 32 for c in ("+", "|", "_", "-", "/", "\\", "/", "\\", "/", "\\")])
        self.assertEqual(result.dtype, expected.dtype)
        np.testing.assert_array_equal(result, expected)


if __name__ == "__main__":
    unittest.main()
