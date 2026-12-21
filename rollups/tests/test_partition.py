import random
import unittest
from itertools import combinations

from partition_results import (
    B,
    P,
    contrast,
    eligible,
    encoded,
    intersection_table,
    mono,
    pair_counts,
    schedule,
)


class Groups(unittest.TestCase):
    def test_parse(self):
        text = """MONO_ITEM fn core::sum::<i64> @@ ast-cgu.0[Internal]
MONO_ITEM fn sum @@ ast-cgu.0[External]
MONO_ITEM fn sum @@ ast-cgu.1[External]
MONO_ITEM fn local @@ a[Internal] b[Internal]
MONO_ITEM static drop @@
"""
        table, dim = eligible(mono(text))
        self.assertEqual(table, {encoded("fn core::sum::<i64>"): encoded("ast-cgu.0")})
        self.assertEqual(
            (dim["duplicated"], dim["no_unit"], dim["multiple_units"], dim["lines"]), (1, 1, 1, 5)
        )
        for bad in (
            "",
            "new format",
            "MONO_ITEM fn x @@ cgu",
            "MONO_ITEM fn x @@ a[Internal] a[Internal]",
        ):
            with self.assertRaises(ValueError):
                eligible(mono(bad))

    def test_label_invariance(self):
        x = {"a": 1, "b": 1, "c": 2}
        y = {"a": 2, "b": 2, "c": 1, "d": 3}
        self.assertEqual(pair_counts(x, y)["changed_pct"], 0)
        z = {"a": 2, "b": 1, "c": 1}
        v = pair_counts(x, z)
        self.assertEqual((v["items"], v["separated"], v["joined"], v["always_apart"]), (3, 1, 1, 1))
        self.assertEqual(pair_counts(x, z, {"b", "c"})["changed_pct"], 100)
        with self.assertRaises(ValueError):
            pair_counts(x, z, {"a", "e"})

    def test_against_pair_enumeration(self):
        rng = random.Random(163359)
        for _ in range(128):
            x = {n: rng.randrange(4) for n in range(30) if rng.randrange(2)}
            y = {n: rng.randrange(4) for n in range(30) if rng.randrange(2)}
            v = pair_counts(x, y)
            flags = [(x[i] == x[j], y[i] == y[j]) for i, j in combinations(x.keys() & y.keys(), 2)]
            for tag, pair in [
                ("separated", (True, False)),
                ("joined", (False, True)),
                ("always_apart", (False, False)),
                ("always_together", (True, True)),
            ]:
                self.assertEqual(v[tag], flags.count(pair))

    def test_grid_uses_a_fixed_support_and_no_unit_labels(self):
        x = dict(a=3, b=3, c=3, d=2, unrelated=99)
        y = dict(a=8, b=5, c=5, d=8)
        keys = set("abcd")
        left = intersection_table(x, y, keys)
        self.assertEqual([t["items"] for t in left], [2, 1, 0, 1])
        # Change every group ID. Row order here is unique by size.
        self.assertEqual(intersection_table({k: -v for k, v in x.items()}, y, keys), left)
        self.assertEqual(sum(r["items"] for r in intersection_table(x, y, {"a", "b"})), 2)
        with self.assertRaises(ValueError):
            intersection_table(x, y, keys | {"unrelated"})

    def test_four_arms(self):
        def record(d, s):
            return dict(
                runs=[
                    dict(mode=mode, repeat=i, instructions=(d if mode == "default" else s) + i - 2)
                    for mode, i in schedule()
                ]
            )

        data = {P: record(100, 200), B: record(110, 204)}
        rows, out = contrast(data)
        self.assertEqual([row["median_pct"] for row in rows], [10, 2])
        self.assertEqual((out["median_pp"], out["robust_half"]), (8, 1))
        self.assertLess(out["low_pp"], 8)
        self.assertGreater(out["high_pp"], 8)
        # A default decrease cannot support the stated mechanism here.
        data[B] = record(90, 200)
        self.assertEqual(contrast(data)[1]["below_half"], 0)
        data[B] = record(110, 185)
        self.assertEqual(contrast(data)[1]["below_half"], 0)
        data[B]["runs"].pop()
        with self.assertRaises(ValueError):
            contrast(data)
