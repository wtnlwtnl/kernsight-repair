import hashlib
import unittest
from itertools import permutations

from native_results import (
    GROUPS,
    INPUTS,
    NAMES,
    SECOND_NAMES,
    SECOND_SEED,
    SIZE,
    analyze,
    block,
    differences,
    verify,
)


def fixture(n, warm=False, followup=False):
    runs = [
        dict(
            task=k,
            role=r,
            status=0,
            output=True,
            failure=None,
            elapsed_ns=80 if r == "j" else 100,
            user_us=6,
            system_us=4,
        )
        for k, r in block(n, warmup=warm, followup=followup)
    ]
    return dict(number=n, runs=runs, session=0)


def record():
    session = dict(load="test", warmup=[fixture(i, True) for i in range(2)], initial_block=0)
    return dict(
        spec={}, cpu=[0], sessions=[session], blocks=[fixture(i) for i in range(SIZE * GROUPS)]
    )


class NativeDesign(unittest.TestCase):
    def test_counterbalance(self):
        for g in range(GROUPS):
            orders = {k: [] for k in INPUTS}
            for i in range(SIZE):
                sequence = block(i + g * SIZE)
                self.assertEqual(len(sequence), len(INPUTS) * 4)
                for k in INPUTS:
                    orders[k].append(tuple(r for name, r in sequence if name == k))
            for tasks in orders.values():
                self.assertEqual(set(tasks), set(permutations(NAMES)))
                self.assertEqual(len(tasks), 24)

    def test_directions_and_warmup(self):
        d = record()
        verify(d, {})
        results = analyze(d)
        self.assertEqual(results["summary"][0]["timed"], 2688)
        self.assertEqual(results["summary"][0]["warmup"], 56)
        for r in results["paired"]:
            faster = r["metric"] == "elapsed" and r["contrast"].startswith("j")
            self.assertEqual(r["faster"], 96 if faster else 0)
            self.assertAlmostEqual(r["median_pct"], -20 if faster else 0)
            self.assertEqual(r["consistent_sign"], int(faster))
        d["blocks"].pop()
        verify(d, {}, False)
        with self.assertRaises(ValueError):
            verify(d, {})

    def test_followup_and_original_schedules(self):
        original = [block(i, warmup=w) for w, count in ((True, 2), (False, 96)) for i in range(count)]
        self.assertEqual(
            hashlib.sha256(str(original).encode()).hexdigest(),
            "6c74b66be8254895edc6fee13b2cde4e97c1b3c054bf3684c0e7e2d4d9b65a99",
        )
        for g in range(GROUPS):
            group = [block(i + g * SIZE, followup=True) for i in range(SIZE)]
            for task in INPUTS:
                orders = {tuple(r for k, r in sequence if k == task) for sequence in group}
                self.assertEqual(orders, set(permutations(SECOND_NAMES)))
        second = record()
        second["spec"] = {"seed": SECOND_SEED}
        second["sessions"][0]["warmup"] = [fixture(i, True, True) for i in (0, 1)]
        second["blocks"] = [fixture(n, followup=True) for n in range(96)]
        verify(second, second["spec"])
        result = analyze(second)
        self.assertEqual(result["summary"][0]["timed"], 2688)
        self.assertEqual({r["contrast"] for r in result["paired"]}, {"fj", "fw", "jw", "xw"})
        for r in result["paired"]:
            if r["metric"] == "elapsed" and r["contrast"] == "fj":
                self.assertAlmostEqual(r["median_pct"], 25.0)
        with self.assertRaises(ValueError):
            verify(second, {})
        second["blocks"][1] = fixture(1)
        with self.assertRaises(ValueError):
            verify(second, second["spec"])

    def test_reject_incorrect_order(self):
        data = record()
        data["blocks"][1]["runs"].reverse()
        with self.assertRaises(ValueError):
            verify(data, {})

    def test_retain_missing(self):
        d = record()
        row = next(r for r in d["blocks"][4]["runs"] if r["role"] == "j")
        row.update(output=False, status=1, failure="error")
        verify(d, {})
        result = analyze(d)
        self.assertEqual(result["summary"][0]["failures"], 1)
        for x in result["paired"]:
            if x["task"] == row["task"] and "j" in x["contrast"]:
                self.assertEqual((x["pairs"], x["missing"], x["minimum_group"]), (95, 1, ""))
        pair = differences([(None, 10), (30, 20), (10, 20), (4, 8)])
        self.assertEqual((pair["faster"], pair["median_pct"], pair["missing"]), (2, -50, 1))
