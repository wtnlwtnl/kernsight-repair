"""Only the pinned, explicitly requested run-pass cases can enter the execution comparison."""

import unittest
from collections import Counter

from runtime_pass import (
    discovered_inputs,
    has_directive,
    pinned_files,
    positive_batches,
    selection,
    status,
)


class RuntimePassTests(unittest.TestCase):
    def test_full_directive(self):
        self.assertTrue(has_directive(b"fn x() {}\r\n //@ run-pass \r\n"))
        for text in (
            b"// see run-pass",
            b"//@ run-fail",
            b"//@ run-pass-next",
            b'let s="//@ run-pass";',
        ):
            self.assertFalse(has_directive(text))

    def test_roster(self):
        locked = pinned_files()
        self.assertEqual(len(locked), 209)
        self.assertEqual(
            Counter(x.split("/")[0] for x in locked),
            {
                "macros": 104,
                "imports": 47,
                "parser": 32,
                "resolve": 20,
                "lint": 5,
                "feature-gates": 1,
            },
        )
        groups = positive_batches()
        self.assertEqual(len(groups), 7)
        self.assertEqual(sorted(k for batch in groups.values() for k in batch), sorted(locked))

    def test_directory_exclusion_precedes_revision_expansion(self):
        found = discovered_inputs()
        self.assertEqual(len(found), 203)
        self.assertTrue(
            all(f.startswith("imports/issue-26873-multifile/") for f in set(pinned_files()) - found)
        )
        self.assertIn("macros/macro-comma-support-rpass.rs", found)

    def test_both_directions_and_ignored(self):
        data = [
            dict(group="macros", whole="ok", joint="ok", run_whole=a, run_joint=b)
            for a, b in [("ok", "failed"), ("ok", "failed"), ("failed", "ok"), ("ok", "ignored")]
        ]
        result = {(r["run_whole"], r["run_joint"]): r["cases"] for r in status(data)}
        self.assertEqual(result, {("ok", "failed"): 2, ("failed", "ok"): 1, ("ok", "ignored"): 1})

    def test_linked_selection(self):
        original = [
            dict(file="main.rs", revision=k, whole="failed", joint="failed") for k in ("a", "b")
        ]
        one = dict(test="main.rs#a", whole="failed", joint="failed", run_whole="ok", run_joint="ok")
        two = dict(one, test="main.rs#b", run_joint="ignored")
        failure, positive = selection(original, [one], [two])
        self.assertEqual(failure["passed_both_auto"], 1)
        self.assertEqual(positive["passed_both_auto"], 0)
        self.assertEqual(positive["different_status"], 1)
        for bad in (one, dict(two, test="main.rs"), dict(two, joint="ok")):
            with self.assertRaises(ValueError):
                list(selection(original, [one], [bad]))
