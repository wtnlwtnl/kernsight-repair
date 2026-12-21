import unittest
from itertools import combinations_with_replacement, product

from decisions import Cost
from removal_results import SINGLES, analyze, comparison, margin, pair
from transfer_inputs import REMOVALS, schedule, selected


def v(x):
    return Cost(x, x, x)


class Removal(unittest.TestCase):
    def test_drop_is_inclusive_miss_is_strict(self):
        self.assertEqual(pair(v(9980), v(10000), v(10000), 20, False)["drop"], 1)
        change = pair(v(10020), v(10000), v(10000), 20, False)
        self.assertEqual((change["rise"], change["passes"], change["new_miss"]), (1, 1, 0))
        self.assertEqual(pair(v(10021), v(10000), v(10000), 20, True)["new_miss"], 1)

    def test_recovery_need_not_involve_a_large_decrease(self):
        change = pair(v(10020), v(10021), v(10000), 20, True)
        self.assertEqual((change["recovered"], change["drop"]), (1, 0))

    def test_robust_is_unanimous_over_all_runs(self):
        values = [Cost(*s) for s in combinations_with_replacement([9979, 10000, 10020], 3)]
        for a, b, w in product(values, repeat=3):
            r = pair(a, w, b, 20, True)
            cases = [(x, y, z) for x, y, z in product(a, b, w)]

            def check(pred, observations=cases):
                return int(all(pred(x, y, z) for x, y, z in observations))

            self.assertEqual(r["drop"], check(lambda x, y, z: x * 500 <= 499 * z))
            self.assertEqual(r["rise"], check(lambda x, y, z: x * 500 >= 501 * z))
            self.assertEqual(r["passes"], check(lambda x, y, z: x * 500 <= 501 * y))
            self.assertEqual(r["miss"], check(lambda x, y, z: x * 500 > 501 * y))
            self.assertEqual(r["recovered"], check(lambda x, y, z: x * 500 <= 501 * y < z * 500))
            self.assertEqual(r["new_miss"], check(lambda x, y, z: z * 500 <= 501 * y < x * 500))
            self.assertEqual(margin(a, b, w, 20, True), check(lambda x, y, z: (y - x) * 500 >= z))

    def test_nearest_competitor_can_change_with_the_estimate(self):
        d = dict(parent=v(10000), whole=v(10100))
        d.update({label: v(9900) for label in SINGLES.values()})
        d["drop-b"] = v(9800)
        d["drop-d"] = Cost(9799, 9990, 10101)
        self.assertEqual(comparison({}, {"B"}, d, 20, False)["beats_all"], 1)
        r = comparison({}, {"B"}, d, 20, True)
        self.assertEqual((r["beats_all"], r["beats_a"], r["beaten"]), (0, 1, 0))

    def test_complete_design(self):
        tasks = selected()
        for key in REMOVALS:
            self.assertEqual(set(schedule(key, tasks)), set(tasks))
        d = {k: v(10000) for k in (*REMOVALS, "whole", "parent")}
        result = analyze(tasks, {k: d for k in tasks})
        self.assertEqual(len(result["singletons"]), 8 * 23)
        self.assertEqual(len(result["effects"]), 8 * 155)
        group = {
            (r["edit"], r["relation"]): r
            for r in result["summary"]
            if r["cap_bp"] == 20 and r["mode"] == "median"
        }
        for k, n in {"match": 33, "other": 91, "both": 124}.items():
            self.assertEqual(group["all", k]["neither"], n)
        self.assertEqual(group["R-010", "combined"]["n"], 31)

    def test_missing_is_not_a_negative(self):
        tasks = selected()
        d = dict(whole=v(20000), parent=v(19500))
        self.assertEqual(analyze(tasks, {200: d})["effects"], [])
        d["drop-d"] = v(19500)
        r = analyze(tasks, {200: d})
        self.assertEqual(r["singletons"], [])
        self.assertEqual(len(r["effects"]), 8)
