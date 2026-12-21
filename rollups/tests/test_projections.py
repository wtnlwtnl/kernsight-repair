import itertools
import random
import unittest

from projections import cap, minimum
from records import service_flag


def enumerate_all(columns, demand):
    n = len(columns)
    for k in range(1, n):
        good = []
        for subset in itertools.combinations(range(n), k):
            if all(sum(columns[i][j] for i in subset) >= v for j, v in enumerate(demand)):
                good.append(subset[0])
        if good:
            return k, good if k == 1 else []
    return n, [0] if n == 1 else []


class ProjectionTests(unittest.TestCase):
    def test_signed(self):
        for flat in itertools.product(range(-1, 2), repeat=6):
            effects = [flat[:2], flat[2:4], flat[4:]]
            for req in itertools.product((-1, 0, 2), repeat=2):
                self.assertEqual(minimum(effects, req), enumerate_all(effects, req))

    def test_random(self):
        rng = random.Random(165760)
        for _ in range(800):
            n = rng.randint(1, 8)
            p = rng.randint(1, 6)
            d = [rng.randint(-9, 17) for j in range(p)]
            x = [[rng.randint(-7, 10) for _ in range(p)] for _ in range(n)]
            self.assertEqual(minimum(x, d), enumerate_all(x, d))

    def test_cut(self):
        for a in [33, 250, 10**6, 1490021657]:
            for t in [0, 0.00015, 0.001, 0.01, 0.1, 0.25]:
                tmax = cap(a, t)
                self.assertFalse(service_flag(a, a + tmax, t))
                self.assertTrue(service_flag(a, a + tmax + 1, t))
