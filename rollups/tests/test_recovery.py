"""Check exact ratio comparisons and missing or unmatched measurements."""

import math
import unittest

from recovery import analyze, offsets


def item(group="target", cell=5, j=1210, k=1100):
    return dict(
        label="x",
        group=group,
        initial_parent=1000,
        initial_whole=1210,
        initial_member=1400 if group == "target" else 1000,
        member_sign=int(group == "target"),
        action_base=j,
        action_value=k,
        action_sign=None if j is None or k is None else -1 if j > k else 0,
        cell=cell,
    )


class Recovery(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(offsets(100, 121, 11, 10), (1, 0))
        self.assertEqual(offsets(100, 121, 121, 100), (1, 1))
        self.assertEqual(offsets(100, 121, 100, 101), (0, 0))
        p = 10**26
        self.assertEqual(offsets(100, 121, 11 * p - 1, 10 * p), (0, 0))
        with self.assertRaises(ValueError):
            offsets(100, 90, 100, 70)

    def test_log_comparison(self):
        for w in range(122, 193):
            for j in [9870, 12345]:
                for k in range(7500, 12500, 271):
                    before, after = math.log(w / 121), math.log(j / k)
                    self.assertEqual(offsets(121, w, j, k), (after >= before / 2, after >= before))

    def test_drift_and_missing(self):
        initial = [item(), item("other", 6, 1213, 1100), item("unmatched", 7, None, None)]
        pairs, summary = analyze(initial)
        self.assertEqual([r["half"] for r in pairs], [1, 0, 1, None])
        self.assertEqual([r["low_drift"] for r in pairs], [1, 1, 0, None])
        all_keys = [r for r in summary if r["group"] == "all" and r["ref"] == "whole"]
        self.assertEqual([r["missing"] for r in all_keys], [1, 1])
        self.assertEqual([r["included"] for r in all_keys], [2, 1])
        self.assertEqual([r["half_flagged"] for r in all_keys], [2, 1])
        with self.assertRaises(ValueError):
            analyze([item("other", 8, 1210, None)])


if __name__ == "__main__":
    unittest.main()
