"""Censoring is not a negative result, even with a published zero."""

import unittest

from all_alerts import aggregate, evaluate
from records import DIMS, X86, Event, Member, Obs

HIT = Obs(100, 110, True, 0.025)
MISS = Obs(100, 100, False, 0.025)


def scenario(values, counts, table=12, targets=2):
    cells = {
        k: {
            **dict(zip(DIMS, [str(k), "opt", "full", X86, "llvm", "1"], strict=True)),
            "category": "primary",
        }
        for k in range(targets)
    }
    names = [Member(i, 1, 0, True, True) for i in range(1, len(values) + 1)]
    event = Event(999, {}, cells, names, dict.fromkeys(cells, HIT), values)
    headers = [
        dict(
            member=i,
            table=table,
            version="v" + str(i),
            primary=k,
            secondary=0 if k is not None else None,
        )
        for i, k in enumerate(counts, 1)
    ]
    records = list(evaluate(event, "test", headers))
    return {(r["mode"], r["goal"]): r for r in records}


class AlertTests(unittest.TestCase):
    def test_no_table_even_when_obvious(self):
        a = scenario([{}, {}], [None, None], table=None, targets=1)
        self.assertEqual(a["public", "gain"]["with_all_cells"], 1)
        self.assertEqual(a["public", "gain"]["decided"], 0)
        self.assertEqual(a["public", "union"]["with_all_cells"], 0)

    def test_zero_on_unsupported_member_is_only_conditional(self):
        a = scenario([{0: HIT, 1: MISS}, {0: MISS}], [1, 0])
        for question in ("gain", "amount", "union"):
            self.assertTrue(a["public", question]["conditional_only"])
            self.assertFalse(a["public", question]["verified"])
            self.assertFalse(a["masked", question]["decided"])
            self.assertFalse(a["all_supported", question]["decided"])

    def test_reader_abstains_before_decisive_member(self):
        a = scenario([{}, {0: HIT, 1: HIT}], [None, None])
        self.assertEqual(a["public", "gain"]["first_block"], 1)
        self.assertTrue(a["all_supported", "gain"]["verified"])
        self.assertEqual(a["all_supported", "gain"]["opened"], 1)
        self.assertTrue(a["all_supported", "union"]["verified"])
        totals = list(aggregate(list(a.values())))
        self.assertEqual(len(totals), 18)
        self.assertTrue(all(r["with_all_cells"] == 1 for r in totals))

    def test_one_target_is_informative_only_for_gain(self):
        a = scenario([{}, {}], [None, None], targets=1)
        self.assertTrue(a["public", "gain"]["verified"])
        self.assertTrue(a["public", "amount"]["verified"])
        self.assertFalse(a["public", "union"]["verified"])

    def test_wrong_parent_is_a_gap(self):
        a = scenario([{0: HIT, 1: Obs(99, 120, True, 0.025)}, {}], [None, None])
        self.assertEqual(a["public", "gain"]["first_block"], 1)
        self.assertEqual(a["public", "gain"]["supported"], 0)
        self.assertEqual(a["public", "gain"]["with_all_cells"], 0)
