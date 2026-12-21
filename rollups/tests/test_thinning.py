import random
import unittest
from collections import Counter
from fractions import Fraction
from itertools import product

from balanced import outcomes
from thinning import counts, distribution, quantile


def brute(masks, n, chosen, strata):
    def quotas(value):
        return Counter(tag for j, tag in enumerate(strata) if value & (1 << j))

    def gain(value):
        sets = [{j for j in range(n) if mask & value & (1 << j)} for mask in masks]
        return len(set().union(*sets)) - max(map(len, sets))

    desired = quotas(chosen)
    sizes = [gain(x) for x in range(1 << n) if quotas(x) == desired]
    return sum(x > 0 for x in sizes), len(sizes), gain(chosen)


class Thinning(unittest.TestCase):
    def test_degenerate_and_nested(self):
        self.assertEqual(counts([0], 0, 0, []), (0, 1, 0))
        self.assertEqual(counts([0, 0], 8, 1, [1] * 8), (0, 8, 0))
        self.assertEqual(counts([2, 3, 3, 0], 4, 3, [1] * 4), (0, 6, 0))
        self.assertEqual(counts([2, 1], 4, 3, [1] * 4), (1, 6, 1))
        self.assertEqual(counts([2, 1], 4, 3, [1, 1, 2, 2]), (1, 1, 1))
        # Every pair has a shared member. No single one covers all three keys.
        self.assertEqual(counts([3, 5, 6], 3, 3, [1] * 3), (0, 3, 0))
        self.assertEqual(counts([3, 5, 6], 3, 7, [1] * 3), (1, 1, 1))

    def test_enumerate_every_three_by_three_table(self):
        for table in product(range(8), repeat=3):
            for subset in (0, 1, 5, 7):
                args = table, 3, subset, [0, 1, 0]
                self.assertEqual(counts(*args), brute(*args))

    def test_comparison_with_count_vector_algorithm(self):
        rng = random.Random(165244)
        for _ in range(100):
            n, m = rng.randint(1, 12), rng.randint(1, 8)
            strata = [rng.randrange(4) for _ in range(n)]
            masks = [rng.randrange(1 << n) for _ in range(m)]
            subset = rng.randrange(1, 1 << n)
            groups = []
            for s in set(strata):
                positions = [i for i in range(n) if strata[i] == s]
                quota = sum((subset >> i) & 1 for i in positions)
                cols = [sum(1 << j for j in range(m) if masks[j] & (1 << i)) for i in positions]
                groups.append((quota, cols))
            old = outcomes(groups, m)
            pos, total, _ = counts(masks, n, subset, strata)
            self.assertEqual(total, old.ways)
            self.assertEqual(Fraction(pos, total), old.positive)

    def test_count_distribution(self):
        mass = distribution([(1, 3), (0, 7), (2, 4), (5, 5)])
        self.assertEqual(mass, [0, Fraction(1, 3), Fraction(1, 2), Fraction(1, 6), 0])
        self.assertEqual(quantile(mass, Fraction(1, 3)), 1)
        self.assertEqual(quantile(mass, Fraction(1, 2)), 2)
        self.assertEqual(quantile(mass, 1), 3)

    def test_bad_inputs(self):
        for args in [([], 1, 1, [1]), ([2], 1, 0, [1]), ([1], 2, 3, [1]), ([2], 2, 4, [1, 2])]:
            with self.assertRaises(ValueError):
                counts(*args)
        with self.assertRaises(ValueError):
            distribution([(2, 1)])
