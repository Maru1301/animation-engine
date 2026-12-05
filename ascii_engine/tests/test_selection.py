import unittest

import numpy as np

from ascii_engine.glyphs.selection import build_pool_table, coordinate_hash, phased_variants, quantize_pool


class GlyphSelectionTests(unittest.TestCase):
    def test_pool_order_repetition_spaces_and_truncation(self):
        rows = ("1il!;:", "rtfjcvxz=+", "aeoun0{}[]<>", "08B$#&%Q", "    . ", "abcdefghijklmnop")
        expected = ("1il!;:1il!;:", "rtfjcvxz=+rt", "aeoun0{}[]<>", "08B$#&%Q08B$",
                    "    .     . ", "abcdefghijkl")
        table = build_pool_table(rows)
        self.assertEqual(table.shape, (6, 12))
        self.assertEqual(table.dtype, np.dtype(int))
        self.assertEqual(tuple("".join(chr(32 + i) for i in row) for row in table), expected)

    def test_quantize_native_integer_and_adjacent_thresholds(self):
        for dtype in (np.float32, np.float64):
            with self.subTest(dtype=dtype):
                thresholds = np.array([0, 1, 2, 3], dtype=dtype)
                brightness = np.vstack((np.nextafter(thresholds, dtype(-np.inf)), thresholds,
                                        np.nextafter(thresholds, dtype(np.inf))))
                original = brightness.copy()
                actual = quantize_pool(brightness)
                self.assertEqual(actual.dtype, np.dtype(int))
                np.testing.assert_array_equal(actual, [[0, 0, 1, 2], [0, 1, 2, 3], [0, 1, 2, 3]])
                np.testing.assert_array_equal(brightness, original)
                np.testing.assert_array_equal(quantize_pool(np.array([-20, -1.2, -.8, 8], dtype=dtype)),
                                              [0, 0, 0, 3])

    def test_coordinate_hash_has_original_axes_shape_and_native_dtype(self):
        hashes = coordinate_hash(238, 157)
        self.assertEqual(hashes.shape, (238, 157))
        self.assertEqual(hashes.dtype, np.dtype(int))
        for row, col in ((0, 0), (0, 1), (1, 0), (100, 50), (237, 156)):
            self.assertEqual(hashes[row, col], (row * 7919 + col * 104729) % 9973)

    def test_signed_overflow_and_timestamps_on_both_sides_of_boundary(self):
        top = np.iinfo(int).max
        hashes = np.array([[0, 11, 1, top - 2, top]], dtype=int)
        before = np.nextafter(1.0, -np.inf)
        after = np.nextafter(1.0, np.inf)
        for timestamp in (before, 1.0, after, 1.0, 0.1, -0.4):
            expected = (hashes + (timestamp * 4 + hashes % 11).astype(int)) % 12
            actual = phased_variants(hashes, timestamp, 4)
            self.assertEqual(actual.dtype, np.dtype(int))
            np.testing.assert_array_equal(actual, expected)
            self.assertTrue(np.all((0 <= actual) & (actual < 12)))
        self.assertEqual(phased_variants(hashes, before, 4)[0, 0], 3)
        self.assertEqual(phased_variants(hashes, 1.0, 4)[0, 0], 4)
        self.assertEqual(phased_variants(np.array([0]), 2.0, 1.5)[0], 3)


if __name__ == "__main__":
    unittest.main()
