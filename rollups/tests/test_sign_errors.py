import random
import unittest
from functools import reduce
from itertools import combinations, product
from operator import or_

from gain_bounds import Panel
from sign_errors import MODES, decide, minimum, replay, trusted_sign


def counts(mask, primary):
    return (mask & primary).bit_count(), (mask & ~primary).bit_count()


def target(masks):
    u = reduce(or_, masks, 0)
    return all(x != u for x in masks)


def compatible(pending, primary, width):
    for masks in product(range(2**width), repeat=len(pending)):
        total, rows = 0, 0
        for i, m in enumerate(masks):
            c = counts(m, primary)
            diff = sum(max(a - b, 0) for a, b in zip(c, pending[i], strict=True))
            rows += int(diff > 0)
            total += diff
        if rows <= 1:
            yield masks, total, rows


def possibilities(shown, pending, primary, width):
    result = {k: set() for k in MODES}
    for masks, total, rows in compatible(pending, primary, width):
        truth = target(shown + masks)
        if not total:
            result["trusted"].add(truth)
        if total <= 1:
            result["one_count"].add(truth)
        if rows <= 1:
            result["one_row"].add(truth)
    return result


def brute_minima(hits, panel, width):
    result = {}
    for k in range(len(hits) + 1):
        for ix in combinations(range(len(hits)), k):
            shown = tuple(hits[i] for i in ix)
            unseen = [b for i, b in enumerate(panel.bounds) if i not in ix]
            options = possibilities(shown, unseen, panel.primary, width)
            for mode, truths in options.items():
                if truths == {target(hits)}:
                    result.setdefault(mode, k)
        if len(result) == 3:
            break
    return result


class RobustSignTests(unittest.TestCase):
    def check_state(self, width, primary, shown, pending):
        total = counts(2**width - 1, primary)
        seen = counts(reduce(or_, shown, 0), primary)
        largest = max((m.bit_count() for m in shown), default=0)
        options = possibilities(shown, pending, primary, width)
        for mode, truths in options.items():
            truth = next(iter(truths)) if len(truths) == 1 else None
            self.assertIs(
                decide(total, seen, largest, pending, mode),
                truth,
                (width, primary, shown, pending, mode),
            )

    def test_all_three_row_states(self):
        n = 0
        for primary in (1, 3):
            choices = (
                list(product(range(2), repeat=2)) if primary == 1 else [(i, 0) for i in range(3)]
            )
            for rows in product([*range(4), *choices], repeat=3):
                shown = tuple(x for x in rows if isinstance(x, int))
                pending = [x for x in rows if isinstance(x, tuple)]
                self.check_state(2, primary, shown, pending)
                n += 1
        self.assertEqual(n, 855)

    def test_sign_only_across_three_categories(self):
        rng = random.Random(167019)

        # Categories of sizes 1,2,1. Give each unopened row bounds,
        # including bounds larger than the available category.
        def count(v):
            return tuple((mask & v).bit_count() for mask in (1, 6, 8))

        for _ in range(400):
            observed = [rng.randrange(16) for _ in range(rng.randrange(3))]
            pending = [tuple(rng.randrange(4) for _ in range(3)) for _ in range(rng.randrange(4))]
            sets = [
                [v for v in range(16) if all(a <= b for a, b in zip(count(v), row, strict=True))]
                for row in pending
            ]
            verdicts = set()
            for choice in product(*sets):
                rows = observed + list(choice)
                union = reduce(or_, rows, 0)
                verdicts.add(union.bit_count() > max(map(int.bit_count, rows), default=0))
            expected = next(iter(verdicts)) if len(verdicts) == 1 else None
            result = trusted_sign(
                count(15),
                count(reduce(or_, observed, 0)),
                max(map(int.bit_count, observed), default=0),
                pending,
            )
            self.assertIs(result, expected)

    def test_hindsight_and_skip(self):
        rng = random.Random(2226)
        for _ in range(144):
            n = rng.randint(1, 4)
            width = rng.randint(1, 3)
            primary = rng.randrange(2**width)
            order = rng.sample(range(n), n)
            headers = [
                rng.choice([None, (0, 0), counts(rng.randrange(2**width), primary)]) for _ in range(n)
            ]
            panel = Panel(headers, primary, width, order)
            hits = tuple(
                rng.choice(
                    [
                        i
                        for i in range(2**width)
                        if all(a <= b for a, b in zip(counts(i, primary), h, strict=True))
                    ]
                )
                for h in panel.bounds
            )
            minima = brute_minima(hits, panel, width)
            for mode in MODES:
                witness = minimum(panel, hits, mode)
                self.assertEqual(len(witness), minima[mode])
                queried = []

                def lookup(i, queried=queried, hits=hits):
                    self.assertNotIn(i, queried)
                    queried.append(i)
                    return hits[i]

                res = replay(panel, mode, lookup)
                self.assertIs(res.answer, target(hits))
                self.assertEqual(res.opened, tuple(queried))
                self.assertFalse(res.fallback)
                self.assertGreaterEqual(len(queried), len(witness))

    def test_protection_with_observed_errors(self):
        n = 0
        for headers in product(product(range(2), repeat=2), repeat=3):
            p = Panel(headers, 1, 2, [2, 0, 1])
            for masks, cost, rows in compatible(headers, 1, 2):
                for mode in ("one_count", "one_row"):
                    if mode == "one_count" and cost > 1:
                        continue
                    res = replay(p, mode, masks.__getitem__)
                    self.assertIs(res.answer, target(masks))
                    self.assertFalse(res.fallback)
                    self.assertFalse(res.noticed and rows == 0)
                    n += 1
        # Nine valid header/mask pairs per row, six exceed by one,
        # and one more exceeds by two. Each arm accepts all clean rows.
        self.assertEqual(n, 2 * 9**3 + 3 * 9**2 * (6 + 7))

    def test_overspend_and_unusable_summary(self):
        panel = Panel([(1, 0), (0, 1), None], 3, 3, [0, 1, 2])
        for mode, hits in (("trusted", [3, 0, 2]), ("one_count", [7, 0, 2]), ("one_row", [3, 5, 2])):
            record = replay(panel, mode, hits.__getitem__)
            self.assertEqual(record.answer, target(hits))
            self.assertTrue(record.noticed and record.fallback)
            self.assertEqual(len(record.opened), 3)

    # Outside the assumption, an invisible second violation may remain.
    def test_two_violations_can_hide_a_gain(self):
        panel = Panel([(1, 0), (0, 0), None], 3, 3, [0, 1, 2])
        hits = [3, 4, 2]
        record = replay(panel, "one_row", hits.__getitem__)
        self.assertTrue(target(hits))
        self.assertFalse(record.answer)
        self.assertEqual(record.opened, (0, 2))
        self.assertTrue(record.noticed)
        self.assertFalse(record.fallback)
