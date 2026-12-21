import unittest
from itertools import permutations
from statistics import mean

from continuation import fixed, uniform


class ContinuationTest(unittest.TestCase):
    def test_expected_cost_and_coverage(self):
        for first, rest, d in [
            (0, [3, 2, 1, 1], 2),
            (1, [2, 4, 0, 2, 1], 3),
            (1, [2, 4, 0, 2, 1], 4),
            (0, [], 1),
            (7, [0, 0, 0], 3),
            (1, [1, 1, 0, 1], 3),
            (14, [3, 4, 6, 7, 8], 4),
        ]:
            for cap in range(len(rest) + 1):
                vals = [fixed(first, s, cap, d) for s in permutations(rest)]
                for actual, column in zip(uniform(first, rest, cap, d), zip(*vals), strict=True):
                    self.assertAlmostEqual(actual, mean(column))

    def test_two_stopping_targets(self):
        # All attainable matches can be covered while a flag remains unmatched.
        self.assertEqual(uniform(1, [0, 1, 0], 3, 2), (1, 0, 3))
        self.assertEqual(uniform(1, [0, 1, 0], 3, 1), (1, 0, 0))
        self.assertEqual(uniform(1, [0, 2, 0], 3, 2), (2, 0, 2))

    def test_invalid(self):
        for r in [(-1, 1), (3, 1), (1, 0)]:
            with self.assertRaises(ValueError):
                uniform(1, [1], *r)
