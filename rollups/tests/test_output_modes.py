import math
import unittest
from itertools import product

from output_results import contrast, diffs, expected_args, log_delta


def probe_sample(n, q):
    return dict(mid=n, low=n - 1, high=n + 1, providers=q)


class OutputTests(unittest.TestCase):
    def test_comparison_order_and_query_sign(self):
        before = probe_sample(100, 9)
        x = contrast(before, probe_sample(110, 11))
        y = contrast(before, probe_sample(99, 7))
        self.assertAlmostEqual(x["delta_pct"], 10)
        self.assertAlmostEqual(y["delta_pct"], -1)
        d = log_delta(x, y)
        self.assertAlmostEqual(d["log_change"], 100 * math.log(110 / 99))
        self.assertEqual(d["queries"], 4)
        self.assertAlmostEqual(d["low"], 100 * math.log(109 * 99 / (101 * 100)))
        self.assertAlmostEqual(d["high"], 100 * math.log(111 * 101 / (99 * 98)))
        self.assertTrue(d["low"] < d["log_change"] < d["high"])

    def test_modes_swap_only_output_flags(self):
        for program in ["hello", "exports"]:
            self.assertEqual(expected_args(program, "obj")[:-1], expected_args(program, "link")[:-1])
            self.assertEqual(
                expected_args(program, "stop"), expected_args(program, "link") + ["-Zno-link"]
            )
        self.assertNotEqual(expected_args("hello", "obj"), expected_args("exports", "obj"))

    def test_separate_transitions_and_directions(self):
        pairs = []
        for member, input_, mode in product(("before", "after"), ("a", "b"), ("obj", "stop", "link")):
            n = {"obj": 40, "stop": 42, "link": 43}[mode]
            baseline = probe_sample(40, 1)
            version = probe_sample(n, n)
            x, y = (baseline, version) if member == "before" else (version, baseline)
            pairs.append(dict(transition=member, input=input_, mode=mode, **contrast(x, y)))
        out = list(diffs(pairs))
        self.assertEqual(len(out), 12)
        for left, right in zip(out[:6], out[6:], strict=True):
            self.assertAlmostEqual(left["log_change"], -right["log_change"])
            self.assertEqual(left["queries"], -right["queries"])
