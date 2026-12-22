"""Tests for extracting self costs and for the fixed loop-selection criteria."""

import unittest
from io import StringIO

from fragment_cost import select
from position_cost import assess, parse, targets


class Positions(unittest.TestCase):
    def test_ignore_calls_and_add_repeated_blocks(self):
        raw = """positions: instr
events: Ir
summary: 12
ob=/work/other.so
0x10 3
ob=/work/driver.so
fn=branch
0x10 2
cfn=callee
calls=4 0x0
0x10 150
0x10 4
0x14 1
0x24 2
totals: 12
"""
        n, d, v = parse(StringIO(raw), "driver.so", {16, 20, 28})
        self.assertEqual((n, d, v[16], v[20], v[28]), (12, 9, 6, 1, 0))
        with self.assertRaises(ValueError):
            parse(StringIO(raw.replace("totals: 12", "totals: 10")), "driver.so", {16})
        with self.assertRaises(ValueError):
            parse(StringIO(raw), "unseen.so", {16})

    def test_static_ambiguity_across_fragments(self):
        def inst(offset, op, to=None, step=0):
            return dict(pc=offset, op=op, to=to, step=step, reads=0)

        valid = [inst(0, "add", step=16), inst(4, "jne", 0)]
        main = dict(symbol="read", name="label", code=valid, cold=False, bytes=8)
        cold = main | dict(symbol="read.cold", cold=True)
        self.assertEqual(select([main], "label")[1]["static"], 2)
        self.assertIsNone(select([main, cold], "label")[1])
        self.assertIsNone(select([cold], "label")[1])
        self.assertIsNone(
            select([main, main | dict(symbol="second", code=[inst(0, "ret")])], "label")[1]
        )
        self.assertEqual(select([main, cold | dict(code=[inst(0, "ret")])], "label")[1]["static"], 2)

    def test_every_instruction_needs_to_change_by_one_per_block(self):
        catalog = {
            "x": dict(offsets=[0, 1], label="text", body="add jmp"),
            "y": dict(offsets=[2, 5], label="text", body="add jne"),
        }
        base = dict(setting="b0-t0", counts={"x": [5, 4], "y": [0, 0]})
        blocks = 30 * (1 << 20) // 16
        result = dict(
            setting="b0-t30", counts={"x": [blocks + 5, blocks + 4], "y": [blocks - 1, blocks + 1]}
        )
        [(rows, q)] = assess(166613, "w", catalog, base, result)
        self.assertEqual((q["exact"], q["unique_length"], q["agrees"]), (1, 2, 0))
        self.assertEqual(rows[0]["total_change"], rows[1]["total_change"])
        result["counts"]["y"] = [blocks, blocks]
        q = list(assess(166613, "w", catalog, base, result))[0][1]
        self.assertEqual((q["exact"], q["unique_length"], q["agrees"]), (2, "", ""))

    def test_keep_all_static_options(self):
        n = targets(163111, "w")
        self.assertEqual(sum(v["label"] == "resize" for v in n.values()), 5)
        self.assertEqual(sum(v["label"] == "byte" for v in n.values()), 1)
