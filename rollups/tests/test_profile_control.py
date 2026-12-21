"""Direct pairs in supported strata, with repeated keys and no overlap made explicit."""

from __future__ import annotations

import random
import unittest
from itertools import product

from profile_control import STRATA, comparison, link_option, report, stratify


def trial(key, profile, benchmark, target, covered, better):
    return dict(
        cell=key,
        profile=profile,
        benchmark=benchmark,
        codegen=profile in ("debug", "opt"),
        matched=target,
        in_union=covered,
        improved=better,
        scenario="full",
    )


class Profiles(unittest.TestCase):
    def test_request_output(self):
        self.assertTrue(link_option(["--emit=dep-info,metadata,link"]))
        self.assertTrue(link_option(["--emit", "link=program"]))
        self.assertFalse(link_option(["--emit=metadata", "-Clinker=cc", "link"]))
        self.assertFalse(link_option(["--emit=llvm-ir,metadata=link"]))

    def test_mixed_groups_only(self):
        records = [
            trial(0, "debug", "a", True, True, True),
            trial(1, "debug", "a", False, False, False),
            trial(2, "debug", "a", False, True, True),
            trial(3, "debug", "b", True, True, False),
            trial(4, "check", "a", True, True, True),
            trial(5, "opt", "c", False, True, False),
        ]
        tables = report({("test", "service"): records})
        cols = [r for r in tables["profile_strata"] if r["stratum"] == "profile_benchmark"]
        self.assertEqual(
            [(r["strata"], r["mixed"], r["target_only"], r["both"]) for r in cols],
            [(3, 1, 1, 1), (3, 1, 0, 1)],
        )
        self.assertEqual(comparison(records, "codegen")["missed"], 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            comparison(records * 2, "matched")

    def test_literal_enumeration(self):
        rng = random.Random(165856)
        for size in range(33):
            sample = [
                trial(
                    n,
                    rng.choice(["opt", "debug", "doc"]),
                    rng.randrange(4),
                    rng.randrange(2),
                    True,
                    rng.randrange(2),
                )
                for n in range(size)
            ]
            for dims in STRATA:
                counts = stratify(sample, dims)
                pairs = [
                    (x["improved"], y["improved"])
                    for x, y in product(sample, repeat=2)
                    if x["codegen"]
                    and x["matched"]
                    and not y["matched"]
                    and all(x[f] == y[f] for f in dims)
                ]
                self.assertEqual(counts["pairs"], len(pairs))
                for label, outcome in (
                    ("target_only", (1, 0)),
                    ("other_only", (0, 1)),
                    ("both", (1, 1)),
                    ("neither", (0, 0)),
                ):
                    self.assertEqual(counts[label], pairs.count(outcome))
