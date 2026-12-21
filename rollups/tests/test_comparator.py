import sys
import unittest
from pathlib import Path

from comparator import contrast, summary
from decisions import Cost
from records import Member
from transport import benchmark_sensitivity

sys.path.append(str(Path(__file__).resolve().parents[1] / "replication"))
from select_comparators import choose  # noqa: E402


class SelectionTests(unittest.TestCase):
    def test_same_tier_then_distance_then_position(self):
        members = [
            Member(i, size, tier, True, True)
            for i, (size, tier) in enumerate([(10, 0), (15, 0), (15, 1), (16, 0), (14, 0), (18, 0)])
        ]
        self.assertEqual(choose(members, {0, 1}, 1, [1, 2, 5, 4, 0, 3]), 3)
        self.assertEqual(choose(members, {0, 1}, 1, [2, 0, 1]), 2)
        self.assertIsNone(choose(members, {0, 1}, 1, [0, 1]))

    def test_direction_can_pass_without_differentiating(self):
        x = {k: Cost(v, v, v) for k, v in zip("pwabc", (1000, 1010, 999, 1005, 1005))}
        out = contrast(x, 0, False)
        self.assertEqual([out[k] for k in ("both", "bc", "b_strict")], [1, 0, 0])
        x["c"] = Cost(1000, 1000, 1000)
        out = contrast(x, 50, False)
        self.assertEqual([out[k] for k in ("b_only", "cp", "b_strict")], [1, 0, 1])
        x["c"] = Cost(999, 1000, 1001)
        out = contrast(x, 50, True)
        self.assertEqual([out[k] for k in ("b_only", "cp", "bc", "b_strict")], [1, 0, 0, 0])

    def test_limit_at_right_denominator(self):
        x = {k: Cost(v, v, v) for k, v in zip("pwabc", (10000, 10010, 9995, 10020, 10010))}
        out = contrast(x, 10, False)
        self.assertEqual([out[k] for k in ("wp", "bc", "both")], [1, 0, 1])
        self.assertFalse(out["b_strict"])

    def test_discordance_and_missing(self):
        members = [dict(event=i, same_tier=int(i > 1), diffstat_b=1, diffstat_c=1) for i in range(5)]
        records = []
        for i, (b, c) in enumerate([(4, 2), (2, 4), (5, 8), (1, 3)]):
            x = {k: Cost(v, v, v) for k, v in zip("pwabc", (3, 6, 2, b, c))}
            records.append(
                dict(
                    event=i,
                    condition="controlled",
                    statistic="range",
                    margin_bp=0,
                    **contrast(x, 0, True),
                )
            )
        a, t, u = summary(members, records)
        self.assertEqual([a[k] for k in ("both", "b_only", "c_only", "neither")], [1, 1, 1, 1])
        self.assertEqual(a["missing"], "4")
        self.assertEqual(t["n"], u["n"])
        self.assertEqual([t["n"], t["neither"], t["both"]], [2, 1, 1])


class WorkloadTests(unittest.TestCase):
    @staticmethod
    def observations():
        cases = [dict(event=i, benchmark=b) for i, b in enumerate(["X", "X", "Y", "Z"])]
        obs = [
            dict(
                event=i,
                condition="controlled",
                statistic="median",
                margin_bp=0,
                three=b,
                c_three=c,
                b_strict=int(b and not c),
            )
            for i, (b, c) in enumerate(((0, 1), (0, 0), (1, 0), (1, 0)))
        ]
        return cases, obs

    def test_equal_weight_and_omission(self):
        cases, obs = self.observations()
        x, y, z = benchmark_sensitivity(cases, obs)
        self.assertEqual((x["total"], x["n"], x["events"], x["numerator"]), (2, 4, 2, 0))
        self.assertEqual((x["by_name"], x["by_event"]), (2 / 3, 1 / 2))
        self.assertEqual((x["min_without"], x["max_without"]), (1 / 3, 1))
        self.assertEqual((x["excluding"], y["excluding"], z["excluding"]), (1, 1 / 3, 1 / 3))

    def test_preserve_pairs_when_dropping_and_aggregating(self):
        cases, obs = self.observations()
        x, y, z = [r for r in benchmark_sensitivity(cases, obs, True) if r["outcome"] == "difference"]
        self.assertEqual((x["by_event"], x["by_name"]), (0.25, 0.5))
        self.assertEqual((x["excluding"], y["excluding"], z["excluding"]), (1, 0, 0))

    def test_one_family_and_input_checks(self):
        cases, obs = self.observations()
        (x,) = benchmark_sensitivity(cases, obs[:2])
        self.assertEqual((x["eligible"], x["n"], x["min_without"], x["excluding"]), (4, 2, "", ""))
        for broken in [obs + obs[:1], [dict(obs[0], event=42)], [dict(obs[0], three=2)]]:
            with self.assertRaises(ValueError):
                list(benchmark_sensitivity(cases, broken))
