"""Enumerate actual ternary completions and replay, with independent set logic."""

import itertools
import unittest

from partial import contrast, horizons, loss


def tables(n, m):
    for cells in itertools.product((0, 1, 2), repeat=n * m):
        a = [cells[i : i + m] for i in range(0, n * m, m)]
        h, u = ([sum(2**j for j, v in enumerate(row) if v == code) for row in a] for code in (1, 2))
        indices = [(i, j) for i, row in enumerate(a) for j, v in enumerate(row) if v == 2]

        def completions(a=a, indices=indices):
            for values in itertools.product((0, 1), repeat=len(indices)):
                active = {(i, j) for i, row in enumerate(a) for j, val in enumerate(row) if val == 1}
                active.update(p for p, v in zip(indices, values) if v)
                yield [{c for r, c in active if r == i} for i in range(n)]

        yield h, u, list(completions())


def cost(rows, ends):
    t = next((ends[i] for i, s in enumerate(rows) if s), len(rows) - 1)
    return len(set.union(*rows) - set.union(*rows[: t + 1]))


class PartialTests(unittest.TestCase):
    def test_loss_all_3x3(self):
        for h, u, complete in tables(3, 3):
            for plan in ([0, 1, 2], [1, 2, 2], [1, 1, 2], [2, 2, 2]):
                values = [cost(rows, plan) for rows in complete]
                self.assertEqual(
                    loss(h, u, [0, 1, 2], plan), (min(values), max(values)), (h, u, plan)
                )

    def test_overlap(self):
        indices = list(
            itertools.chain.from_iterable(itertools.combinations(range(3), x) for x in range(4))
        )

        def size(panel, index):
            return len(set().union(*(panel[i] for i in index)))

        for h, u, complete in tables(3, 2):
            for a, b in itertools.product(indices, repeat=2):
                values = [size(x, a) - size(x, b) for x in complete]
                self.assertEqual(contrast(h, u, a, b), (min(values), max(values)))

    def test_order(self):
        self.assertEqual(loss([0, 1, 3], [0, 2, 0], [2, 1, 0]), (0, 0))
        self.assertEqual(loss([0, 1, 3], [0, 2, 0], [0, 1, 2]), (0, 1))
        self.assertEqual(horizons([2, 1, 0, 3], [1, 0, 0, 1], "tier"), [1, 1, 3, 3])
        with self.assertRaises(ValueError):
            loss([2, 0], [0, 0], [1, 0], [1, 0])
        with self.assertRaises(ValueError):
            contrast([1, 0], [1, 0], [1], [0])
