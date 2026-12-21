"""Check the standalone triage utility without access to a study archive."""

import json
import runpy
import unittest
from itertools import product
from pathlib import Path

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "triage.py"))
advise = api["advise"]


def labels(bits):
    return [x for k, x in enumerate("ab") if bits & (1 << k)]


def state(rows, split):
    t = [
        dict(id=str(i), counts=list(r) if isinstance(r, tuple) else None) for i, r in enumerate(rows)
    ]
    for j, r in enumerate(rows):
        if isinstance(r, int):
            t[j]["matches"] = labels(r)
    return dict(
        targets=dict(primary=["a"] if split else ["a", "b"], secondary=["b"] if split else []), rows=t
    )


def brute(doc):
    options = [None if "matches" not in row else row["matches"] for row in doc["rows"]]
    tables = {t: [] for t in api["TRUST"]}
    for assignments in product(
        *[[v] if v is not None else [labels(i) for i in range(4)] for v in options]
    ):
        excess = wrong = 0
        for hits, r in zip(assignments, doc["rows"], strict=True):
            if r["counts"] is None:
                continue
            err = sum(
                max(0, len(set(hits).intersection(cat)) - b)
                for cat, b in zip(doc["targets"].values(), r["counts"], strict=True)
            )
            wrong += int(err > 0)
            excess += err
        u = len(set().union(*assignments))
        g = u - max(map(len, assignments))
        for mode, cost in zip(tables, [wrong > 0, excess > 1, wrong > 1], strict=True):
            if not cost:
                tables[mode].append((g, u))
    for mode, outcomes in tables.items():
        if outcomes:
            g, u = zip(*outcomes, strict=True)
            yield mode, [min(g), max(g)], [min(u), max(u)]


class AdviserTests(unittest.TestCase):
    def check_completions(self, doc, mode, g, u):
        result = advise(doc, trust=mode, witnesses=True)
        examples = result["completions"]
        self.assertEqual([examples[k]["additional"] for k in ("minimum", "maximum")], g)
        self.assertEqual(examples["minimum"]["union"], u[0])
        self.assertEqual(max(v["union"] for v in examples.values()), u[1])
        for proposal in examples.values():
            data = proposal["hypothetical"]
            self.assertEqual(set(data), {row["id"] for row in doc["rows"] if "matches" not in row})
            completed = [
                dict(r, matches=data[r["id"]]) if r["id"] in data else r.copy() for r in doc["rows"]
            ]
            scored = advise(doc | {"rows": completed}, trust=mode)
            self.assertFalse(scored["assumption_failed"])
            self.assertEqual(scored["additional_bounds"], [proposal["additional"]] * 2)
            self.assertEqual(scored["union_bounds"], [proposal["union"]] * 2)

    def test_three_rows_all_questions(self):
        n = 0
        for split in (True, False):
            closed = list(product(range(2), repeat=2)) if split else [(k, 0) for k in range(3)]
            for pattern in product([*range(4), *closed], repeat=3):
                doc = state(pattern, split)
                for mode, g, u in brute(doc):
                    self.check_completions(doc, mode, g, u)
                    for goal, resolved in (
                        ("gain", g[0] > 0 or g[1] == 0),
                        ("amount", g[0] == g[1]),
                        ("union", u[0] == u[1]),
                    ):
                        r = advise(doc, goal, mode)
                        self.assertEqual((r["additional_bounds"], r["union_bounds"]), (g, u))
                        self.assertIs(r["stop"], resolved)
                        if resolved:
                            self.assertIsNone(r["next"])
                        else:
                            self.assertNotIn("matches", doc["rows"][int(r["next"])])
                        n += 1
        self.assertEqual(n, 855 * 9)

    def test_use_room_that_does_not_displace_other_keys(self):
        doc = dict(
            targets=dict(primary=["a", "b", "c"], secondary=["d", "e", "f"]),
            rows=[dict(id="flexible", counts=[3, 3]), dict(id="restricted", counts=[3, 0])],
        )
        self.check_completions(doc, "verified", [0, 3], [0, 6])
        self.assertEqual(
            advise(doc, witnesses=True)["completions"]["maximum"]["hypothetical"],
            {"flexible": ["d", "e", "f"], "restricted": ["a", "b", "c"]},
        )

    def test_spent(self):
        doc = state([1, (0, 0), (1, 0)], True)
        doc["rows"][0]["counts"] = [0, 0]
        for mode, g, u in brute(doc):
            self.check_completions(doc, mode, g, u)
            r = advise(doc, "amount", mode)
            self.assertEqual((r["additional_bounds"], r["union_bounds"]), (g, u))
            self.assertFalse(r["assumption_failed"])
        r = advise(doc, witnesses=True)
        self.assertIsNone(r["completions"])
        self.assertTrue(r["assumption_failed"])
        self.assertFalse(r["stop"])
        doc["rows"][1]["matches"] = ["b"]
        doc["rows"][2]["matches"] = []
        self.assertTrue(advise(doc)["assumption_failed"])
        self.assertTrue(advise(doc)["stop"])
        self.assertTrue(advise(doc)["additional_exists"])

    def test_known_empty_distinct_from_unseen(self):
        doc = state([1, (0, 0)], True)
        doc["rows"][1]["counts"] = None
        self.assertEqual(advise(doc)["next"], "1")
        doc["rows"][1]["matches"] = []
        self.assertFalse(advise(doc)["additional_exists"])

    def test_reject_bad_documents(self):
        good = state([1, (0, 0)], True)
        for rows in (
            [],
            [{}, {}],
            [{"id": "a"}],
            [{"id": "a", "counts": [True, 0]}],
            [{"id": "a", "counts": [-1, 0]}],
            [{"id": "a", "counts": [2, 1], "matches": ["a", "a"]}],
            [{"id": "b", "counts": None, "matches": ["c"]}],
            [{"id": "b", "counts": None, "answers": {}}],
            [{"id": "a", "counts": None}] * 2,
        ):
            with self.assertRaises(ValueError):
                advise(good | {"rows": rows})
        with self.assertRaises(ValueError):
            advise(good | {"targets": {"primary": ["a"], "secondary": ["a"]}})
        with self.assertRaises(ValueError):
            json.loads('{"x":true,"x":false}', object_pairs_hook=api["unique_object"])
