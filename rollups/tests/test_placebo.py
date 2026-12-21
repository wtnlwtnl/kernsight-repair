"""Finite examples for the within-compiler diagnostic and shared-parent effect."""

import unittest
from itertools import product

from placebo import cross_case, null_case


class PlaceboTests(unittest.TestCase):
    def test_no_signal_with_all_equal(self):
        r = null_case([4, 4, 4], 0)
        self.assertFalse(any(r.values()))

    def test_strict_and_boundary(self):
        self.assertEqual(null_case([10, 10, 15], 0)["both_out_of_6"], 0)
        a = null_case([10000, 10020, 10030], 20)
        self.assertEqual(a["any_both"], 1)
        self.assertEqual(a["single_out_of_6"], 2)
        self.assertEqual(a["both_out_of_6"], 2)
        self.assertEqual(a["first_both"], 1)
        self.assertEqual(null_case([10000, 10020, 10030], 21)["any_both"], 0)
        self.assertEqual(null_case([10030, 10020, 10000], 20)["first_both"], 0)

    def test_common_low_value(self):
        r = cross_case([1, 3, 3], [2, 2, 2], [2, 2, 2], 0)
        self.assertEqual(r["both_out_of_27"], 9)
        self.assertEqual(r["independent_out_of_81"], 9)
        self.assertEqual(r["sharing_excess_out_of_81"], 18)
        self.assertEqual((r["first_both"], r["median_both"], r["range_both"]), (1, 0, 0))

    def test_enumerate_all_binary_outcomes(self):
        for picks in product([10000, 10020], repeat=9):
            p, w, b = picks[:3], picks[3:6], picks[6:]
            for threshold in (0, 20, 50):
                r = cross_case(p, w, b, threshold)
                self.assertGreaterEqual(r["sharing_excess_out_of_81"], 0)
                self.assertGreaterEqual(r["median_both"], r["range_both"])
                if threshold > 20 or len(set(p)) == 1:
                    self.assertEqual(r["sharing_excess_out_of_81"], 0)
