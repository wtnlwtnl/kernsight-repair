import itertools
import unittest

from decisions import DROPS, LETTERS
from prefix_search import boundaries, trials
from search import Oracle

STATES = {s: (s or "full") for s in DROPS}


class PrefixTests(unittest.TestCase):
    def test_exhaustive_nonmonotone_oracles(self):
        # Every 4-bit response map consistent with parent passes / full fails.
        for mask in range(1 << 14):
            passing = {LETTERS}
            passing.update(drop for i, drop in enumerate(DROPS[1:-1]) if mask >> i & 1)
            oracle = Oracle(STATES, passing)
            active = LETTERS
            prior = ""
            for removed, ok in boundaries(active, oracle):
                self.assertEqual(removed[:-1], prior)
                last = removed[-1]
                j = active.index(last)
                before = STATES["".join(sorted(prior + active[j:]))]
                after = STATES["".join(sorted(prior + active[j + 1 :]))]
                self.assertTrue(oracle.tried[before])
                self.assertFalse(oracle.tried[after])
                self.assertEqual(ok, "".join(sorted(removed)) in passing)
                prior = removed
                active = active.replace(last, "")
            self.assertTrue(ok)
            self.assertLessEqual(len(oracle.tried), 2 + 2 + 1 + 2 + 1 + 1 + 1)

    def test_single_cause_and_double(self):
        for bad in ("A", "BC", "AD", "BCD", "ABCD"):
            passes = {k for k in DROPS if set(bad) <= set(k)}
            for row in trials(STATES, passes, passes):
                self.assertEqual(row["chosen"], bad)
                self.assertEqual(row["first_success"], int(len(bad) == 1))
                self.assertEqual(row["optimal"], 1)
                self.assertEqual(row["queries"], len(set(row["visited"].split())))

    def test_first_plateau(self):
        # In ABCD, A alone fails, AB passes, ABC fails. Bisection
        # returns C, not the first historical crossing.
        passing = {LETTERS, "CD", "C"}
        record = next(trials(STATES, passing, passing))
        self.assertEqual(record["first"], "C")
        self.assertEqual(record["queries_first"], 5)

    def test_one_run_misleads(self):
        result = list(trials(STATES, set(STATES.values()), {LETTERS}))
        self.assertEqual(len(result), len(list(itertools.permutations(LETTERS))))
        self.assertTrue(all(r["valid"] == 0 and r["queries"] == 1 for r in result))

    def test_invalid(self):
        for order in ("ADE", "ABBB", "ABCD"):
            with self.assertRaises(ValueError):
                list(boundaries(order, lambda d: False))
