"""Exact-threshold and documentation tests for the separate #162859 source attempt."""

import unittest

from decisions import Cost
from reexport_cases import AUX, PRIMARY, cases, chain, document
from reexport_results import ALERTS, PROTECTED, decisions, shift, verify_lock


class Reexports(unittest.TestCase):
    def test_source_and_example_lock(self):
        verify_lock()
        fixtures = list(cases())
        self.assertEqual(len({case.name for case in fixtures}), 14)
        self.assertEqual(sum(bool(case.summary) for case in fixtures), 10)
        self.assertEqual(sum(len(case.sources) for case in fixtures), 52)
        example = chain(6, True)
        self.assertEqual(example.symbol, "Renamed7")
        self.assertEqual(example.summary.split(), [f"step{i}" for i in range(7, 0, -1)] + ["origin"])
        row = dict(
            entries=[example.symbol], links=["struct.Renamed7.html"], summaries=[example.summary]
        )
        self.assertTrue(document(example, row))
        self.assertFalse(document(example, row | dict(summaries=["step7 origin"])))
        self.assertFalse(document(example, row | dict(links=["struct.Type.html"])))

    def test_uses_two_references_and_exact_limits(self):
        # Fail relative to P on an improvement key, yet pass relative to W.
        p = dict.fromkeys(ALERTS + PROTECTED, Cost(10000, 10000, 10000))
        w = dict.fromkeys(ALERTS + PROTECTED, Cost(20000, 20000, 20000))
        candidate = dict.fromkeys(ALERTS, Cost(10020, 10020, 10020))
        candidate.update(dict.fromkeys(PROTECTED, Cost(20040, 20040, 20041)))
        self.assertEqual(shift(10020, 10000), 20)
        state = {PRIMARY: candidate, "borrow": {k: candidate[k] for k in AUX}}
        tests = [dict(label=PRIMARY, tested=1), dict(label="borrow", tested=0)]
        _, summary = decisions(state, p, w, tests)
        self.assertTrue(
            all(r["scope"] == "control" and r["both"] == 0 for r in summary if r["label"] == "borrow")
        )
        rows = {
            r["mode"]: r for r in summary if r["scope"] == "protected" and r["tolerance"] == "0.2%"
        }
        self.assertEqual(rows["median"]["both"], 1)
        self.assertEqual(rows["range"]["both"], 0)
        self.assertEqual(set(map(int, rows["range"]["failed"].split())), set(PROTECTED))
