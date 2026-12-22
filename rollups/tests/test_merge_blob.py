import unittest
from collections import Counter

from blob_results import append_samples
from merge_blob import COMMON, INPUTS, ROLES, align, order


class MergeSizes(unittest.TestCase):
    def test_block_balance_and_reproducibility(self):
        self.assertEqual(sum(map(len, ROLES.values())), 8)
        plans = set()
        for m, roles in ROLES.items():
            for r in roles:
                plan = tuple(order(m, r))
                self.assertEqual(plan, tuple(order(m, r)))
                self.assertEqual(len(plan), 15)
                self.assertEqual(Counter(t for rep, t in plan), dict.fromkeys(INPUTS, 3))
                self.assertEqual(set(plan), {(rep, t) for rep in (1, 2, 3) for t in INPUTS})
                plans.add(plan)
        self.assertEqual(len(plans), 8)

    def test_normalize_only_the_out_directory(self):
        fields = dict.fromkeys(COMMON, "value")
        x = fields | dict(method="ci", argv=["-Zthreads=1", "$LAB/task/measurement/out"])
        y = fields | dict(method="build", argv=["-Zthreads=1", "$LAB/job-243/measurement/out"])
        self.assertEqual(align(x), align(y))
        x["argv"][0] = "-Zthreads=4"
        self.assertNotEqual(align(x), align(y))
        with self.assertRaises(ValueError):
            align(y | dict(method="ci"))

    def test_one_median_process(self):
        seq = list(order("ci", "w"))
        current = dict(runs=[], counts={"alpha": [], "beta": []})
        for rep, key in seq:
            # 11, 8, 10 total. The median of each function need not describe one command.
            a, b = ((11, 0), (8, 0), (1, 9))[rep - 1]
            current["counts"]["alpha"].append(a)
            current["counts"]["beta"].append(b)
            current["runs"].append(
                dict(
                    repeat=rep,
                    name=key,
                    instructions=a + b,
                    trace="b" * 64,
                    started="a",
                    finished="a",
                )
            )
        original = dict(runs=[dict(instructions=7)] * 3)
        vals, funcs, table = {}, {}, []
        append_samples(current, original, "w", seq, INPUTS, vals, funcs, table)
        self.assertEqual(len(table), 5)
        self.assertEqual(funcs["w", "utf8"], {"alpha": 1, "beta": 9})
        self.assertTrue(all(r["selected_repeat"] == 3 for r in table))
        current["counts"]["beta"][0] = 1
        with self.assertRaises(ValueError):
            append_samples(current, original, "w", seq, INPUTS, vals, funcs, table)
