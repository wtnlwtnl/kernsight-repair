"""Unit checks for snapshot accounting and coupled treatment contrasts."""

import itertools
import unittest

from decisions import Cost
from site_inputs import fixtures, sha, split_output, validated
from site_results import RECORD, ROLES, effects


class SiteTests(unittest.TestCase):
    def test_fixtures(self):
        programs = fixtures()
        self.assertEqual(15, len(programs))
        self.assertEqual({k: sha(v) for k, v in programs.items()}, RECORD["fixture"])
        self.assertEqual(programs["one-614"].count(b"u8,"), 614)
        self.assertEqual(programs["two-64"].count(b"1,"), 64)
        self.assertEqual(programs["repeat-4-0"].count(b"x.first"), 8)
        self.assertEqual(programs["repeat-4-1"].count(b"x.first"), 9)

    def test_accounting(self):
        records, stderr = split_output(b"KSR_CHECK_SITES 4 2 7\nmsg\nKSR_CHECK_SITES 0 0 0\n")
        self.assertEqual(stderr, b"msg\n")
        self.assertEqual(
            validated(records), dict(snapshots=2, empty=1, single=2, multiple=2, pairs=7)
        )
        self.assertEqual(validated([])["snapshots"], 0)
        for bad in [[4, 2, 5], [1, 1, 2], [0, 0, 1], [1, 2, 2], [-1, 0, 0], [1.5, 1, 2]]:
            with self.assertRaises(ValueError):
                validated([bad])
        with self.assertRaises(ValueError):
            split_output(b"merged KSR_CHECK_SITES 1 1 1\n")

    def test_both_effects_share_the_same_baseline(self):
        d = dict(
            zip(
                ROLES,
                [Cost(100, 120, 149), Cost(86, 89, 93), Cost(89, 95, 99), Cost(73, 80, 90)],
                strict=True,
            )
        )
        by_name = {x["effect"]: x for x in effects(d)}
        expected = []
        for y, c, s, both in itertools.product(*d.values()):
            actual = y - both
            sum_single = (y - c) + (y - s)
            expected.append(actual - sum_single)
        self.assertEqual(by_name["interaction"]["low"], min(expected))
        self.assertEqual(by_name["interaction"]["high"], max(expected))
        self.assertEqual(by_name["interaction"]["saved"], 40 - 31 - 25)
        self.assertEqual(by_name["inline"]["always20"], 1)
        self.assertEqual(by_name["interaction"]["always_up20"], 0)

    def test_boundary(self):
        d = {k: Cost(1000, 1000, 1000) for k in ROLES}
        d["inline"] = Cost(998, 998, 998)
        self.assertTrue(
            all(x["always20"] for x in effects(d) if x["effect"] in ("inline", "interaction"))
        )
        d["inline"] = Cost(998, 998, 999)
        self.assertFalse(next(x for x in effects(d) if x["effect"] == "inline")["always20"])
