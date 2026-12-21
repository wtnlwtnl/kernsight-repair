"""Check workload subsets by literal enumeration, independent of the compressed recurrence."""

from __future__ import annotations

import itertools
import math
import random
import unittest
from collections import Counter

from protection import analyze, checklist, expansions, workload_sets


def brute(edits, eligible, passing):
    out = Counter()
    keys = list(passing)
    for size in range(len(keys) + 1):
        for subset in itertools.combinations(keys, size):
            candidates = [(edits[v], v) for v in eligible if all(v in passing[k] for k in subset)]
            val = min(candidates)[0] if candidates else -1
            tied = " ".join(sorted(v for c, v in candidates if c == val))
            out[size, tied] += 1
    return out


class ProtectionTests(unittest.TestCase):
    def check_table(self, edits, eligible, passing):
        report, detail = checklist(edits, eligible, passing)
        naive = brute(edits, eligible, passing)
        self.assertEqual(naive, {(r["size"], r["optima"]): r["count"] for r in detail})
        (ties,) = [t for k, t in naive if k == len(passing)]
        shortest = min(k for k, t in naive if t == ties)
        self.assertEqual(report["full"], ties)
        self.assertEqual(report["minimum"], shortest)
        self.assertEqual(report["minimum_count"], naive[shortest, ties])
        self.assertEqual(report["same"], sum(v for (k, t), v in naive.items() if t == ties))

    def test_small_exhaustive(self):
        costs = {"W": 0, "A": 1, "B": 1}
        for bits in range(1 << 9):
            passes = {
                str(i): {v for j, v in enumerate(costs) if bits & (1 << (3 * i + j))}
                for i in range(3)
            }
            self.check_table(costs, set(costs), passes)

    def test_more_actions_and_protected_gains(self):
        rng = random.Random(162859)
        edits = {f"{k:04b}": 4 - k.bit_count() for k in range(16)}
        for _ in range(60):
            allowed = {v for v in edits if rng.randrange(3)}
            table = {
                str(i): {v for v in edits if rng.randrange(5)} for i in range(rng.randrange(1, 9))
            }
            self.check_table(edits, allowed, table)

    def test_counts_31_not_31_independent_observations(self):
        costs = {"W": 0, "A": 1}
        table = {str(i): {"A"} for i in range(31)}
        report, outcomes = checklist(costs, set(costs), table)
        self.assertEqual(report["subsets"], 2**31)
        self.assertEqual(report["minimum_count"], 31)
        self.assertEqual(report["minimum"], 1)
        self.assertEqual(report["same"], 2**31 - 1)
        self.assertEqual(report["indispensable"], "")
        self.assertEqual(outcomes[14]["count"], math.comb(31, 14))

    def test_distinct_first_members_and_loss_of_ties(self):
        costs = {"W": 0, "-A": 1, "-B": 1, "-AB": 2}
        table = {"p": {"-A", "-B", "-AB"}, "q": {"-A", "-AB"}, "r": {"-AB"}}
        rows = list(expansions(costs, set(costs), table, {"p": {"A"}, "q": {"B"}, "r": set()}))
        self.assertEqual([r["leader"] for r in rows], ["A"] * 3 + ["B"] * 3)
        self.assertEqual(
            [r["transition"] for r in rows],
            ["start", "fewer_ties", "more_edits", "start", "same", "more_edits"],
        )
        report, _ = checklist(costs, set(costs), table)
        self.assertEqual(report["indispensable"], "r")
        names = {"p": "coercions", "q": "coercions", "r": "libc"}
        self.assertEqual(workload_sets(table, names), {"coercions": {"-A", "-AB"}, "libc": {"-AB"}})
        self.assertIn("-B", table["p"])

    def test_absence_of_any_match_and_empty_domain(self):
        table = {"a": set(), "b": set()}
        rows = list(expansions({"W": 0}, {"W"}, table, dict(a=set(), b=set())))
        self.assertEqual([r["n"] for r in rows], [0, 0, 2])
        self.assertEqual([r["leader"] for r in rows], ["none"] * 3)
        self.assertEqual(rows[2]["transition"], "now_impossible")
        self.check_table({}, set(), table)
        self.assertEqual(checklist({}, set(), table)[0]["minimum"], 0)

    def test_gains_held_fixed_when_alerts_vary(self):
        costs = {"W": 0, "CA": 1, "CB": 1, "P": 2}
        menu = dict(
            event=1,
            keys={"10": dict(group="core", family="a"), "11": dict(group="protect", family="a")},
            options={k: dict(edits=v, witnesses=[k], forward=False) for k, v in costs.items()},
            parent="P",
            whole="W",
            counts={
                "W": {"10": [1010] * 3, "11": [1000] * 3},
                "CA": {"10": [1002] * 3, "11": [1004] * 3},
                "CB": {"10": [1001, 1002, 1003], "11": [1001] * 3},
                "P": {"10": [1000] * 3, "11": [1020] * 3},
            },
            tests={"cost": [], "docs_gains": []},
        )
        records = analyze(menu, {"10": {"A"}})["protection"]
        vals = {
            (r["condition"], r["mode"]): r["optima"]
            for r in records
            if r["cap_bp"] == 20 and r["stage"] == "first"
        }
        self.assertEqual(
            vals,
            {
                ("cost", "median"): "CA CB",
                ("cost", "range"): "CA",
                ("docs_gains", "median"): "CB",
                ("docs_gains", "range"): "",
            },
        )
