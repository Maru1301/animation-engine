import unittest

import numpy as np

from ascii_engine.visibility import far_to_near, stamp_ordered


class VisibilityTests(unittest.TestCase):
    def test_order_matches_authored_default_sort_for_both_depth_dtypes(self):
        for dtype in (np.float32, np.float64):
            adjacent = np.nextafter(dtype(1), dtype(2))
            storage = np.resize(np.array([1, .5, 1, adjacent, -.0, .0, -2., 1, 3], dtype), 144)
            for depth in (storage[::2], storage[::-2], storage[:1], storage[:0]):
                before = depth.tobytes()
                # Rose's sort sees the original depth before its near test.
                expected = np.argsort(-depth)
                actual = far_to_near(depth)
                self.assertEqual((actual.dtype, actual.shape, actual.tobytes()),
                                 (expected.dtype, expected.shape, expected.tobytes()))
                self.assertEqual(depth.tobytes(), before)

    def test_rose_unscreened_nonfinite_sort_uses_numpy_policy(self):
        depth = np.array([3., np.nan, np.inf, -np.inf, -0.0, +0.0, np.nan], np.float32)
        np.testing.assert_array_equal(far_to_near(depth), np.argsort(-depth))

    def test_flat_stamp_preserves_duplicate_winners_and_sentinel(self):
        depth = np.array([.5, 1., 1., 1., np.nextafter(1., .5), .5, 2.])
        cells = np.array([3, 3, 4, 4, 4, 3, 3])
        slots = np.full(8, -1)
        indices = np.argsort(-depth)
        expected = slots.copy()
        expected[cells[indices]] = indices
        self.assertIsNone(stamp_ordered(slots, cells[far_to_near(depth)], far_to_near(depth)))
        np.testing.assert_array_equal(slots, expected)
        np.testing.assert_array_equal(slots[[0, 1, 2, 5, 6, 7]], -1)

    def test_tuple_stamp_updates_caller_view_and_keeps_attribute_alignment(self):
        depth = np.resize(np.array([1., 3., 1., 2., 1.], np.float32), 67)
        rows = np.arange(depth.size) % 2
        cols = np.arange(depth.size) % 3
        order = far_to_near(depth)
        places = (rows[order], cols[order])
        backing = np.full((6, 8), -1)
        view = backing[::2, ::2]
        stamp_ordered(view, places, order)
        expected = np.full(view.shape, -1)
        old_order = np.argsort(-depth)
        expected[rows[old_order], cols[old_order]] = old_order
        np.testing.assert_array_equal(view, expected)
        np.testing.assert_array_equal(backing[1::2], -1)
        np.testing.assert_array_equal(backing[:, 1::2], -1)
        source = np.column_stack((1000 + np.arange(depth.size), 3000 + np.arange(depth.size),
                                  32 + np.arange(depth.size)))
        selected = view >= 0
        attributes = np.full((*view.shape, 3), -1)
        stamp_ordered(attributes, places, source[order])
        np.testing.assert_array_equal(attributes[selected], source[view[selected]])
        np.testing.assert_array_equal(attributes[~selected], -1)

    def test_empty_and_single_stamp_into_prefilled_buffer(self):
        destination = np.full((2, 3), -17)
        empty = np.array([], dtype=int)
        stamp_ordered(destination, (empty, empty), empty)
        np.testing.assert_array_equal(destination, -17)
        stamp_ordered(destination, (np.array([1]), np.array([2])), np.array([5]))
        np.testing.assert_array_equal(destination, [[-17, -17, -17], [-17, -17, 5]])


if __name__ == "__main__":
    unittest.main()
