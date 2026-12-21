import random
import unittest
from collections import Counter
from fractions import Fraction
from itertools import permutations

from detail_order import DECISIONS, ORDERS, distribution
from gain_bounds import Panel


def explicit(panel, hits, order, goal):
    """Draw a complete permutation, reorder stably by count if needed, then replay it."""
    counts = Counter()
    for indices in permutations(range(len(hits))):
        trial = Panel(panel.headers, panel.primary, panel.full.bit_count(), indices)
        policy = "path" if order == "uniform" else "display"
        for opened, state in trial.walk(policy, hits.__getitem__):
            if getattr(state, goal):
                counts[len(opened)] += 1
                break
    return {cost: Fraction(n, counts.total()) for cost, n in counts.items()}


class CostDistribution(unittest.TestCase):
    def test_permutations(self):
        rng = random.Random(165760)
        for n in range(1, 6):
            for _ in range(6):
                hits = [rng.randrange(16) for _ in range(n)]
                primary = 0b0101
                headers = [
                    (
                        int(x & primary).bit_count() + rng.randrange(2),
                        int(x & ~primary).bit_count() + rng.randrange(2),
                    )
                    if rng.randrange(3)
                    else None
                    for x in hits
                ]
                panel = Panel(headers, primary, 4, range(n))
                for order in ORDERS:
                    for goal in DECISIONS:
                        self.assertEqual(
                            distribution(panel, hits, order, goal), explicit(panel, hits, order, goal)
                        )

    def test_certificates_can_be_expensive_to_find(self):
        for n in range(2, 10):
            zero = Panel([(2, 0)] * n, 3, 2, range(n))
            positive = Panel([(1, 0)] * n, 3, 2, range(n))
            for goal in DECISIONS:
                for order in ORDERS:
                    first = distribution(zero, [1] * (n - 1) + [3], order, goal)
                    self.assertEqual(first, {i: Fraction(1, n) for i in range(1, n + 1)})
                    second = distribution(positive, [0] * (n - 2) + [1, 2], order, goal)
                    self.assertEqual(
                        second, {i: Fraction(2 * (i - 1), n * (n - 1)) for i in range(2, n + 1)}
                    )

    def test_known_and_bad_rows(self):
        panel = Panel([(0, 0), (20, 0)], 1, 1, [1, 0])
        self.assertEqual(distribution(panel, [0, 1], "uniform", "exact"), {0: 1})
        with self.assertRaises(ValueError):
            distribution(panel, [1, 0], "uniform", "exact")
        with self.assertRaises(ValueError):
            distribution(panel, [0, 1], "uniform", "maybe")
