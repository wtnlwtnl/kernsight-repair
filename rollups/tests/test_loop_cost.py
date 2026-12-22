"""Only straight-line loops with a single stride tag can predict the slope."""

import unittest

from loop_cost import PROCEDURE, changes, loops, pairs, select


def i(pc, op, step=0, to=None):
    return dict(pc=pc, op=op, to=to, reads=0, step=step)


class LoopProfiles(unittest.TestCase):
    def test_non_candidates(self):
        self.assertEqual(len(set(pairs())), 13)
        items = [i(0, "mov"), i(3, "add", 16), i(7, "cmp"), i(9, "jb", to=0)]
        self.assertEqual(list(loops(items))[0]["static"], 4)
        for change in (i(3, "add", 8), i(3, "je", to=7), i(3, "call"), i(3, "ret")):
            self.assertFalse(list(loops([items[0], change, *items[2:]]))[0]["candidate"])
        self.assertFalse(list(loops([*items[:-1], i(9, "jmp", to=0)]))[0]["candidate"])
        items[0] = i(0, "call")
        self.assertFalse(list(loops(items))[0]["candidate"])

    def test_ambiguity_and_absence(self):
        simple = [i(0, "add", 16), i(3, "cmp"), i(5, "jne", to=0)]
        one = dict(bytes=7, code=simple, name="ByteSymbol_intern")
        self.assertEqual(select(dict(functions=[one]))[1]["static"], 3)
        self.assertIsNone(select(dict(functions=[]))[1])
        self.assertIsNone(select(dict(functions=[one, one]))[1])
        two = one | dict(bytes=12, code=simple + [i(8, "jne", to=0)])
        self.assertEqual(len(select(dict(functions=[two]))[0]), 2)
        only_jump = one | dict(code=[i(0, "jmp", to=99)])
        self.assertIsNone(select(dict(functions=[only_jump]))[1])

    def test_predictions_use_the_difference_in_own_cost(self):
        repeats, trace = [], {PROCEDURE: [], "other": []}
        for t in [0, 30]:
            for size in [0, 30]:
                for c in [0, 1, 4]:
                    count = 42 + size * 65536 * 11 + c
                    trace[PROCEDURE].append(count)
                    trace["other"].append(size * 7)
                    repeats.append(dict(name=f"b{size}-t{t}", instructions=count + size * 7))
        observed = dict(runs=repeats, counts=trace)
        for r in changes({}, 166613, observed, dict(static=11)):
            self.assertEqual((r["low_error"], r["error"], r["high_error"]), (-4, 0, 4))
        for r in changes({}, 166613, observed, None):
            self.assertEqual(r["prediction"], "")
            self.assertGreater(r["actual"], 0)

    def test_named_cost_is_from_the_same_process(self):
        from loop_cost import RESIZE, contributions, decomposed, functions

        def batch(q):
            # Three instruction groups with different individual and overall rank orders.
            counts = {
                PROCEDURE: [10, 13, 4, 10, q + 3, q],
                RESIZE: [8, 1, 16, 9, 1, 19],
                "all else": [1, 1, 0, 1, 1, 1],
            }
            trials = [
                dict(name=setting, instructions=sum(v[i] for v in counts.values()))
                for i, setting in enumerate(["b0-t0"] * 3 + ["b30-t30"] * 3)
            ]
            return dict(runs=trials, counts=counts)

        a, b = functions(batch(21)), functions(batch(41))
        rows = list(contributions(166613, "ci", dict(p=a, w=b)))
        [out] = list(decomposed(rows))
        self.assertEqual(out["total"], out["total_excess"])
        self.assertEqual(out["byte_excess"] + out["resize_excess"] + out["rest_excess"], out["total"])
        for x in b["b30-t30"]:
            x["resize"] = None
        [out] = list(decomposed(list(contributions(166613, "ci", dict(p=a, w=b)))))
        self.assertEqual(out["rest"], "")
        self.assertEqual(out["resize"], "")
        self.assertNotEqual(out["byte"], "")
