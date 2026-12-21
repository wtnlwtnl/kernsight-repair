"""Shared-reference ranges, provenance checks and a brute-force sensitivity audit."""

import itertools
import random
import unittest

from independent import first_increase
from records import ROOT, Reader, rows
from reference_models import limits
from reference_trees import inspect, tree_id


def brute(n, chains):
    exact = []
    for actual in itertools.product(*chains):
        matched = [i for i, m in enumerate(actual) if m]
        exact.append(min(sum(not (actual[k] >> i & 1) for k in matched) for i in range(n)))
    return min(exact), max(exact)


def attainable(names, options):
    """Compose vectors of uncovered counts, one coordinate per possible best member."""
    scores = {(0,) * len(names)}
    for c in options:
        current = {tuple(int(bool(s) and n not in s) for n in names) for s in c}
        scores = {tuple(x + y for x, y in zip(a, b)) for a in scores for b in current}
    values = [min(v) for v in scores]
    return min(values), max(values)


class References(unittest.TestCase):
    def test_chains(self):
        rng = random.Random(4315)
        for n in range(1, 6):
            for _ in range(50):
                table = []
                for _ in range(rng.randint(1, 5)):
                    row = [rng.randrange(1 << n)]
                    for _ in range(rng.randrange(4)):
                        row.append(row[-1] & rng.randrange(1 << n))
                    table.append(row)
                self.assertEqual(limits(table, n)[:2], brute(n, table))

    def test_nesting_and_relaxation(self):
        self.assertEqual(limits([[3, 0], [3, 0]], 2), (0, 0, 1))
        self.assertEqual(limits([[3, 1, 0], [3, 2, 0]], 2), (0, 1, 1))
        self.assertEqual(limits([[1], [2], [0]], 2), (1, 1, 1))
        with self.assertRaises(ValueError):
            limits([[2, 1]], 2)
        with self.assertRaises(ValueError):
            limits([[-1]], 2)

    def test_tree(self):
        self.assertEqual(tree_id([]), "4b825dc642cb6eb9a060e54bf8d69288fbee4904")
        a = dict(name="folder", mode=0o40000, type="tree", oid="f" * 40)
        b = dict(name="folder.md", mode=0o100644, type="blob", oid="e" * 40)
        self.assertEqual(tree_id([a, b]), tree_id([b, a]))
        with self.assertRaises(ValueError):
            tree_id([a, a])
        with self.assertRaises(ValueError):
            tree_id([a | {"type": "blob"}])

    def test_recorded_ranges(self):
        if not (ROOT / "results/reference_ranges.csv").is_file():
            self.skipTest("requires numerical tables")
        reader = Reader()
        verified = {(r["event"], r["member"]) for r in inspect(reader) if r["verified"]}
        expected = {
            (int(r["event"]), r["method"]): (int(r["low"]), int(r["high"]))
            for r in rows(ROOT / "results/reference_ranges.csv")
        }
        found = {}
        for e in reader.cohort():
            if (e.pr, "split") not in expected:
                continue
            q = [i for i, item in enumerate(e.meta) if (e.pr, item.number) in verified]
            names = [i for i in range(len(e.meta)) if i not in q]
            possible = {"split": [], "shared": []}
            for k in e.flags():
                anchor = e.whole[k]
                per_key = {"split": set(), "shared": set()}
                for ref in [anchor.a, *(e.data[i][k].b for i in q)]:
                    matches = frozenset(
                        i
                        for i in names
                        if e.data[i][k].b - ref >= first_increase(ref, e.data[i][k].barrier)
                    )
                    per_key["split"].add(matches)
                    ok = anchor.b - ref >= first_increase(ref, anchor.barrier)
                    per_key["shared"].add(matches if ok else frozenset())
                for mode in per_key:
                    possible[mode].append(per_key[mode])
            for mode, choices in possible.items():
                found[e.pr, mode] = attainable(names, choices)
        self.assertEqual(found, expected)
