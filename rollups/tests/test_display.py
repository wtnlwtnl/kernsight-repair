import unittest
from fractions import Fraction
from itertools import permutations, product

from certificates import allowed, arbitrary, damage, fixed, minimum, replay
from display import demand_order, ranked
from display_extract import actions, parse


def diagnostic(query, rows):
    return (
        "### [Instruction count](https://perf.rust-lang.org/compare.html?start="
        + "a" * 40
        + "&end="
        + "b" * 40
        + "&stat=instructions:u"
        + query
        + ")\r\n"
        + rows
    )


def union(table):
    value = 0
    for x in table:
        value |= x
    return value


def brute(hits, possible):
    # Directly enumerate observed transcripts and valid hidden completions.
    # Two categories with one key each. Every submask respects its count.
    n = len(hits)
    choices = [tuple(m for m in range(4) if not m & ~mask) for mask in possible]
    target = union(hits)
    out = n
    for mask in range(1 << n):
        if mask.bit_count() >= out:
            continue
        opened = [i for i in range(n) if mask & (1 << i)]
        if union(hits[i] for i in opened) != target:
            continue
        missing = [c for i, c in enumerate(choices) if i not in opened]
        if all(not union(data) & ~target for data in product(*missing)):
            out = mask.bit_count()
    return out


class Display(unittest.TestCase):
    def test_heading_and_counts(self):
        table = (
            "| Regressions ❌ <br /> (primary) | - | - | - |\r\n"
            "| Regressions ❌ <br /> (secondary) | - | - | 31 |\r\n"
            "### [Cycles](https://example.org)\r\n"
            "| Regressions ❌ <br /> (primary) | - | - | 1 |\r\n"
        )
        a, b = "a" * 40, "b" * 40
        for query in ("", "&tab=compile"):
            data = diagnostic(query, table)
            self.assertEqual(parse(data, a, b), ("counts", 0, 31))
            self.assertIsNone(parse(data, b, a))
            self.assertEqual(
                parse(
                    diagnostic(query, "This perf run didn't have relevant results for this metric."),
                    a,
                    b,
                ),
                ("none", 0, 0),
            )
            self.assertEqual(parse(diagnostic(query, "Pending."), a, b), ("unparsed", None, None))
        self.assertIsNone(parse(diagnostic("&tab=runtime", table), a, b))

    def test_commands(self):
        self.assertEqual(
            list(
                actions(
                    "  @rust-timer triage all\r\n> @rust-timer triage all\r\n@rust-timer build xx\n@rust-timer triage 1"
                )
            ),
            ["all", "build", "triage"],
        )
        self.assertEqual(list(actions("mention @rust-timer triage all")), [])

    def test_unknown_and_ties(self):
        headers = [None, (0, 0), (1, 0), (0, 1)]
        self.assertEqual(allowed(headers, 5, 3), [7, 0, 5, 2])
        order = ranked([3, 0, 2, 1], headers)
        self.assertEqual(order, [3, 2, 1, 0])
        seen = []

        def reveal(i):
            seen.append(i)
            return (4, 0, 1, 2)[i]

        self.assertEqual(demand_order([3, 0, 2, 1], headers, 5, 3, reveal), [0, 3, 2])
        self.assertEqual(seen, [0, 3, 2])
        self.assertEqual(demand_order([1, 0], [(0, 0), (0, 0)], 1, 1, reveal), [])
        self.assertEqual(seen, [0, 3, 2])
        with self.assertRaises(ValueError):
            replay([1], [(0, 0)], 1, 1, [0])

    def test_exhaustive_certificate_and_order(self):
        valid = [(m, h) for m in range(4) for h in range(4) if not h & ~m]
        perms = list(permutations(range(3)))
        for rows in product(valid, repeat=3):
            possible, hits = zip(*rows, strict=True)
            expected = brute(hits, possible)
            self.assertEqual(minimum(hits, possible)[1], expected)
            cost = 0
            for order in perms:
                trace = fixed(order, possible, hits.__getitem__)
                self.assertGreaterEqual(len(trace), expected)
                self.assertEqual(union(hits[i] for i in trace), union(hits))
                cost += len(trace)
            self.assertEqual(arbitrary(hits, possible), Fraction(cost, len(perms)))
            headers = [(m & 1, m >> 1) for m in possible]
            record = replay(hits, headers, 1, 2, [2, 0, 1])
            self.assertEqual(record["minimum"], expected)
            self.assertEqual(record["one_untrusted"], brute(hits, [3] * 3))

    def test_union_vs_evidence_of_absence(self):
        r = replay([1, 1, 4], [(1, 0), (1, 0), (0, 1)], 3, 3, [0, 1, 2])
        self.assertEqual((r["mandatory"], r["minimum"], r["shown"]), (2, 3, 2))
        indistinct = replay([1, 2, 4], [(1, 0), (1, 0), (0, 1)], 3, 3, [0, 1, 2])
        self.assertEqual(indistinct["mandatory"], 0)

    def test_one_corruption(self):
        rows = list(damage([1, 2], [(1, 0), (0, 1)], 1, 2, [0, 1]))
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["lost"] == 1 and not r["detect"] for _, r in rows))
        _, fault = list(damage([3], [(2, 0)], 3, 2, [0]))[-1]
        self.assertEqual((fault["detect"], fault["lost"]), (1, 0))
