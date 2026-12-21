"""Independent checks of a withheld prediction and its endpoint correction."""

import itertools
import unittest

from records import Obs
from remainders import corrected, fit_others, threshold


class RemainderTests(unittest.TestCase):
    def test_withheld_row_is_not_read(self):
        w = {2: Obs(500, 520, True, 0.001)}
        data = [{2: Obs(500, 530, True, 0.001)}, None, {2: Obs(500, 490, True, 0.001)}]
        self.assertEqual(fit_others(2, 1, w, data), dict(subtract=0, sparse=0, parent=0, whole=20))
        data[2] = {2: Obs(500, 499, False, 0.002)}
        self.assertEqual(fit_others(2, 1, w, data), dict(subtract=-9, sparse=-10, parent=0, whole=20))

    def test_threshold(self):
        a = Obs(10000, 10060, True, 0.001)
        self.assertEqual(threshold(a, 50), 49)
        self.assertTrue(a.hit(50))
        b = Obs(10001, 10051, True, 0.001)
        self.assertEqual(threshold(b, 50), 50)
        self.assertFalse(b.hit(50))

    def test_fixed_endpoints(self):
        # With a known failing no-edit and successful full removal,
        # any successes at interior sizes can be summarized by one bit per size.
        for n in range(2, 9):
            for mask in itertools.product([False, True], repeat=n - 1):
                k = (*mask, True).index(True) + 1
                for clear in (True, False):
                    self.assertEqual(
                        corrected(n, k, clear), (*mask[:-1], clear, True).index(True) + 1
                    )
