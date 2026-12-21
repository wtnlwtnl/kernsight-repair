import itertools
import random
import unittest
from fractions import Fraction

from balanced import Expectation, outcomes


def oracle(groups, n):
    size = sum(r for r, _ in groups)
    envelope = gain = positive = ways = 0
    for choice in itertools.product(*(itertools.combinations(masks, r) for r, masks in groups)):
        sample = list(itertools.chain.from_iterable(choice))
        covered = sum(1 for m in sample if m)
        best = max(sum((m >> i) & 1 for m in sample) for i in range(n))
        envelope += covered
        gain += covered - best
        positive += int(covered > best)
        ways += 1
    return Expectation(
        size,
        ways,
        Fraction(positive, ways),
        Fraction(envelope, size * ways),
        Fraction(gain, size * ways),
    )


class BalanceTests(unittest.TestCase):
    def test_small(self):
        for a, b, c, d in itertools.product(range(4), repeat=4):
            for r in (1, 2):
                groups = [(r, [a, b]), (1, [c, d])]
                self.assertEqual(outcomes(groups, 2), oracle(groups, 2))

    def test_mixed(self):
        rng = random.Random(2273)
        for _ in range(120):
            n = rng.randrange(1, 8)
            groups = []
            for _ in range(rng.randrange(1, 4)):
                k = rng.randrange(1, 7)
                groups.append((rng.randrange(1, k + 1), [rng.randrange(1 << n) for _ in range(k)]))
            self.assertEqual(outcomes(groups, n), oracle(groups, n))

    def test_choose_best_on_union_of_strata(self):
        self.assertEqual(
            outcomes([(1, [1, 1]), (1, [2, 2])], 2), Expectation(2, 4, 1, 1, Fraction(1, 2))
        )

    def test_unsupported(self):
        for groups in ([], [(2, [1])], [(1, [4])], [(0, [])], [(-1, [2])]):
            with self.assertRaises(ValueError):
                outcomes(groups, 2)
