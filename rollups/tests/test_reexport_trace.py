"""Pair raw totals with complete function vectors, including the unresolved remainder."""

import unittest
from collections import Counter

from reexport_trace import account, by_total, classify


class Trace(unittest.TestCase):
    def test_complete_process_at_median(self):
        # The median for each label separately would give total 21, not 25.
        rows = [
            Counter({"rustc_resolve::a": 20, "other": 10}),
            Counter({"rustc_resolve::a": 3, "other": 12}),
            Counter({"rustc_resolve::a": 9, "other": 16}),
        ]
        baseline = [Counter({"rustc_resolve::a": 4, "other": 12, "???": 1})] * 3
        self.assertEqual(by_total(rows), 2)
        areas, ranks = account(rows, baseline)
        d = {r["area"]: r for r in areas}
        self.assertEqual(
            [d[k]["change"] for k in ("total", "resolver", "unknown", "other")], [8, 5, -1, 4]
        )
        self.assertEqual(d["resolver"]["same_half"], 1)
        self.assertEqual((d["resolver"]["low"], d["resolver"]["high"]), (-1, 16))
        self.assertEqual(ranks[0]["label"], "rustc_resolve::a")
        self.assertEqual(ranks[-1]["label"], "???")
        self.assertEqual(ranks[-1]["direction"], "decrease")

    def test_opposite_sign_and_zero(self):
        a = [Counter({"rustc_resolve::x": 2, "z": 11})] * 3
        b = [Counter({"rustc_resolve::x": 10, "z": 1})] * 3
        areas, _ = account(a, b)
        self.assertEqual(areas[1]["same_half"], 0)
        areas, ranks = account(a, a)
        self.assertFalse(ranks)
        self.assertTrue(all(row["same_half"] == 0 for row in areas))

    def test_classification(self):
        self.assertEqual(classify("???"), "unknown")
        self.assertEqual(classify("???:address"), "unknown")
        self.assertEqual(classify("rustc_metadata::load"), "other")
        self.assertEqual(classify("<rustc_resolve[hash]::Type>::new"), "resolver")
