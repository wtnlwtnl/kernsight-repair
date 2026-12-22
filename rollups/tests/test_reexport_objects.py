"""Check object ownership, missing symbols and ranges of differences across states."""

import itertools
import unittest
from collections import Counter

from allocator_sensitivity import abs_range, sensitivity
from reexport_objects import difference, image, parse, per_object


class ObjectAccounts(unittest.TestCase):
    def test_direct_costs_only(self):
        lines = """positions: instr
events: Ir
summary: 37
ob=/path/librustc_driver-example.so
fn=???
0x10 12
cob=/path/libLLVM-1.so
cfn=helper
calls=4 0x20
0x10 13
0x11 4
ob=/path/libLLVM-1.so
fn=helper
0x20 13
ob=/path/ld-linux-x86-64.so.2
fn=0x0000000000400010
0x10 8
totals: 37"""
        self.assertEqual(
            parse(lines.splitlines()),
            {"driver.unresolved": 16, "llvm.named": 13, "loader.unresolved": 8},
        )
        with self.assertRaises(ValueError):
            parse(lines.replace("totals: 37", "totals: 50").splitlines())
        self.assertEqual(image("/build/bin/rustc"), "rustc")
        self.assertEqual(image("???"), "unmapped")
        self.assertEqual(image("/usr/lib/libc.so.6"), "libc")

    def test_magnitude_crossing_and_equality(self):
        self.assertEqual(abs_range((0, -20, 4)), (0, 20))
        self.assertEqual(abs_range((-17, -20, -15)), (15, 20))
        x = sensitivity((-10, -12, -8), (20, 19, 22))
        self.assertEqual((x["half"], x["half_every"]), (1, 0))
        x = sensitivity((5, -9, 6), (-20, -22, -18))
        self.assertEqual((x["half"], x["half_every"]), (1, 1))
        self.assertEqual((x["change"], x["low"], x["high"]), (25, 9, 28))
        self.assertEqual(sensitivity((0, 0, 0), (0, 0, 0))["half"], 0)

    def test_median_run_and_crossed_extrema(self):
        rows = [
            Counter({"driver.named": 5, "loader.unresolved": 4}),
            Counter({"driver.named": 7}),
            Counter({"driver.named": 1, "loader.unresolved": 12}),
        ]
        self.assertEqual(per_object(rows, "driver", "all"), (5, 1, 7))
        self.assertEqual(per_object(rows, "all", "unresolved"), (4, 0, 12))
        a, b, c, d = (5, 2, 7), (3, 1, 4), (9, 6, 10), (10, 1, 12)
        result = difference(difference(a, b), difference(c, d))
        all_values = [w - x - y + z for w, x, y, z in itertools.product(a, b, c, d)]
        self.assertEqual(result, (3, min(all_values), max(all_values)))
