import itertools
import random
import unittest

from margins import Key, assess, clears, cover, rivals


class MarginTests(unittest.TestCase):
    def test_inclusive_and_direction(self):
        self.assertTrue(clears((1002,), (1000,), 20))
        self.assertFalse(clears((1001,), (1000,), 20))
        self.assertFalse(clears((10**19,), (10**19,), 0))
        self.assertTrue(clears((10**19 + 1,), (10**19,), 0))

    def test_joint_challenger_and_any_disputed_candidate(self):
        k = Key(
            1,
            "sample",
            7,
            frozenset([0, 1]),
            frozenset([0, 1, 2]),
            ((103, 100), (100, 103), (88, 88), (100, 100), (90, 90)),
        )
        # The fastest way to exceed the third member would use a disputed match.
        self.assertEqual(rivals(k, None), (None, None, None, 0, 0))
        # Each machine has a challenger to member 3 but it is not the same PR.
        self.assertEqual(rivals(k, 0), (None, None, None, None, 0))
        self.assertEqual(rivals(k, 20), (None, None, None, None, 0))

    def test_triangle(self):
        # Each PR matches two out of three keys and every pair has a common PR.
        # All three keys are necessary to exclude all three candidates.
        keys = []
        for k in range(3):
            hit = frozenset(range(3)) - {k}
            keys.append(
                Key(k, "base", None, hit, hit, tuple((1003 if j in hit else 1000,) for j in range(3)))
            )
        panels, evidence = assess(10, "original", [3, 4, 5], keys, (3, 1))
        self.assertEqual([p["exhibit"] for p in panels], [3, 3, 3, 3, 0, 0])
        self.assertEqual(len(evidence), 12)
        self.assertTrue(all(p["names"] == 1 for p in panels if p["minimum"]))

    def test_choose_the_candidate_again(self):
        keys = []
        for k, hits, values in (
            (0, [0], [1100, 1000]),
            (1, [0], [1100, 1000]),
            (2, [1], [1000, 1001]),
        ):
            match = frozenset(hits)
            keys.append(Key(k, "one", None, match, match, tuple((v,) for v in values)))
        p, _ = assess(8, "original", [1, 2], keys, (3, 1))
        self.assertEqual([q["minimum"] for q in p], [1, 1, 1, 0, 0, 0])
        # At 0.1% the comparison at equality still counts.
        switched = [t._replace(counts=((1001,), (1000,))) for t in keys[:2]]
        switched.append(keys[2]._replace(counts=((1000,), (1010,))))
        p, _ = assess(8, "original", [1, 2], switched, (3, 1))
        self.assertEqual([q["candidate"] for q in p][:4], [1, 1, 1, 2])

    def test_random_vs_all_subsets(self):
        r = random.Random(423)
        for _ in range(300):
            n, m = r.randrange(1, 8), r.randrange(1, 9)
            masks = {k: r.randrange(1 << n) for k in range(m)}
            names = {k: r.randrange(3) for k in masks}
            solutions = [
                q
                for size in range(1, m + 1)
                for q in itertools.combinations(masks, size)
                if all(any(masks[k] >> j & 1 for k in q) for j in range(n))
            ]
            got = cover(masks, names, n)
            if not solutions:
                self.assertEqual(got, ())
            else:
                self.assertIn(got, solutions)
                self.assertEqual(len(got), len(solutions[0]))
                pairs = [q for q in solutions if len(q) == 2 and names[q[0]] != names[q[1]]]
                if len(got) == 2 and pairs:
                    self.assertIn(got, pairs)
