"""Construct contrasts where the endpoints or a single intermediate pair disagree."""

from __future__ import annotations

import itertools
import random
import unittest

from decisions import DROPS, LETTERS, Cost, Menu
from removal_ranks import study


def analyze(costs, signs=("+...",), rebuild=None):
    values = {}
    keys = list(range(len(signs)))
    for removed in DROPS:
        keep = "".join(c for c in LETTERS if c not in removed)
        x = costs[keep] if keep in costs else 10000
        values[keep] = {k: x if isinstance(x, Cost) else Cost(x, x, x) for k in keys}
    whole = values[LETTERS] if rebuild is None else {k: Cost(rebuild, rebuild, rebuild) for k in keys}
    menu = Menu(
        values,
        "",
        {r: "".join(c for c in LETTERS if c not in r) for r in DROPS},
        {c: c for c in LETTERS},
    )
    return study(
        menu, keys, {i: {"signs": s, "benchmark": "demo"} for i, s in enumerate(signs)}, whole
    )


def result(r, method="observed", base="original"):
    return next(
        x for x in r["removal_checks"] if (x["base"], x["method"], x["bp"]) == (base, method, 20)
    )


class MatchedRanks(unittest.TestCase):
    def test_tie_and_no_match(self):
        data = analyze({}, ["..-."])
        row = data["removal_ranks"][0]
        self.assertEqual((row["last"], row["strict_last"], row["match_last"]), ("ABCD", "", ""))
        self.assertEqual(len(data["substitutions"]), 24)
        self.assertTrue(
            all(r["winner"] == "=" and r["separated"] == "?" for r in data["substitutions"])
        )
        self.assertEqual(set(r["group"] for r in data["rank_summary"]), {"unmatched"})

    def test_savings_and_inclusive_cutoff(self):
        table = {s: 9980 + 20 * ("A" in s) for s in DROPS}
        data = analyze(table, rebuild=9999)
        r = data["removal_ranks"][0]
        self.assertEqual((r["match_wins"], r["match_all"]), (12, 1))
        self.assertEqual(result(data)["match_stable_saves"], 1)
        self.assertEqual(result(data, base="rebuild")["match_best_saves"], 0)
        table["BCD"] = Cost(9979, 9980, 9981)
        data = analyze(table)
        self.assertEqual(result(data)["match_best_saves"], 1)
        self.assertEqual(result(data, "range")["match_saves"], 0)

    def test_best_does_not_imply_helpful(self):
        data = analyze({"BCD": 9900, "ABCD": 9700, "A": 10100})
        self.assertEqual(data["removal_ranks"][0]["strict_last"], "A")
        self.assertEqual(result(data)["any_saving"], 0)

    def test_endpoints_hide_a_reversal(self):
        table = {s: 10000 + 20 * ("A" in s) for s in DROPS}
        table["BC"] = 10030
        data = analyze(table)
        r = data["removal_ranks"][0]
        self.assertEqual((r["match_first"], r["match_last"], r["match_wins"]), (1, 1, 10))
        self.assertEqual(r["intermediate"], "AB AC")
        table["BCD"] = 10030
        r = analyze(table)["removal_ranks"][0]
        self.assertIn("AB", r["reversals"].split())
        self.assertNotIn("AB", r["intermediate"].split())
        self.assertEqual(r["match_last"], 0)

    def test_separation_and_multiple_leaders(self):
        table = {s: 10000 + 20 * ("A" in s) for s in DROPS}
        table["C"] = Cost(9990, 10000, 10020)
        data = analyze(table, ["+...", ".+..", "...."])
        r = data["removal_ranks"][0]
        self.assertEqual((r["strict_first"], r["range_strict_first"]), ("A", ""))
        self.assertEqual(
            {r["group"] for r in data["rank_summary"]},
            {"matched", "unmatched", "beyond_A", "beyond_B"},
        )
        self.assertTrue(
            all(
                x["match_all"] == 1
                for x in data["rank_summary"]
                if x["group"] == "beyond_B" and x["method"] == "observed"
            )
        )

    def test_random_cubes_against_direct_savings(self):
        rng = random.Random(43669)
        for _ in range(60):
            table = {s: rng.randrange(9900, 10100) for s in DROPS}
            data = analyze(table)
            for r in data["substitutions"]:
                subset = "".join(sorted(r["i"] + r["j"] + r["background"]))

                save_i = table[subset] - table[subset.replace(r["i"], "")]
                save_j = table[subset] - table[subset.replace(r["j"], "")]
                self.assertEqual(save_i - save_j, r["diff"])
            order = data["removal_ranks"][0]
            for pr in LETTERS:
                wins = all(
                    table[s.replace(pr, "")] < table[s.replace(other, "")]
                    for s, other in itertools.product(DROPS, LETTERS)
                    if pr in s and other in s and other != pr
                )
                self.assertEqual(pr in order["strict_all"], wins)


if __name__ == "__main__":
    unittest.main()
