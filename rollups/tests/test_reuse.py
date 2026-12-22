"""Check universal stopping directly over completions, target lists and sets of opened rows."""

import unittest
from functools import lru_cache
from itertools import combinations, product
from random import Random

from reuse import advise, challenges, escape, maximal
from reuse_eval import minimum, reveal


def subsets(values):
    return [frozenset(s) for n in range(len(values) + 1) for s in combinations(values, n)]


def form(primary, secondary, caps):
    return dict(
        targets=dict(primary=list(primary), secondary=list(secondary)),
        rows=[dict(id=str(i), counts=list(c) if c is not None else None) for i, c in enumerate(caps)],
    )


def directly(rows, target):
    union = set()
    largest = 0
    for row in rows:
        union.update(row & target)
        largest = max(largest, len(row & target))
    return len(union) - largest


class ReuseTests(unittest.TestCase):
    def test_same_total_and_union_allow_opposite_answers(self):
        doc = form("abc", "", [(2, 0)] * 3)
        known = {"0": set("ab"), "1": set("bc")}
        state = reveal(doc, known, known)
        a = advise(state, query=["a", "c"])
        self.assertEqual(a["gain_on_full_list"], [1, 1])
        self.assertEqual(a["example"]["target"], ["a", "c"])
        self.assertIsNone(a["query_gain"])
        self.assertEqual(a["next"], "2")
        for choice, ans in (("ac", 0), ("b", 1)):
            data = known | {"2": set(choice)}
            c = advise(reveal(doc, data, data), query=["a", "c"])
            self.assertEqual(c["query_gain"], ans)

    def test_violated_bound_requires_remaining_details(self):
        doc = form("abc", "", [(0, 0)] * 3)
        truth = {"0": {"a"}, "1": set(), "2": {"a", "b"}}
        self.assertEqual(advise(reveal(doc, truth, ["0"]))["next"], "1")
        final = reveal(doc, truth, truth)
        self.assertEqual(advise(final, query=["a", "c"])["query_gain"], 0)
        with self.assertRaises(ValueError):
            advise(final, query=["d"])

    def test_all_matched_is_easier_than_all_subsets(self):
        # Three incomparable rows. Every pair fits an opened row.
        doc = form("abc", "de", [(3, 2)] * 3 + [(2, 0)])
        known = {"0": set("abde"), "1": set("bcde"), "2": set("acde")}
        self.assertTrue(advise(reveal(doc, known, known))["stop"])
        frontier = challenges((set("abc"), set("de")), maximal(known))
        self.assertIsNone(escape(frontier, (2, 2)))
        self.assertEqual(set(escape(frontier, (3, 0))), set("abc"))

    def test_missed_key_and_zero_exception(self):
        doc = form("ab", "c", [(1, 0), (1, 0), (0, 1)])
        known = {"0": {"a"}, "1": {"b"}}
        e = advise(reveal(doc, known, known), policy="total")["example"]
        self.assertEqual(set(e["target"]), set("ac"))
        self.assertEqual(e["if_only_this_row_changes"], 1)
        # If all uninspected rows can only take a single common key, every subset has zero gain.
        empty = form("a", "bc", [(1, 0)] * 4)
        self.assertEqual(advise(empty, query=["c", "a"])["query_gain"], 0)
        self.assertEqual(minimum(empty, {str(i): set() for i in range(4)}), [])

    def test_not_a_worst_case_optimal_policy(self):
        doc = form("ab", "", [(2, 0)] * 7)
        truth = {str(i): set("ab" if i == 6 else "a") for i in range(7)}
        self.assertEqual(minimum(doc, truth), ["6"])
        read = []
        while not (a := advise(reveal(doc, truth, read)))["stop"]:
            read.append(a["next"])
        self.assertEqual(len(read), 7)

    def check_space(self, primary, secondary, headers):
        keys = subsets(primary + secondary)
        names = list(map(str, range(3)))
        masks = subsets(names)
        possible = {
            c: [
                s
                for s in keys
                if c is None or (len(s & set(primary)) <= c[0] and len(s & set(secondary)) <= c[1])
            ]
            for c in headers
        }

        @lru_cache(None)
        def values(r):
            return tuple(directly(r, s) for s in keys)

        count = 0
        for caps in product(headers, repeat=3):
            doc = form(primary, secondary, caps)
            choices = [possible[c] for c in caps]
            for outcomes in product(*choices):
                truth = dict(zip(names, outcomes))
                count += 1
                best = 4
                for mask in masks:
                    allowed = [
                        (r,) if name in mask else free
                        for name, r, free in zip(names, outcomes, choices)
                    ]
                    results = {values(tuple(r)) for r in product(*allowed)}
                    signs = {tuple(v > 0 for v in h) for h in results}
                    state = advise(reveal(doc, truth, mask))
                    self.assertEqual(len(results) == 1, len(signs) == 1)
                    self.assertEqual(state["stop"], len(results) == 1)
                    if len(results) == 1:
                        best = min(best, len(mask))
                    else:
                        self.assertIn(state["next"], set(names) - mask)
                self.assertEqual(len(minimum(doc, truth)), best)
        return count

    def test_every_two_key_state(self):
        split = self.check_space("a", "b", [(0, 0), (1, 0), (0, 1), (1, 1), None])
        together = self.check_space("ab", "", [(0, 0), (1, 0), (2, 0), None])
        self.assertEqual((split, together), (2197, 1728))

    def test_frontier_against_arbitrary_subsets(self):
        rng = Random(206)
        for _ in range(120):
            k = rng.randrange(1, 8)
            keys = "abcdefgh"
            groups = (set(keys[:k]), set(keys[k:]))
            family = {
                i: set(rng.sample(keys, rng.randrange(1, 9))) for i in range(rng.randrange(1, 10))
            }
            frontier = challenges(groups, maximal(family))
            candidates = [s for s in subsets(keys) if not any(s <= h for h in family.values())]
            for a, b in product(range(k + 1), range(9 - k)):
                real = any(len(s & groups[0]) <= a and len(s & groups[1]) <= b for s in candidates)
                witness = escape(frontier, (a, b))
                self.assertEqual(real, witness is not None)
                if real:
                    self.assertIn(frozenset(witness), candidates)


if __name__ == "__main__":
    unittest.main()
