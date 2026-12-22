import unittest
from itertools import product

from gain_bounds import Panel
from plateau import evaluate, stopped, trail


class Stability(unittest.TestCase):
    def test_no_stop_in_initial_empties_or_on_the_first_result(self):
        p = Panel([None] * 6, 1, 1, range(6))
        data = (0, 0, 0, 1, 0, 1)
        table = list(trail(p, data.__getitem__))
        self.assertEqual([v["cardinality"] for _, v, _ in table], [0, 0, 0, 0, 0, 1, 2])
        self.assertIn(("cardinality", 2, 6, True), list(stopped(table)))
        self.assertIn(("union", 3, 6, False), list(stopped(table)))

    def test_a_replacement_can_preserve_size(self):
        p = Panel([None] * 3, 1, 2, [0, 1, 2])
        results = list(trail(p, (1, 3, 2).__getitem__))
        self.assertEqual(results[2][1], {"cardinality": 1, "family": 0, "union": 0})
        self.assertEqual(results[3][1], {"cardinality": 2, "family": 1, "union": 1})

    def test_no_lookahead_skip_provably_empty_only(self):
        p = Panel([None, (0, 9), (3, 0), (3, 0)], 7, 3, [0, 3, 2, 1])
        read = []

        def lookup(i):
            read.append(i)
            return 7

        t = trail(p, lookup)
        self.assertFalse(next(t)[0].sign)
        self.assertFalse(read)
        self.assertTrue(next(t)[0].union_exact)
        self.assertEqual(read, [3])
        self.assertEqual(list(t)[-1][2], (3, 2, 0))

    def test_both_error_directions(self):
        p = Panel([None] * 4, 3, 2, range(4))
        for hits, kind in [((1, 1, 2, 2), "false_negative"), ((1, 2, 2, 3), "false_positive")]:
            out = evaluate(p, hits.__getitem__, [0, 1], list("abcd"), "toy", 0)
            example = next(r for r in out if r["rule"] == "cardinality" and r["k"] == 1)
            self.assertEqual(example[kind], 1)
            self.assertEqual(example["uncertain_sign"], 1)

    def test_zero_candidate_and_empty_true_union(self):
        p = Panel([(0, 1), (0, 0)], 3, 2, [0, 1])
        out = evaluate(p, self.fail, [0, 1], list("ab"), "toy", 0)
        self.assertTrue(all(r["reads"] == 0 and r["wrong_sign"] == 0 for r in out))
        p = Panel([None] * 3, 1, 1, [0, 1, 2])
        results = list(trail(p, lambda _: 0))
        self.assertIn(("first", 0, 3, False), list(stopped(results)))
        self.assertIn(("bound_sign", 0, 0, True), list(stopped(results)))

    def test_brute_force_first_prefix(self):
        # Ambiguous until every completion agrees, for three independent outcomes.
        p = Panel([None] * 3, 1, 2, [0, 1, 2])
        for hits in product(range(4), repeat=3):
            costs = {rule: cost for rule, k, cost, _ in stopped(list(trail(p, hits.__getitem__)))}
            earliest = {}
            for i in range(4):
                possible = {"sign": set(), "amount": set(), "union": set()}
                for tail in product(range(4), repeat=3 - i):
                    a, b, c = obs = hits[:i] + tail
                    union = a | b | c
                    amount = union.bit_count() - max(v.bit_count() for v in obs)
                    possible["sign"].add(bool(amount))
                    possible["amount"].add(amount)
                    possible["union"].add(union)
                for name, answers in possible.items():
                    if len(answers) == 1:
                        earliest.setdefault(name, i)
            self.assertEqual(earliest, {t: costs["bound_" + t] for t in earliest})
