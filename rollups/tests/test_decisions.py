"""Measured finite decisions, additive errors, and subset search."""

import itertools
import unittest
from fractions import Fraction

from decisions import (
    DROPS,
    LETTERS,
    Cost,
    Menu,
    best,
    cost,
    decisions,
    error_summary,
    monotonicity,
)
from search import Oracle, ddmin, greedy, partition, replay, summaries

STATES = {s: "".join("0" if c in s else "1" for c in LETTERS) for s in DROPS}


def table(cube=True, offset=0):
    anchors = {i: STATES[LETTERS.replace(i, "")] if cube else "parent-" + i for i in LETTERS}
    base = STATES[LETTERS] if cube else "parent"
    changes = {i: 10**n for n, i in enumerate(LETTERS)}
    values = {}

    def point(m):
        return {"x": Cost(m - 2, m, m + 2), "saved": Cost(3000, 3000, 3000)}

    replacement = {}
    for s, name in STATES.items():
        values[name] = point(2000 + sum(x for k, x in changes.items() if k not in s))
        if not cube and s.startswith("A"):
            alt = "R" + name[1:]
            replacement[s] = alt
            values[alt] = values[name].copy()
    for c, k in anchors.items():
        values[k] = point(2000 + changes[c])
    values[base] = point(2000)
    values["1111"] = point(3111 + offset)
    return Menu(values, base, STATES, anchors, replacement)


class Decisions(unittest.TestCase):
    def test_measurements(self):
        samples = [dict(repeat=i, instructions=108 - i) for i in range(1, 4)]
        self.assertEqual(cost(samples), Cost(105, 106, 107))
        with self.assertRaises(ValueError):
            cost(samples[:2])

    def test_additive_and_heldout(self):
        for complete, n in ((True, 6), (False, 11)):
            m = table(complete)
            result = list(m.point_errors(("x",)))
            for r in result:
                if r["model"] != "constant":
                    self.assertEqual(r["error_bp"], 0)
                self.assertFalse(r["anchor"] and r["common"])
            summary = list(error_summary(result))
            self.assertEqual([r["n"] for r in summary if r["group"] == "common"], [n] * len(m.models))
            if complete:
                self.assertEqual({r["n"] for r in summary if r["group"] == "two_or_three"}, {10})
            else:
                with self.assertRaises(ValueError):
                    m.predict("remain", "AB", "x")

    def test_signed_effects(self):
        m = table(offset=5)
        self.assertEqual(m.predict("subtract", "AC", "x"), 3015)
        self.assertEqual(m.predict("remain", "AC", "x"), 3010)
        self.assertEqual(m.predict("backout", "AC", "x"), 3005)
        self.assertEqual(m.predict("constant", "AC", "x"), 3116)
        self.assertEqual(m.excesses(("x",), method="subtract")["0000"]["x"], 0)
        self.assertEqual(m.excesses(("x",), method="remain")["1111"]["x"], Fraction(1116, 2000))

    def test_missing_tied_and_self(self):
        m = table(False)
        allowed = {"R000", "0000", "1000"}
        choices, _ = decisions(
            m,
            {"all": ("x",)},
            [("allowed", allowed, (), True), ("none", set(), (), False)],
            transferred={"x": Fraction(0)},
        )
        grouped = {(x["condition"], x["tolerance"], x["method"]): x for x in choices}
        self.assertEqual(grouped["allowed", "0.1%", "observed"]["ties"], "1000")
        self.assertEqual(grouped["allowed", "service", "observed"]["ties"], "0000 R000")
        self.assertEqual(grouped["allowed", "service", "range"]["min_edits"], "none")
        self.assertEqual(grouped["none", "1%", "observed"]["min_edits"], "none")
        complete = table()
        self.assertEqual(complete.excesses(("x",), method="range")["0000"]["x"], 0)
        self.assertEqual(complete.excesses(("x",), ("saved",), method="range")["1111"]["saved"], 0)

    def test_best(self):
        m = table()
        self.assertEqual(best({"1111", "1101"}, m.edits()), (0, ("1111",)))
        self.assertEqual(best(set(), m.edits()), (None, ()))
        self.assertEqual(best({"0111", "1101", "0000"}, m.edits()), (1, ("0111", "1101")))

    def test_spoiled_gain(self):
        m = table()
        m.values[m.whole]["saved"] = Cost(1900, 1900, 1900)
        results, _ = decisions(m, {"x": ("x",)}, [("guarded", set(m.values), ("saved",), False)])
        self.assertTrue(all(r["min_edits"] == "none" for r in results if r["method"] == "observed"))
        self.assertEqual(len(monotonicity(STATES, {"1111"})), 4)


class Search(unittest.TestCase):
    def test_partition(self):
        self.assertEqual(list(partition(LETTERS, 3)), ["AB", "C", "D"])
        self.assertEqual(list(partition("CDB", 2)), ["CD", "B"])

    def test_missing_starts(self):
        for row in summaries(STATES, {"1100"}, "A"):
            self.assertEqual(row["min_edits"], 2)
            self.assertEqual(row["n_solved"], 0)
            self.assertEqual(row["q_low"], 2)
            self.assertEqual(row["adj_violations"], 2)

    def test_non_monotone(self):
        passing = {"1110", "0000", "0110", "0011", "1100"}
        self.assertEqual(len(monotonicity(STATES, passing)), 7)
        for row in summaries(STATES, passing, "D"):
            self.assertEqual(row["n_solved"], 24)
            self.assertEqual(row["first_queries"], 5)
            self.assertEqual(row["all_ties_queries"], 5)
            self.assertTrue(row["n_minimal_size"] < 24)
            self.assertTrue(row["leader_sufficient"])

    def test_all_boolean_oracles(self):
        # Exhaust all 65,536 tables. Orders other than ABCD permute the tables.
        for bits in itertools.product((False, True), repeat=16):
            valid = {k for k, v in zip(STATES.values(), bits) if v}
            for method in (greedy, ddmin):
                oracle = Oracle(STATES, valid)
                s = replay(method, LETTERS, oracle)
                if s is None:
                    self.assertFalse(valid & {"0000", "1111"})
                else:
                    self.assertTrue(oracle(s))
                    for c in s:
                        self.assertNotIn(STATES["".join(sorted(s.replace(c, "")))], valid)
                    self.assertEqual(not s, "1111" in valid)
                self.assertLessEqual(len(oracle.tried), 16)
