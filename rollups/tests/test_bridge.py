"""Finite checks for paired direction and coverage decisions."""

import unittest
from unittest.mock import patch

import bridge_results as br
from decisions import Cost


def point(n):
    return Cost(n, n, n)


class Comparison(unittest.TestCase):
    def test_sides(self):
        p = point(100_000)
        row = {"parent": "10000", "max_unflagged_delta": "20"}
        self.assertFalse(br.passes(p, p, "positive", False, row))
        x = Cost(100199, 100200, 100201)
        self.assertTrue(br.passes(x, p, "20bp", False, row))
        self.assertFalse(br.passes(x, p, "20bp", True, row))
        self.assertFalse(br.passes(x, p, "cutoff", False, row))
        self.assertTrue(br.passes(point(x.high), p, "cutoff", True, row))
        self.assertFalse(br.passes(x, Cost(100000, 100010, 100199), "positive", True, row))

    def test_cross_extremes(self):
        x, p = Cost(10, 15, 25), Cost(20, 24, 25)
        y = br.effect(x, p)
        self.assertEqual(y["direction"], -1)
        self.assertEqual(y["always_lower"], 0)
        series = [10000 * (a - b) / b for a in x for b in p]
        self.assertEqual((y["low_bp"], y["high_bp"]), (min(series), max(series)))

    def test_shared_best_and_action_filter(self):
        meta, values = {}, {}
        for k, (w, hits) in enumerate([(101, "a"), (100, "b"), (101, "ab")]):
            meta[k] = dict(signs="+..." if k < 2 else "++..")
            panel = dict(p=point(100), w=point(w))
            panel.update({c: point(100 + (c in hits)) for c in "abcd"})
            values[k] = {"ci": panel}
        with patch.object(br, "META", meta):
            fixed = br.classify(values, meta.keys(), "ci", "positive", False, False)
            joint = br.classify(values, meta.keys(), "ci", "positive", False, True)
        self.assertEqual((fixed["excess"], joint["excess"]), (1, 0))
        self.assertEqual((fixed["retained"], fixed["lost"], fixed["new"]), (3, 1, 1))
        self.assertEqual((joint["retained"], joint["lost"], joint["new"]), (3, 1, 0))
        self.assertEqual((joint["used"], joint["best"], joint["union"]), (2, 2, 2))

    def test_empty_condition(self):
        x = {"ci": {c: point(20) for c in br.ROLES}}
        with patch.object(br, "META", {7: dict(signs="++++")}):
            r = br.classify({7: x}, [7], "ci", "20bp", True, True)
        self.assertEqual((r["used"], r["best"], r["union"], r["lost"]), (0, 0, 0, 4))
