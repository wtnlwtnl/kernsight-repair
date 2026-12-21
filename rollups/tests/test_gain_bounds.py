import random
import unittest
from functools import reduce
from itertools import combinations, product
from operator import or_

from gain_bounds import Panel, level, optima


def counts(rows):
    return reduce(or_, rows, 0).bit_count()


def value(rows):
    return counts(rows) - max((h.bit_count() for h in rows), default=0)


def completions(headers, primary, width, known):
    options = []
    for i, header in enumerate(headers):
        if i in known:
            options.append([known[i]])
        else:
            options.append(
                [
                    k
                    for k in range(2**width)
                    if header is None
                    or (
                        (k & primary).bit_count() <= header[0]
                        and (k & ~primary).bit_count() <= header[1]
                    )
                ]
            )
    return product(*options)


def brute(headers, primary, width, known):
    matrices = list(completions(headers, primary, width, known))
    return min(map(value, matrices)), max(map(value, matrices)), max(map(counts, matrices))


class SharpGainTests(unittest.TestCase):
    def test_cut(self):
        for caps in product(range(5), repeat=4):
            for target in range(sum(caps) + 1):
                v = level(target, caps)
                self.assertGreaterEqual(sum(min(x, v) for x in caps), target)
                if v:
                    self.assertLess(sum(min(x, v - 1) for x in caps), target)
        with self.assertRaises(ValueError):
            level(6, [1, 1, 3])

    def test_exhaustive_distinct_and_same_categories(self):
        n = 0
        for primary in (1, 3):
            choices = (
                list(product(range(2), repeat=2)) if primary == 1 else [(i, 0) for i in range(3)]
            )
            # Each row may be open with a specific mask (4 options) or
            # closed with one of the distinct effective pairs of bounds.
            for rows in product([*range(4), *choices], repeat=3):
                known = {i: r for i, r in enumerate(rows) if isinstance(r, int)}
                h = [None if i in known else r for i, r in enumerate(rows)]
                result = Panel(h, primary, 2, [0, 1, 2]).evaluate(known)
                self.assertEqual(
                    (result.low, result.high, result.union_high), brute(h, primary, 2, known)
                )
                n += 1
        self.assertEqual(n, 855)

    def test_repeated_categories_and_partial_details(self):
        gen = random.Random(7412)
        for _ in range(300):
            width = gen.randint(2, 6)
            primary = gen.randrange(2**width)
            headers = [
                (gen.randint(0, 4), gen.randint(0, 4)),
                None,
                (gen.randint(0, 4), gen.randint(0, 4)),
                None,
            ]
            observed = {1: gen.randrange(2**width), 3: gen.randrange(2**width)}
            panel = Panel(headers, primary, width, [1, 2, 0, 3])
            result = panel.evaluate(observed)
            self.assertEqual(
                (result.low, result.high, result.union_high), brute(headers, primary, width, observed)
            )

    def test_union_is_a_different_question(self):
        covered = Panel([(1, 0), (1, 0), (2, 0)], 3, 2, [0, 1, 2]).evaluate({0: 1, 1: 2})
        self.assertTrue(covered.union_exact)
        self.assertFalse(covered.sign)
        early = Panel([(1, 0)] * 3, 7, 3, [0, 1, 2]).evaluate({0: 1, 1: 2})
        self.assertFalse(early.union_exact)
        self.assertTrue(early.sign)
        self.assertFalse(early.exact)
        self.assertEqual((early.low, early.high), (1, 2))

    def test_all_subsets_with_partial_summaries(self):
        h = [(1, 0), None, (1, 1)]
        p = Panel(h, 1, 2, [0, 1, 2])
        for full in completions(h, 1, 2, {}):
            expected = value(full)
            sign = exact = len(h)
            for n in range(len(h) + 1):
                for ix in combinations(range(len(h)), n):
                    lo, hi, _ = brute(h, 1, 2, {i: full[i] for i in ix})
                    if lo > 0 or hi == 0:
                        sign = min(sign, n)
                    if lo == hi:
                        exact = min(exact, n)
            result = optima(p, full)
            self.assertEqual(tuple(map(len, result)), (sign, exact))
            for policy in ("path", "display", "capacity"):
                queried = []

                def access(i, queried=queried, full=full):
                    self.assertNotIn(i, queried)
                    queried.append(i)
                    return full[i]

                for indices, state in p.walk(policy, access):
                    self.assertEqual(tuple(queried), indices)
                    self.assertLessEqual(state.low, expected)
                    self.assertGreaterEqual(state.high, expected)
                self.assertTrue(state.exact)
                self.assertGreaterEqual(len(queried), exact)

    def test_impossible_transcripts(self):
        p = Panel([(1, 1), None], 3, 3, [0, 1])
        for bad in ({0: 3}, {1: 8}, {2: 0}):
            with self.assertRaises(ValueError):
                p.evaluate(bad)
