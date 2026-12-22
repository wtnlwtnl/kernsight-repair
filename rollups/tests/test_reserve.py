"""Independent decision trees over actual row replies. No use of analytic endpoints."""

import itertools
import runpy
import unittest
from functools import cache

from records import ROOT

api = runpy.run_path(str(ROOT / "reserve.py"))
reserves = api["reserves"]


def check_game(test, primary, secondary, caps):
    """Compute every subtree's deterministic minimax cost from concrete terminal answers."""
    keys = range(1 << (primary + secondary))
    goals = ("gain", "amount", "union")
    costs = [(1,) * len(caps), tuple((i + 2) ** 2 for i in range(len(caps)))]

    def sizes(mask):
        a = (mask & ((1 << primary) - 1)).bit_count()
        return a, mask.bit_count() - a

    legal = [[r for r in keys if all(x <= y for x, y in zip(sizes(r), b, strict=True))] for b in caps]

    @cache
    def solve(rows):
        seen = largest = 0
        for item in rows:
            if item is not None:
                seen |= item
                largest = max(largest, item.bit_count())
        available = {i: caps[i] for i, r in enumerate(rows) if r is None}
        if not available:
            g = seen.bit_count() - largest
            # An integer output for each of the three questions. No ambiguity at a leaf.
            result = ((int(g > 0), g, seen), ((0, 0, 0), (0, 0, 0)))
        else:
            trees = {}
            for i in available:
                trees[i] = [solve((*rows[:i], reply, *rows[i + 1 :])) for reply in legal[i]]
            values = []
            for j in range(3):
                # Each action partitions exactly the same completions.
                replies = {r[0][j] for r in trees[next(iter(trees))]}
                values.append(next(iter(replies)) if len(replies) == 1 else None)
            optimum = tuple(
                tuple(
                    0
                    if val is not None
                    else min(
                        price[i] + max(child[1][k][j] for child in group)
                        for i, group in trees.items()
                    )
                    for j, val in enumerate(values)
                )
                for k, price in enumerate(costs)
            )
            result = (tuple(values), optimum)
        forced = reserves((primary, secondary), sizes(seen), largest, available)
        for k, price in enumerate(costs):
            test.assertEqual(result[1][k], tuple(sum(price[i] for i in forced[q]) for q in goals))
        return result

    solve((None,) * len(caps))
    n = solve.cache_info().currsize
    solve.cache_clear()
    return n


class GuaranteedViews(unittest.TestCase):
    def test_all_states(self):
        n = 0
        for a, b in [(1, 0), (1, 1), (2, 1), (0, 3)]:
            rows = list(itertools.product(range(a + 1), range(b + 1)))
            for caps in itertools.product(rows, repeat=3):
                n += check_game(self, a, b, caps)
        self.assertEqual(n, 43146)

    def test_already_nonzero_but_a_dominating_row_is_possible(self):
        # V has three items, no observed row covers more than one.
        # Row a can cover V, b can affect the amount only, c can add a key.
        r = reserves((3, 1), (3, 0), 1, {"a": (3, 0), "b": (2, 0), "c": (0, 1)})
        self.assertEqual(r, dict(gain={"a", "c"}, amount={"a", "b", "c"}, union={"c"}))
        r = reserves((3, 1), (3, 0), 1, {"b": (2, 0), "c": (0, 1)})
        self.assertEqual(r["gain"], set())
        self.assertEqual(r["amount"], {"b", "c"})

    def test_missing_and_invalid_summary(self):
        job = dict(
            targets=dict(primary=["a"], secondary=["b"]),
            rows=[
                dict(id="1", counts=None),
                dict(id="2", counts=[1, 0]),
                dict(id="3", counts=[0, 0]),
            ],
        )
        r = api["budget"](job)
        self.assertEqual(r["budgets"]["gain"]["rows"], ["1", "2"])
        job["rows"][2]["matches"] = ["a"]
        with self.assertRaisesRegex(ValueError, "undercount"):
            api["budget"](job)
