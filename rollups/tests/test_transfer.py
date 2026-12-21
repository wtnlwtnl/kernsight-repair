import unittest
from itertools import product

from decisions import Cost
from transfer_inputs import classify, sample, schedule, selected
from transfer_results import evaluate, exceeds, summarize


def data():
    return dict(
        cell="4",
        matches="164217 165458",
        group="overlap",
        parent=500,
        whole=600,
        benchmark="toy",
        profile="opt",
        scenario="full",
    )


def value(x):
    return Cost(x, x, x)


class SelectionTests(unittest.TestCase):
    def test_menu(self):
        self.assertEqual(
            [classify(member_set, 2) for member_set in ([], [2], [3, 4], [2, 4])],
            ["unmatched", "leader", "additional", "overlap"],
        )
        cases = [
            dict(benchmark=n, cell=i, parent=p, group=g)
            for i, (n, p, g) in enumerate(
                [
                    ("x", 7, "leader"),
                    ("x", 7, "leader"),
                    ("x", 10, "additional"),
                    ("z", 11, "unmatched"),
                    ("y", 10, "leader"),
                    ("y", 9, "leader"),
                    ("x", 11, "leader"),
                    ("x", 2, "overlap"),
                ]
            )
        ]
        self.assertEqual([r["selected"] for r in sample(cases, 10)], [1, 0, 1, 0, 0, 1, 0, 1])

    def test_population(self):
        menu = selected()
        self.assertEqual(len(menu), 31)
        self.assertEqual(len({r["benchmark"] for r in menu.values()}), 16)
        self.assertEqual(
            {i for i, r in menu.items() if "165047" in r["matches"].split()}, {200, 201, 211}
        )
        self.assertEqual(set(schedule("both", menu)), set(menu))
        self.assertNotEqual(schedule("both", menu), schedule("joint", menu))


class AssessmentTests(unittest.TestCase):
    def test_exact_bound(self):
        for p in (10000, 10**20):
            self.assertFalse(exceeds(1002 * p // 1000, p, 20))
            self.assertTrue(exceeds(1002 * p // 1000 + 1, p, 20))

    def test_distinguish_step_saving_from_a_cap(self):
        d = dict(parent=value(9750), whole=value(10000), replacement=Cost(9978, 9980, 9981))
        m = evaluate(data(), d, "replacement", "median", 20)
        r = evaluate(data(), d, "replacement", "range", 20)
        self.assertEqual((m["step_drop"], m["passes"], m["step_possible"]), (1, 0, 1))
        self.assertEqual((r["step_drop"], r["passes"], r["step_possible"]), (0, 0, 1))
        self.assertEqual(summarize([r], 1)["step_favorable_bp"], -22)
        d["replacement"] = value(9981)
        self.assertFalse(evaluate(data(), d, "replacement", "range", 20)["step_possible"])

    def test_losing_and_recovering(self):
        examples = []
        for w, b, j in ((1100, 1080, 1001), (1001, 1013, 1060)):
            d = dict(parent=value(1000), whole=value(w), both=value(b), joint=value(j))
            z = evaluate(data(), d, "joint", "median", 20)
            self.assertEqual((z["A"], z["B"], z["C"], z["D"]), (1, 1, 0, 0))
            self.assertEqual(z["previous"], "both")
            self.assertAlmostEqual(z["previous_bp"], 10000 * (j / b - 1))
            examples.append(z)
        out = summarize(examples, 2)
        self.assertEqual(
            [out[k] for k in ("miss_w", "passes", "new_miss", "recovered", "adverse")], [1] * 5
        )
        self.assertEqual(out["all_pass"], 0)
        self.assertIsNone(summarize(examples[:1], 2)["all_pass"])
        self.assertEqual(summarize(examples[:1], 1)["all_pass"], 1)

    def test_range_check_against_enumeration(self):
        d = dict(
            parent=Cost(1000, 1002, 1005),
            whole=Cost(1001, 1010, 1023),
            replacement=Cost(998, 999, 1003),
        )
        for bp in (10, 20, 50, 100):
            z = evaluate(data(), d, "replacement", "range", bp)
            rows = [
                evaluate(data(), dict(zip(d, map(value, vs))), "replacement", "median", bp)
                for vs in product(*d.values())
            ]
            self.assertEqual(z["passes"], min(r["passes"] for r in rows))
            self.assertEqual(z["adverse"], max(r["adverse"] for r in rows))
            self.assertEqual(z["definite_recovery"], min(r["recovered"] for r in rows))
            self.assertEqual(evaluate(data(), d, "whole", "range", bp)["adverse"], 0)

    def test_decisions_completeness(self):
        w = {"parent": value(1000), "whole": value(1020)}
        with self.assertRaises(KeyError):
            evaluate(data(), w, "joint", "median", 20)
        with self.assertRaises(ValueError):
            evaluate(data(), w, "whole", "optimistic", 20)
