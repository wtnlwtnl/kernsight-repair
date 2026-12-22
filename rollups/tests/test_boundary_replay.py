import json
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from boundary_replay import CAP, ORDERS, compare, inventory, report, screen
from decisions import Cost
from early_sites import HERE, builds, decisions, extend


class Boundaries(unittest.TestCase):
    def test_union_matches_frozen_rule(self):
        _, update = builds(HERE)
        _, original = extend(HERE, update)
        rows = [r for r in decisions(original) if r["cap_bp"] == CAP]
        self.assertEqual(screen(rows), ORDERS.keys())
        self.assertEqual(screen(r for r in rows if r["mode"] == "median"), {201, 596})
        self.assertEqual(screen(r for r in rows if r["mode"] == "range"), {596, 603})
        self.assertEqual(screen([{"cell": 12, "cap_bp": 10, "mode": "median", "regained": 1}]), set())

    def test_exact_equality_and_unresolved_threshold(self):
        base = Cost(10000, 10000, 10000)
        value = Cost(10015, 10020, 10020)
        ok = compare(value, base)
        self.assertEqual((ok["mid_bp"], ok["median"], ok["all_pairs"]), (20, "within", "within"))
        self.assertEqual(compare(Cost(10020, 10021, 10022), base)["all_pairs"], "uncertain")
        self.assertEqual(compare(Cost(10021, 10021, 10022), base)["all_pairs"], "over")
        crossing = compare(value, Cost(9999, 10000, 10001))
        self.assertEqual(crossing["all_pairs"], "uncertain")
        self.assertGreater(crossing["high_bp"], 20)
        self.assertLess(crossing["low_bp"], 15)

    def test_recount_all_nine_pairs_directly_from_raw_integers(self):
        where = HERE / "threshold"
        raw = {}
        for k in (201, 596, 603):
            for role, folder, name in [
                ("P", "original", "parent"),
                ("F", "original", "fuse"),
                ("R", "rebuilt", "fuse"),
                ("I", "original", "inline"),
            ]:
                r = json.loads((where / folder / f"{name}-{k}.json").read_bytes())
                raw[k, role] = [v["instructions"] for v in r["runs"]]
        results = report(where)
        actual = results["comparisons"]
        self.assertEqual(len(results["counts"]), 12)
        self.assertEqual(len(actual), 18)
        for row in actual:
            k = row["cell"]
            x = raw[k, row["role"]]
            y = raw[k, row["base"]]
            budget = Fraction(501, 500)
            all_ratios = [Fraction(s, t) for s, t in product(x, y)]
            ok = sum(r <= budget for r in all_ratios)
            ratio = Fraction(median(x), median(y))
            self.assertEqual(row["median"], "within" if ratio <= budget else "over")
            self.assertEqual(row["all_pairs"], {9: "within", 0: "over"}.get(ok, "uncertain"))
            for field, value in (
                ("low_bp", min(all_ratios)),
                ("mid_bp", ratio),
                ("high_bp", max(all_ratios)),
            ):
                self.assertAlmostEqual(row[field], float(10000 * (value - 1)), places=11)

    def test_demand_both_control_sets(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            for sub in ("original", "rebuilt"):
                path = folder / sub
                path.mkdir()
                for key in ORDERS:
                    for label in ("fuse", "inline", "parent") if sub == "original" else ("fuse",):
                        (path / f"{label}-{key}.json").touch()
            files = inventory(folder)
            self.assertEqual(len(files), 12)
            self.assertNotEqual(files[596, "R"], files[596, "F"])
            (folder / "original" / "fuse-596.json").unlink()
            with self.assertRaisesRegex(ValueError, "incomplete"):
                inventory(folder)
