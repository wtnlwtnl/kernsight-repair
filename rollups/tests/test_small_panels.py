"""Independent finite checks for joint P/W/T repeat choices."""

import itertools
import random
import unittest

from decisions import Cost
from small_panels import exceeds, point, range_gain, score, summarize


def fixed(x):
    return Cost(x, x, x)


def enumerate_gain(table, bp):
    """Enumerate actual observations per key, keeping P shared throughout."""

    def outcomes(row):
        things = set()
        for base, whole, *members in itertools.product(*row):

            def passed(x, base=base):
                return x > base and 10000 * x >= (10000 + bp) * base

            things.add(tuple(passed(whole) and passed(x) for x in members))
        return things

    possible = []
    for state in itertools.product(*[outcomes(key) for key in table]):
        union = sum(max(key) for key in state)
        best = max(sum(values) for values in zip(*state, strict=True))
        possible.append(union - best)
    return min(possible), max(possible)


class Panel(unittest.TestCase):
    def test_threshold_equality(self):
        self.assertTrue(exceeds(1002, 1000, 20))
        self.assertFalse(exceeds(1001, 1000, 20))
        self.assertFalse(exceeds(1000, 1000, 0))
        self.assertTrue(exceeds(1001, 1000, 0))

    def test_joint_baseline(self):
        # Two identical T results can both pass or both fail, never disagree.
        key = [Cost(1000, 1000, 1001), fixed(1500), fixed(1002), fixed(1002)]
        self.assertEqual(range_gain([key, key], 20), (0, 0))

    def test_mask_out_when_whole_does_not_recur(self):
        keys = [[fixed(x) for x in r] for r in [(1000, 1010, 1300, 1000), (1000, 999, 900, 1100)]]
        whole, hits = point(keys, 20)
        self.assertEqual(whole, [True, False])
        self.assertEqual(score(hits), (1, 1, 0))
        self.assertEqual(range_gain(keys, 20), (0, 0))
        keys[1][1] = Cost(999, 1002, 1010)
        self.assertEqual(score(point(keys, 20)[1]), (1, 2, 1))
        self.assertEqual(range_gain(keys, 20), (0, 1))

    def test_interior_parent_can_change_which_member_matches(self):
        mixed = [Cost(980, 1000, 1020), fixed(1050), fixed(999), fixed(1010)]
        fixed_key = [fixed(x) for x in [1000, 1050, 1200, 990]]
        self.assertEqual(range_gain([mixed, fixed_key], 20), (0, 1))
        for endpoint in [980, 1020]:
            mixed[0] = fixed(endpoint)
            self.assertEqual(range_gain([mixed, fixed_key], 20), (0, 0))

    def test_summarize_keeps_only_fixed_panels(self):
        row = dict(subset="all", bp=20, keys=3, whole=2, eligible=1)
        complete = dict(**row, coverage="complete", gain=1, range_low=0, range_high=1)
        missing = dict(**row, coverage="absent", gain=0, range_low=0, range_high=0)
        totals = list(summarize([complete, missing, dict(complete, subset="distinct")]))
        all_panels, full, absent = totals
        self.assertEqual([r["events"] for r in totals], [2, 1, 1])
        self.assertEqual(all_panels["keys"], 6)
        self.assertEqual((full["gain"], absent["gain"]), (1, 0))
        self.assertEqual((all_panels["positive_min"], all_panels["positive_max"]), (0, 1))

    def test_random_exhaustive(self):
        rng = random.Random(167442)
        for _ in range(95):
            n = rng.randint(2, 4)
            rows = [
                [Cost(*sorted(rng.randint(985, 1015) for _ in range(3))) for _ in range(n + 2)]
                for _ in range(rng.randint(1, 4))
            ]
            bp = rng.choice([0, 10, 20, 50])
            self.assertEqual(range_gain(rows, bp), enumerate_gain(rows, bp))
            lo, hi = range_gain(rows, bp)
            self.assertTrue(lo <= score(point(rows, bp)[1])[2] <= hi)
