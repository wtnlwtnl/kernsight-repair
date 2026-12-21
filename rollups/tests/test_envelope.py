import itertools
import random
import unittest
from fractions import Fraction

from decisions import DROPS, LETTERS, Cost, Menu
from envelope import (
    INTERIOR,
    bracket,
    classify,
    excursions,
    measured_first,
    propagate,
    report,
)

STATES = {s: "".join(x if x not in s else "_" for x in LETTERS) for s in DROPS}
SINGLES = {x: STATES[LETTERS.replace(x, "")] for x in LETTERS}


def simulated(extra):
    y = {}
    for name in STATES.values():
        mid = 10000 + sum(4 for k in set(name) & set(LETTERS))
        mid += sum(v for terms, v in extra.items() if set(terms) <= set(name))
        y[name] = {0: Cost(mid - 1, mid, mid + 1)}
    return Menu(y, STATES[LETTERS], STATES, SINGLES)


class Bracketing(unittest.TestCase):
    def test_signed_linear_combination(self):
        self.assertEqual(propagate([(3, Cost(2, 3, 5)), (-2, Cost(3, 4, 5))]), (-4, 1, 9))

    def test_one_sign(self):
        rng = random.Random(10)
        for direction in [-1, 1]:
            for _ in range(25):
                h = {s: rng.randrange(40) * direction for s in DROPS if len(s) >= 2}
                t = simulated(h)
                self.assertTrue(all(r["outside_ir"] == 0 for r in excursions(t, [0])))

    def test_cancellation(self):
        t = simulated({"AB": 50, "AC": -50})
        subset = [r for r in excursions(t, [0]) if r["removed"] == "CD"][0]
        self.assertEqual(subset["low"], subset["high"])
        self.assertEqual(subset["outside_ir"], 50)
        self.assertTrue(subset["still_large"])
        limited = report(t, [0], {0: Fraction(15, 10000)})
        self.assertTrue(
            any(r["false_clear"] for r in limited["skipping"] if r["method"] == "agreement")
        )
        self.assertTrue(all(r["same_ties"] for r in limited["skipping"] if r["method"] == "all"))

    def test_no_holdout_peeking(self):
        t = simulated({"AB": 50, "AC": -50})
        expected = bracket(t, "AC", 0)
        for s in INTERIOR:
            t.values[STATES[s]].clear()
        self.assertEqual(bracket(t, "AC", 0), expected)

    def test_split_votes(self):
        self.assertEqual(classify({0: 3, 1: 2}, {0: 2, 1: 3}, {0: 2, 1: 2}), "measure")
        self.assertEqual(classify({0: 3, 1: 3}, {0: 2, 1: 3}, {0: 2, 1: 2}), "fail")
        self.assertEqual(classify({0: 3, 1: 3}, {0: 2, 1: 3}, {0: 3, 1: 3}), "clear")

    def test_orders(self):
        flags = {s: "clear" if s == "AC" else "measure" for s in INTERIOR}
        truth = {s: s in ("AC", "AD", LETTERS) for s in DROPS}
        m = measured_first(truth, flags)
        self.assertEqual((m["minimum"], m["priority"], m["roster"]), (2, 5, 6))
        targets = [s for s in DROPS if len(s) == 2]
        expected = (
            sum(
                1 + next(i for i, s in enumerate(order) if truth[s])
                for order in itertools.permutations(targets)
            )
            / 720
        )
        self.assertAlmostEqual(m["uniform"], 4 + expected)
        truth[""] = True
        self.assertEqual(measured_first(truth, flags)["priority"], 0)
        self.assertEqual(measured_first({s: s == LETTERS for s in DROPS}, flags)["priority"], 10)
