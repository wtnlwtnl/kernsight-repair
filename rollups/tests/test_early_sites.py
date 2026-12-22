import unittest
from collections import Counter

from decisions import Cost
from early_sites import (
    FUSION,
    HERE,
    archived,
    builds,
    coverage,
    effects,
    field_installation,
    lineage,
    read,
    workload_groups,
)
from fusion_ui import pair
from transfer_inputs import extension, schedule, selected


def point(n):
    return Cost(n, n, n)


class Revisit(unittest.TestCase):
    def test_fixed_source_and_schedule(self):
        recipe = lineage()
        self.assertEqual(len(recipe["inputs"]), 2)
        self.assertEqual(len(recipe["original"]), 7)
        full = selected() | extension()
        order = schedule("inline", full)
        self.assertEqual(sorted(full), sorted(order))
        self.assertNotEqual(order, schedule("fuse", full))

    def test_rebuild_still_requires_the_same_56_installed_files(self):
        current = read(FUSION / "builds/fuse.json")["binaries"]
        inventory = field_installation(current, current)
        self.assertEqual(len(inventory), 56)
        with self.assertRaisesRegex(ValueError, "rustc launcher"):
            field_installation(current, current | {"rustc": "0" * 64})
        with self.assertRaisesRegex(ValueError, "unaccounted file"):
            field_installation(current, current | {"rustdoc": "1" * 64})
        with self.assertRaisesRegex(ValueError, "front-end tools"):
            field_installation(current | {"rustdoc": "1" * 64}, current)
        before, after = builds(HERE)
        files = field_installation(before["binaries"], after["binaries"])
        diff = {k for k, v in inventory.items() if files[k] != v}
        self.assertEqual(len(diff), 2)
        self.assertIn("bin/rustdoc", diff)
        self.assertFalse(any(k.startswith("lib/rustlib/") for k in diff))

    def test_loss_and_equality(self):
        p, eq, over = point(10000), point(10020), point(10021)
        got = effects(p, over, eq, over, 20, "range")
        self.assertEqual((got["lost"], got["regained"], got["inline_fail"]), (1, 0, 1))
        got = effects(p, over, over, eq, 20, "median")
        self.assertEqual((got["lost"], got["regained"], got["inline_pass"]), (0, 1, 1))
        self.assertFalse(got["saved"])
        self.assertEqual(effects(p, p, p, point(9980), 20, "range")["saved"], 1)
        self.assertEqual(effects(p, p, p, eq, 20, "median")["added"], 1)

    def test_uncertainty_is_not_recovery(self):
        p = point(10000)
        trace = Cost(10000, 10015, 10030)
        self.assertTrue(effects(p, p, point(10030), trace, 20, "median")["regained"])
        got = effects(p, p, point(10030), trace, 20, "range")
        self.assertEqual((got["uncertain"], got["regained"], got["inline_fail"]), (1, 0, 0))
        got = effects(p, p, trace, point(10000), 20, "range")
        self.assertEqual((got["inline_pass"], got["regained"], got["fuse_fail"]), (1, 0, 0))

    def test_original_program_selection(self):
        data, *_ = archived()
        menu = list(coverage(data))
        self.assertEqual(sum(r["local"] for r in menu), 58)
        missed = [r for r in menu if r["group"] == "additional"]
        self.assertEqual(len(missed), 54)
        self.assertEqual(sum(r["local"] for r in missed), 8)
        bad = [r for r in missed if r["whole_pass"] == 0]
        self.assertEqual(
            Counter(r["benchmark"] for r in bad), {"issue-58319": 2, "unused-warnings": 3}
        )
        self.assertTrue(all(r["drop_b_pass"] == 1 and r["drop_a_pass"] == 0 for r in bad))
        self.assertEqual(sum(r["fuse_pass"] for r in bad), 3)
        self.assertTrue(all(r["inline_pass"] == "" for r in menu))

    def test_denominators_and_crossing_in_final_column(self):
        data, *_ = archived()
        with self.assertRaisesRegex(ValueError, "missing version"):
            list(workload_groups(data))
        for cell in data.values():
            cell["inline"] = cell["parent"]
        # Keep the median on target but put an observed run above budget.
        cell = data[283]
        p = cell["parent"].low
        cell["inline"] = Cost(p, p, 2 * p)
        results = {(r["group"], r["mode"]): r for r in workload_groups(data)}
        self.assertEqual(len(results), 10)
        for mode in ("range", "median"):
            total = results["all", mode]
            subs = [v for (g, m), v in results.items() if m == mode and g != "all"]
            for k in ("flagged", "tested", "whole", "joint", "fuse", "inline"):
                self.assertEqual(total[k], sum(v[k] for v in subs))
            self.assertEqual((total["flagged"], total["tested"]), (158, 58))
        self.assertEqual(results["all", "median"]["whole"], 5)
        self.assertEqual(results["all", "median"]["fuse"], 50)
        self.assertEqual(results["additional", "median"]["inline"], 8)
        self.assertEqual(results["additional", "range"]["inline"], 7)

    def test_compare_same_failure_output_and_new_failure(self):
        before = {"a": "failed", "b": "ok"}, {"a": "x"}
        after = {"a": "failed", "b": "failed"}, {"a": "x", "b": "y"}
        a, b = pair(before, after, ("fuse", "inline"))
        self.assertEqual(a["failure_digest"], "same")
        self.assertEqual((b["fuse"], b["inline"], b["added_failure"]), ("ok", "failed", 1))
