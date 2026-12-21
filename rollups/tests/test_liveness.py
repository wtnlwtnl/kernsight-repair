"""Finite-state and measurement checks for the separate field-read edit."""

import itertools
import random
import unittest

from decisions import Cost
from liveness_results import (
    candidate_tables,
    check_design,
    compare_outputs,
    probe,
    savings,
    skip_equality,
)
from repair_results import EXTRA, LINT, hashed


class ScanTests(unittest.TestCase):
    def test_symbols_use_variant_and_both_candidates_are_required(self):
        labels = ["whole", "split", "joint", "both"]
        data = {
            "symbols": [dict(variant=v) for v in labels],
            "five_inputs": [dict(version=v) for v in labels + ["R-111"]],
            "syntax": [],
        }
        actual = candidate_tables(data)
        self.assertEqual(set(actual), {"symbols", "five_inputs"})
        self.assertEqual([r["variant"] for r in actual["symbols"]], ["split", "joint"])
        self.assertEqual([r["version"] for r in actual["five_inputs"]], ["split", "joint"])
        data["symbols"].remove({"variant": "joint"})
        with self.assertRaisesRegex(ValueError, "missing candidate"):
            candidate_tables(data)

    def test_all_reachable_memberships(self):
        # For each explicit site the only possibilities are no key,
        # only Yes, and both Yes and No. In the product of the two
        # implementations the no-site keys give four reachable pairs.
        for m in range(6):
            n = 4 * 3**m
            self.assertEqual(skip_equality(m), dict(states=n, edges=n * (2 * m + 2)))
        self.assertEqual(skip_equality(mutant="suppress")["counterexample"], [1, 0])
        self.assertEqual(skip_equality(mutant="merge")["counterexample"], [1, 3])
        check_design()

    def test_activation_difference(self):
        old = dict(blanket=Cost(700, 740, 770), imports=Cost(550, 560, 580))
        new = dict(blanket=Cost(655, 667, 671), imports=Cost(556, 559, 561))
        bounds = savings(new, old)
        all_values = [
            a - b - c + d
            for a, b, c, d in itertools.product(
                old["blanket"], new["blanket"], old["imports"], new["imports"]
            )
        ]
        self.assertEqual(bounds["contrast"], 72)
        self.assertEqual((bounds["low"], bounds["high"]), (min(all_values), max(all_values)))
        new["imports"] = None
        self.assertTrue(all(x is None for x in savings(new, old).values()))

    def test_equal_exit_status_different_diagnostic(self):
        row = dict(name="u", status=1, crash=0, stdout="a", stderr="b")
        (result,) = compare_outputs("split", "whole", "field", [row | {"stderr": "c"}], [row])
        self.assertEqual((result["changed"], result["fields"], result["both_zero"]), (1, "stderr", 0))
        with self.assertRaises(ValueError):
            list(compare_outputs("split", "whole", "field", [row], []))

    def test_probe_cannot_swap_compilers_or_complete_failed_repeats(self):
        seq = [(k, r) for r in range(1, 4) for k in ("blanket", "imports")]
        random.Random("liveness:joint").shuffle(seq)
        d = dict(label="joint", binaries={"rustc": "one"})
        report = dict(
            **d,
            settings=hashed(LINT / "inputs.json"),
            started=0,
            ended=10,
            tests=[
                dict(**x, stdout="b" * 64, stderr="c" * 64, status=1, crash=0) for x in EXTRA["ui"]
            ],
            runs=[
                dict(
                    input=k,
                    repeat=r,
                    position=j,
                    started=j,
                    ended=j + 1,
                    status=0,
                    instructions=300 * r,
                )
                for j, (k, r) in enumerate(seq, 1)
            ],
        )
        self.assertEqual(probe("joint", d, report)["blanket"].mid, 600)
        report["runs"][0]["status"] = 1
        self.assertIsNone(probe("joint", d, report)[seq[0][0]])
        report["binaries"] = {"rustc": "wrong"}
        with self.assertRaisesRegex(ValueError, "different compiler"):
            probe("joint", d, report)
