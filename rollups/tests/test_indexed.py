"""Checks on hypothetical missing outcomes and the two workload partitions."""

import itertools as it
import unittest

from decisions import Cost
from indexed_history import envelope, workloads
from indexed_results import direction, verify_lock
from records import ROOT, rows
from transfer_inputs import BASE


class MatchedChanges(unittest.TestCase):
    def test_all_completions(self):
        for n in (2, 3):
            for m in (1, 2):
                for values in it.product((None, 0, 1), repeat=n + m):
                    raw = [
                        dict(present=int(v is not None), down="" if v is None else v) for v in values
                    ]
                    d = envelope(raw[:n], raw[n:])
                    completions = it.product(*[(0, 1) if v is None else (v,) for v in values])
                    shifts = [100 * (sum(w[:n]) / n - sum(w[n:]) / m) for w in completions]
                    self.assertAlmostEqual(min(shifts), d["low_pp"])
                    self.assertAlmostEqual(max(shifts), d["high_pp"])

    def test_contrasts(self):
        verify_lock()
        for lo in range(499, 502):
            for hi in range(500, 503):
                a = Cost(lo, lo + 1, lo + 2)
                b = Cost(hi - 2, hi - 1, hi)
                for bp in (0, 10, 20, 50, 100):
                    truth = []
                    for x, y in it.product(a, b):
                        truth.append(
                            0 if x == y or abs(x - y) * 10000 < bp * y else (1 if x > y else -1)
                        )
                    self.assertEqual(direction(a, b, bp, False), truth[4])
                    self.assertEqual(
                        direction(a, b, bp, True), truth[0] if len(set(truth)) == 1 else 0
                    )

    def test_crossing(self):
        menu = list(rows(BASE / "menu.csv"))
        matched = [r for r in menu if "164217" in r["matches"].split()]
        self.assertEqual(len(matched), 35)
        # One extra match also has another non-leading match.
        self.assertEqual(sum("165458" in r["matches"].split() for r in matched), 4)
        self.assertEqual(sum(len(r["matches"].split()) == 1 for r in matched), 30)
        cheap = {int(r["cell"]) for r in matched if int(r["parent"]) <= 10**9}
        later = {int(r["cell"]) for r in rows(ROOT / "controls/166613/menu.csv")}
        self.assertEqual(set(workloads()), cheap | later)
