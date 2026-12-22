"""An intersection is a joint count on fixed tasks, never the smaller marginal count."""

import unittest
from fractions import Fraction
from types import SimpleNamespace

from alignment import clears, contrast, paired, read_counter, target_on_arm, trial
from records import ARM, X86, Obs


class Carryover(unittest.TestCase):
    def test_strict_and_relative_to_each_denominator(self):
        a = dict(p=trial(8000), a=trial(10000), w=trial(8016), b=trial(10020))
        self.assertEqual(contrast(a), Fraction(1, 500))
        self.assertEqual(clears(contrast(a), 20), 1)
        a["a"] = trial(10001)
        self.assertEqual(clears(contrast(a), 20), 0)
        a["b"] = trial(10001)
        self.assertEqual(clears(contrast(a), 0), 0)
        self.assertIsNone(clears(None, 0))

    def test_range_requires_all_combinations(self):
        a = dict(p=(10, 12, 13), a=trial(11), b=(12, 14, 14), w=trial(15), c=trial(12))
        self.assertGreater(contrast(a), 0)
        self.assertEqual(contrast(a, "range"), Fraction(-1, 13))
        self.assertEqual(contrast(a, "range", ("bc",)), 0)

    def test_counter_keeps_flags_distinct(self):
        a = Obs(100, 103, False, 0.05)
        b = Obs(100, 106, True, 0.05)
        points, flagged = read_counter(b, a, b)
        self.assertEqual(flagged, 1)
        self.assertEqual(clears(contrast(points), 50), 1)
        self.assertEqual(read_counter(b, b, b)[1], 0)
        self.assertEqual(read_counter(b, None, b), (None, None))
        with self.assertRaises(ValueError):
            read_counter(a, a, b._replace(a=101))

    def test_arm_alignment_rejects_thread_change(self):
        def cell(target, threads=1):
            return dict(
                benchmark="same",
                profile="opt",
                scenario="full",
                backend="llvm",
                target=target,
                frontend_threads=threads,
            )

        e = SimpleNamespace(whole={1: None, 2: None}, cells={1: cell(X86), 2: cell(ARM, 4)})
        self.assertIsNone(target_on_arm(e, 1))
        e.cells[2] = cell(ARM)
        self.assertEqual(target_on_arm(e, 1), 2)
        e.cells[3] = cell(ARM)
        e.whole[3] = None
        with self.assertRaises(ValueError):
            target_on_arm(e, 1)

    def test_comparable_rows_only(self):
        pairs = [(1, 0), (0, 1), (1, 1), (1, None), (None, 1), (1, 1)]
        obs = [dict(x=x, y=y, benchmark="a", event=i) for i, (x, y) in enumerate(pairs)]
        p = paired(obs, "x", "y")
        self.assertEqual(
            [p[k] for k in ("paired", "missing", "p00", "p01", "p10", "p11")], [4, 2, 0, 1, 1, 2]
        )
        self.assertEqual(p["intersection"], "2 5")
        self.assertEqual(p["names_both"], 1)


if __name__ == "__main__":
    unittest.main()
