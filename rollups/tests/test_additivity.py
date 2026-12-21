import math
import random
import unittest
from collections import Counter
from fractions import Fraction

from additivity import (
    DESIGN,
    STATES,
    certain,
    circuit_table,
    circuits,
    incompatible,
    lp_fit,
    lp_separable,
    residual,
)


class AdditivityTests(unittest.TestCase):
    def test_all_equal_weight_comparisons(self):
        observed = Counter()
        for c in circuits():
            ids = c.plus + c.minus
            observed[len(ids)] += 1
            self.assertFalse(c.pos & c.neg)
            self.assertEqual(math.gcd(*(w for _, w in ids)), 1)
            self.assertEqual(c.mass, sum(w for _, w in ids))
            for k in range(5):
                self.assertEqual(
                    sum(w * DESIGN[i][k] for i, w in c.plus),
                    sum(w * DESIGN[i][k] for i, w in c.minus),
                )
        self.assertEqual(dict(observed), {4: 100, 5: 160, 6: 1088})
        self.assertEqual(len(circuits()), len(set(circuits())))

    def test_two_bit_exact_threshold_tie(self):
        design = ((1, 0, 0), (1, 0, 1), (1, 1, 0), (1, 1, 1))
        basis = circuit_table(design)
        self.assertEqual(len(basis), 1)
        points = (102, 100, 100, 101)
        self.assertEqual(residual(points, points, basis)[0], Fraction(3, 4))
        easy = (100, 100, 100, 100)
        self.assertEqual(residual(easy, points, basis), (0, None))
        self.assertIsNotNone(incompatible([0, 3], [1, 2], basis))
        self.assertIsNotNone(incompatible([1, 2], [0, 3], basis))
        self.assertIsNone(incompatible([0, 3], [1], basis))
        self.assertIsNone(incompatible([0, 1], [2, 3], basis))

    def test_self_is_always_equal(self):
        y, n = certain(
            ["P", "a", "b", "c"],
            {"P": (100, 105), "a": (101, 110), "b": (107, 109), "c": (99, 101)},
            "P",
            1,
            100,
        )
        self.assertEqual(y, [0, 3])
        self.assertEqual(n, [2])

    def test_design_is_complete_with_no_empty_residual(self):
        p = [sum(k * v for k, v in zip([98765431, 17, -1780, 13, 125], x)) for x in DESIGN]
        self.assertEqual(residual(p, p), (0, None))
        p[7] += 200
        gap, c = residual(p, p)
        # A single two-bit face gives 50, but 3 times the affected vertex
        # plus its opposite balances the four neighbors. This gives 75.
        self.assertEqual(gap, 75)
        self.assertEqual(c.mass, 8)
        # Matching affine predictor on the perturbation.
        errors = [abs(200 * (i == 7) - (125 - 50 * (i ^ 7).bit_count())) for i in STATES]
        self.assertEqual(gap, max(errors))
        self.assertIsNone(incompatible([], []))

    def test_independent_optimization(self):
        rng = random.Random(165760)
        for _ in range(75):
            p = rng.choice([25, 10**5, 10**9, 10**10])
            lo = [p + rng.randint(-p // 10, p // 9) for _ in STATES]
            hi = [u + rng.randint(0, p // 10) for u in lo]
            err, certificate = residual(lo, hi)
            self.assertAlmostEqual(lp_fit(lo, hi, p), float(10000 * err / p), places=5)
            if certificate:
                q = certificate
                left = sum(w * lo[i] for i, w in q.plus)
                right = sum(w * hi[i] for i, w in q.minus)
                self.assertEqual(err, Fraction(left - right, q.mass))
            y = [i for i in STATES if rng.random() < 0.45]
            n = [i for i in STATES if i not in y and rng.random() < 0.82]
            witness = incompatible(y, n)
            self.assertEqual(witness is None, lp_separable(y, n))
            if witness:
                self.assertTrue({i for i, _ in witness.plus} <= set(n))
                self.assertTrue({i for i, _ in witness.minus} <= set(y))
