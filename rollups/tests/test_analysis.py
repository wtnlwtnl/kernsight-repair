import itertools
import unittest

from evidence import min_cover, placebo, scope
from history import fit, inspect
from records import X86, Event, Member, Obs


class EvidenceTests(unittest.TestCase):
    def test_cover_exhaustion(self):
        for masks in itertools.product(range(8), repeat=4):
            rows = [{k for k in range(3) if m >> k & 1} for m in masks]
            target = set.union(*rows)
            want = next(
                k
                for k in range(5)
                if any(set().union(*c) == target for c in itertools.combinations(rows, k))
            )
            self.assertEqual(min_cover(masks), want)

    def test_no_single_best_but_no_disjoint_pair(self):
        keys = {i: {"benchmark": str(i)} for i in range(3)}
        change = Obs(100, 110, True, 0)
        e = Event(1, {}, keys, [], dict.fromkeys(keys, change), [dict.fromkeys(keys, change)] * 3)
        stats = scope(e, keys, [3, 5, 6])
        self.assertEqual((stats["no_common_best"], stats["disjoint_pair"]), (1, 0))
        self.assertEqual(stats["min_cover"], 2)

    def test_pivot_can_remove_flags(self):
        cells = {1: dict(target=X86, benchmark="b")}
        high = Obs(100, 106, True, 0.002)
        meta = [Member(3, 12, 2, True, True, True), Member(4, 1, 0, True, True)]
        e = Event(1, {}, cells, meta, {1: high}, [{1: high}, {1: high}])
        picked, rows = placebo(e, (1,), [1, 1], [0, 0])
        self.assertEqual(len(picked), 1)
        self.assertEqual(rows[-1]["d"], 0)
        self.assertEqual(rows[-1]["original_d"], 1)

    def test_changepoint(self):
        a = 10**12
        for loss in ("l1", "l2"):
            self.assertEqual(fit([a] * 5 + [a + 1] * 5, 3, loss), (5, 1))
            self.assertEqual(fit([a + 2] * 6 + [a] * 4, 3, loss), (6, -1))
            self.assertEqual(fit([a] * 10, 3, loss), (None, 0))
            self.assertEqual(fit([a] * 4 + [a + 1, a + 1] + [a] * 4, 3, loss), (None, 0))
            with self.assertRaises(ValueError):
                fit([a, a, None], 1, loss)

    def test_trace_joins(self):
        m = Obs(3, 4, True, 0.0)
        self.assertEqual(inspect(m, (1, 2, 3, 4, 5, 6), 3, 3), "ok")
        self.assertEqual(inspect(m, (1, 2, 3, 5, 5, 6), 3, 3), "different_value")
        self.assertEqual(inspect(m, (1, 2, 3, 4, 5, None), 3, 3), "interpolated")
        self.assertEqual(inspect(m, (1, 2, 3, 4, 5, None), 3, 4), "edge")
