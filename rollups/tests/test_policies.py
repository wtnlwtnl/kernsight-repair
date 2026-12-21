import itertools
import unittest

from bounds import union_masks
from policies import random_all_evidence, random_budget, random_first, run


class PolicyTests(unittest.TestCase):
    def test_no_future(self):
        def execute(key):
            exposed = []

            def ask(i):
                self.assertEqual(i, len(exposed))
                exposed.append(i)
                if i > 1:
                    self.fail("policy read beyond exposed prefix")
                return [0, 1][i]

            return run([0, 1, 2, 3], [0, 0, 1, 2], ask, 2, key)

        self.assertEqual(execute("first"), (2, 1))
        self.assertEqual(execute("tier"), (2, 1))

    def test_tier(self):
        tests = [0, 1, 2, 4]
        self.assertEqual(run([0, 1, 2, 3], [0, 0, 0, 1], tests.__getitem__, 3, "tier"), (3, 2))
        self.assertEqual(run([0, 1, 2, 3], [0, 0, 0, 1], tests.__getitem__, 3, "one_more"), (3, 2))
        self.assertEqual(run([3, 2, 1, 0], [0, 0, 0, 1], tests.__getitem__, 3, "first"), (1, 1))
        self.assertEqual(run([0, 1, 2, 3], [0, 0, 0, 1], tests.__getitem__, 3, "budget", 10), (4, 3))
        self.assertEqual(run([0, 1, 2, 3], [0, 0, 0, 1], lambda i: 0, 3, "first"), (4, 0))

    def test_random_formulas(self):
        for hits in itertools.product(range(4), repeat=4):
            union = union_masks(hits).bit_count()
            outcomes = [
                run(order, [0] * 4, hits.__getitem__, 2, "first")
                for order in itertools.permutations(range(4))
            ]
            c, m = random_first(hits)
            self.assertAlmostEqual(c, sum(t.cost for t in outcomes) / 24)
            self.assertAlmostEqual(m, sum(t.matched for t in outcomes) / 24)
            self.assertAlmostEqual(
                random_all_evidence(hits), sum(t.matched == union for t in outcomes) / 24
            )
            for k in range(1, 6):
                results = [union_masks(x[:k]).bit_count() for x in itertools.permutations(hits)]
                self.assertAlmostEqual(random_budget(hits, k).matched, sum(results) / 24)
