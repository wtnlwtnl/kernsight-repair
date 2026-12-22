import unittest
from copy import deepcopy

from fusion_ui import menu, outcomes, pair
from records import ROOT
from ui_results import BASE, HERE, command, read


class HarnessChecks(unittest.TestCase):
    def test_compare_paired_revisions(self):
        old = ({"a": "ok", "b": "failed", "c": "failed", "d": "ignored"}, {"b": "1", "c": "2"})
        new = (
            {"a": "failed", "b": "failed", "c": "failed", "d": "ok"},
            {"a": "0", "b": "1", "c": "3"},
        )
        comparison = list(pair(old, new))
        self.assertEqual([r["failure_digest"] for r in comparison], ["", "same", "different", ""])
        self.assertEqual(sum(r["added_failure"] for r in comparison), 1)
        self.assertEqual(sum(r["changed"] for r in comparison), 2)
        with self.assertRaises(ValueError):
            list(pair(old, ({"a": "ok"}, {})))

    def test_harness_or_binary_change_is_rejected(self):
        driver = read(BASE / "linked/joint-focused-0.json.gz")
        build = read(ROOT / "repair/transfer/builds/joint.json")
        spec = read(HERE)
        plan = list(menu(spec))
        self.assertEqual(len(plan), 48)
        _, key, files = plan[0]
        valid = (key, files, build, command(spec), driver)
        self.assertEqual(len(outcomes(driver, *valid)[0]), 3)
        for name in ("library", "pack", "binaries", "harness", "options", "inputs", "label", "batch"):
            bad = deepcopy(driver)
            bad[name] = None
            with self.assertRaises(ValueError):
                outcomes(bad, *valid)
