"""Binary combination as an empirically testable hypothesis."""

import unittest
from fractions import Fraction
from itertools import product

from binary_batch import discrepancy, predict, subsets
from decisions import DROPS, LETTERS, Cost, Menu


def menu_with(failure, uncertain=None):
    states = {drop: "".join(str(int(c not in drop)) for c in LETTERS) for drop in DROPS}
    additions = {c: states[LETTERS.replace(c, "")] for c in LETTERS}
    values = {}
    for drop, v in states.items():
        included = set(LETTERS) - set(drop)
        delta = 100 if failure(included) else 0
        spread = 50 if uncertain and uncertain == included else 0
        values[v] = {1: Cost(10000 + delta, 10000 + delta, 10000 + delta + spread)}
    return Menu(values, states[LETTERS], states, additions)


def policy(m):
    data = subsets(m, (1,), {1: Fraction(1, 500)})
    assert len(data["binary_states"]) == 110
    return {r["method"]: r for r in data["binary_removal"] if r["tolerance"] == "0.2%"}


class BinaryTests(unittest.TestCase):
    def test_unobserved(self):
        for rows in product((None, False, True), repeat=4):
            for whole in (True, False):
                possible = [
                    any(y) != whole
                    for y in product(*[(True, False) if r is None else [r] for r in rows])
                ]
                self.assertEqual(
                    discrepancy(whole, True in rows, None in rows), (min(possible), max(possible))
                )

    def test_unique_minimum(self):
        for patterns in product((set(), {1}, {2}, {1, 2}), repeat=4):
            truth = dict(zip(LETTERS, patterns, strict=True))
            failures, required = predict(truth)
            adequate = []
            for drop in DROPS:
                union = {k for c in LETTERS if c not in drop for k in truth[c]}
                self.assertEqual(failures[drop], union)
                if not union:
                    adequate.append(drop)
            self.assertEqual([m for m in adequate if len(m) == len(adequate[0])], [required])

    def test_redundant_explanations_distinct_repairs(self):
        decision = policy(menu_with(lambda s: s.intersection({"A", "B"})))["observed"]
        self.assertEqual(decision["drop"], "AB")
        self.assertEqual(decision["minimum"], 2)
        self.assertTrue(decision["optimal"])

    def test_combination_only(self):
        decision = policy(menu_with(lambda s: {"A", "B"} <= s))["observed"]
        self.assertEqual(decision["minimum"], 1)
        self.assertEqual(decision["edits"], 0)
        self.assertFalse(decision["accepted"])

    def test_cancellation_and_range(self):
        cancelled = policy(menu_with(lambda s: "A" in s and "D" not in s))["observed"]
        self.assertEqual(cancelled["raw_drop"], "A")
        self.assertEqual(cancelled["edits"], 0)
        self.assertTrue(cancelled["optimal"])
        costs = policy(menu_with(lambda s: "A" in s, {"B", "C", "D"}))
        self.assertTrue(costs["observed"]["accepted"])
        self.assertFalse(costs["observed"]["range_pass"])
        self.assertFalse(costs["range"]["accepted"])
