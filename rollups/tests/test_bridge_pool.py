"""Do not confuse counts, member identities and co-occurrence on a rollup."""

import unittest
from itertools import product

from bridge_pool import overlaps, summarize


def flags(service, ci, build, *, case=None):
    all_versions = {}
    for letter in "wabcd":
        row = {"aligned": "1", "service_cutoff": str(int(letter in service))}
        for origin, positive in (("ci", ci), ("build", build)):
            for rule in ("cutoff", "20bp", "positive"):
                active = positive if case is None or rule == "cutoff" else case
                row[origin + "_" + rule] = str(int(letter in active))
        all_versions[letter] = row
    return all_versions


class CrossBuild(unittest.TestCase):
    def test_equal_counts_no_overlap(self):
        items = {(701, 2): flags("wa", "wb", "wc")}
        rows = list(summarize(items))
        q = next(x for x in rows if x["rule"] == "cutoff" and x["unit"] == "addition")
        self.assertEqual([q[k] for k in ("service", "ci", "build")], [1, 1, 1])
        self.assertEqual([q[k] for k in ("overlap", "both_retain", "neither_retains")], [0, 0, 1])

    def test_key_identity_and_joint_requirement(self):
        items = {
            (701, 2): flags("wa", "a", "wa", case="wb"),
            (702, 2): flags("wa", "wb", "wb", case="wa"),
        }
        out = {(x["unit"], x["rule"]): x for x in summarize(items)}
        self.assertEqual(out["addition", "cutoff"]["both_retain"], 1)
        self.assertEqual(out["joint", "cutoff"]["both_retain"], 0)
        self.assertEqual(out["joint", "cutoff"]["shared_new"], 1)
        self.assertEqual(out["joint", "cutoff"]["neither_retains"], 1)
        for unit in ("addition", "joint"):
            q = out[unit, "20bp"]
            self.assertEqual((q["both_retain"], q["shared_new"]), (1, 1))
            self.assertEqual(q["total"], 8)

    def test_all_membership_patterns(self):
        for a, b, c in product((0, 1), repeat=3):
            r = overlaps(
                {k: set(range(u)) for k, u in zip(("service", "ci", "build"), (a, b, c), strict=True)}
            )
            self.assertEqual(r["both_retain"], a * b * c)
            self.assertEqual(r["neither_retains"], a * (1 - b) * (1 - c))
            self.assertEqual(r["ci_new"], (1 - a) * b)
            self.assertEqual(r["build_new"], (1 - a) * c)
            self.assertEqual(r["shared_new"], (1 - a) * b * c)
