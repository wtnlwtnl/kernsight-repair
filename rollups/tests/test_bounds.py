import itertools
import unittest

from bounds import gain_bounds


def direct(panel):
    h = [sum(2**j for j, x in enumerate(row) if x == 1) for row in panel]
    u = [sum(2**j for j, x in enumerate(row) if x == 2) for row in panel]
    ii = [(i, j) for i, r in enumerate(panel) for j, x in enumerate(r) if x == 2]
    cs = []
    gains = []
    for assignments in itertools.product((0, 1), repeat=len(ii)):
        mat = [list(row) for row in panel]
        for (i, j), v in zip(ii, assignments):
            mat[i][j] = v
        c = sum(any(col) for col in zip(*mat))
        cs.append(c)
        gains.append(c - max(map(sum, mat)))
    return h, u, (min(cs), max(cs), min(gains), max(gains))


class BoundTests(unittest.TestCase):
    def test_exhaustive(self):
        # All 19,683 ternary 3 by 3 panels, 4^9 completions over the sweep.
        for flat in itertools.product((0, 1, 2), repeat=9):
            h, u, want = direct([flat[:3], flat[3:6], flat[6:]])
            self.assertEqual(gain_bounds(h, u), want, flat)

    def test_empty_or_invalid(self):
        for a, b in [([], []), ([0], []), ([-1], [0]), ([1], [1])]:
            with self.assertRaises(ValueError):
                gain_bounds(a, b)

    def test_asymmetric(self):
        self.assertEqual(gain_bounds([1, 2, 0], [0, 0, 1]), (2, 2, 1, 1))
        self.assertEqual(gain_bounds([1, 2, 0], [0, 0, 3]), (2, 2, 0, 1))
        self.assertEqual(gain_bounds([0, 0], [31, 31]), (0, 5, 0, 2))
        self.assertEqual(gain_bounds([0, 0], [31, 1]), (0, 5, 0, 1))
        self.assertEqual(gain_bounds([0, 0], [0, 0]), (0, 0, 0, 0))
