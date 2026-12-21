import unittest
from hashlib import sha256

from decisions import Cost
from repair_results import BASE, BUILDS, SPEC, difference, path_symbols, totals


class RepairTests(unittest.TestCase):
    def test_patch_locks_and_call_site(self):
        self.assertEqual(len(SPEC["ui"]), 101)
        self.assertEqual(len({x["name"] for x in SPEC["ui"]}), 101)
        self.assertEqual(sum(r["kind"] == "file" for r in SPEC["inputs"].values()), 18)
        for name in ("ordered", "inline", "peek"):
            patch = (BASE / (name + ".patch")).read_bytes()
            self.assertEqual(sha256(patch).hexdigest(), SPEC["builds"][name]["patch"])
        self.assertEqual(len(SPEC["builds"]["ordered"]["files"]), 2)
        self.assertEqual(len(SPEC["builds"]["inline"]["files"]), 1)
        self.assertEqual(len(SPEC["builds"]["peek"]["files"]), 2)
        self.assertEqual(SPEC["builds"]["peek"]["files"], SPEC["builds"]["both"]["files"])
        self.assertNotEqual(SPEC["builds"]["peek"]["tree"], SPEC["builds"]["both"]["tree"])
        self.assertEqual(SPEC["builds"]["peek"]["patch"], SPEC["builds"]["both"]["patch"])
        self.assertEqual(len(SPEC["libraries"]), 6)
        self.assertEqual(len(SPEC["syntax"]["files"]), 856)
        self.assertEqual(len(SPEC["syntax"]["oversized"]), 1)
        self.assertTrue(all(v["bytes"] <= 100 * 1024 for v in SPEC["syntax"]["files"]))
        self.assertEqual(sha256((BASE / "differential.rs").read_bytes()).hexdigest(), SPEC["driver"])

    def test_guard_lock_and_control_count(self):
        guard = (BASE / "guard.smt2").read_bytes()
        self.assertEqual(sha256(guard).hexdigest(), SPEC["guard"])
        self.assertEqual(guard.count(b"(check-sat)"), 8)
        self.assertEqual(len(SPEC["original"]), 3)

    def test_symbol_summary_requires_a_complete_triple(self):
        rows = [
            dict(
                input=f"path{d}", version=version, repeat=i, status=0, instructions=100 + i, to=4 - i
            )
            for d in (1, 4, 8)
            for version in BUILDS
            for i in (3, 1, 2)
        ]
        s = list(path_symbols(rows))
        self.assertEqual((s[0]["low"], s[0]["symbol"], s[0]["high"], s[0]["process"]), (1, 2, 3, 102))
        rows[0]["status"] = 1
        self.assertIsNone(next(path_symbols(rows))["symbol"])
        with self.assertRaises(ValueError):
            list(path_symbols(rows[1:]))

    def test_range_and_floor(self):
        a = Cost(998, 1000, 1001)
        x = difference(Cost(995, 996, 998), a)
        self.assertEqual((x["lower"], x["higher"], x["separated_lower"]), (1, 0, 0))
        self.assertTrue(difference(Cost(994, 995, 997), a)["separated_lower"])
        self.assertFalse(difference(Cost(1002, 1002, 1002), a)["over20"])
        self.assertTrue(difference(Cost(1002, 1003, 1004), a)["over20"])

    def test_unobserved_does_not_imply_equality(self):
        base = Cost(100, 101, 102)
        rows = [
            dict(version="ordered", kind="file", **difference(x, base))
            for x in (None, Cost(90, 100, 101), Cost(111, 112, 114))
        ]
        entry = next(r for r in totals(rows) if r["version"] == "ordered" and r["scope"] == "files")
        self.assertEqual((entry["eligible"], entry["n"]), (3, 2))
        self.assertEqual((entry["separated_higher"], entry["separated_lower"]), (1, 0))
