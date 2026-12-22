"""Examples independent of the Rust tools and measured observations."""

import itertools
import random
import unittest
from collections import Counter

from blob_inputs import EMPTY, ORIGINAL, ROLES, SETTINGS, UNIT, data, schedule
from blob_profile import parse
from blob_results import FORMS, by_function, difference, expected, funcs, residuals


class BlobTest(unittest.TestCase):
    def test_roster(self):
        for role in ROLES:
            order = list(schedule(role))
            self.assertEqual(len(order), 30)
            self.assertEqual(set(order), set(itertools.product([1, 2, 3], SETTINGS)))

    def test_bytes(self):
        self.assertEqual(data("binary", 0), b"")
        self.assertEqual(data("ascii", 15)[:27], b"abcdefghijklmnopqrstuvwxyab")
        self.assertEqual(data("binary", 15)[-1], 255)
        self.assertEqual(len(data("utf8", 15)), 15 * UNIT)
        self.assertEqual(expected(ORIGINAL, "text"), 3932160)
        self.assertEqual(expected(ORIGINAL, "both"), 3932160)
        self.assertEqual(expected("b15-t0", "binary"), 1966080)
        self.assertEqual(expected("b15-t0", "text"), 0)

    def test_profile(self):
        lines = [
            "cmd: tool",
            "events: Ir",
            "fl=???",
            "fn=(1) my::thing",
            "0 4",
            "fn=other",
            "2 10",
            "fl=src",
            "fn=(1)",
            "1 5",
            "summary: 19",
        ]
        self.assertEqual(parse(lines), {"my::thing": 9, "other": 10})
        with self.assertRaises(ValueError):
            parse(lines[:-1] + ["summary: 18"])
        with self.assertRaises(ValueError):
            parse(["events: Ir", "0 10", "summary: 10"])
        with self.assertRaises(ValueError):
            parse(["events: Ir I1mr", "fn=x", "0 10 4", "summary: 10 4"])
        self.assertEqual(funcs({"a::h123456789abcdef0": [3, 2], "a": [4, 5]}, 0), {"a": 7})

    def test_match_all_assignments(self):
        names = [EMPTY, "b15-t0", "b0-t15", ORIGINAL]
        rng = random.Random(163111)
        for i in range(9):
            values = {
                (r, k): [rng.randint(1, 20) for _ in range(2)] for r in ("w", "p") for k in names
            }
            self.assertEqual(difference(values, "w", EMPTY, EMPTY), (0, (0,)))
            for model in FORMS:
                predictions = [expected(k, model) for k in names]
                errors = []
                for counts in itertools.product(*values.values()):
                    deltas = [x - y for x, y in zip(counts[:4], counts[4:])]
                    errors.append(max(abs(d - deltas[0] - p) for d, p in zip(deltas, predictions)))
                got = residuals(values, "w", model, names)
                self.assertEqual(
                    (got["min_possible"], got["max_possible"]), (min(errors), max(errors)), (i, model)
                )

    def test_aggregation_keeps_residual(self):
        sources = {}
        values = {}
        for (i, role), (j, key) in itertools.product(enumerate(ROLES), enumerate(SETTINGS)):
            s = Counter(x=11 + i + 2 * j, y=100 + i * j, z=20 + j * i**2)
            values[role, key] = [sum(s.values())] * 3
            sources[role, key] = s
        rows = list(by_function(values, sources, n=1))

        def tag(r):
            return (r["role"], r["setting"], r["metric"])

        for _, group in itertools.groupby(rows, tag):
            items = list(group)
            self.assertEqual(len(items), len({row["rank"] for row in items}))
            self.assertEqual(sum(r["effect"] for r in items), items[0]["total"])
            self.assertEqual(items[-1]["rank"], 0)
