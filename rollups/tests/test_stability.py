"""Brute force against all simultaneous completions of small shared inputs."""

import itertools
import random
import unittest
from fractions import Fraction

from decisions import DROPS, LETTERS, Cost, Menu
from stability import analyze, checks, extreme_sets, report

STATES = {s: "".join("0" if c in s else "1" for c in LETTERS) for s in DROPS}
ADDS = {s: STATES[LETTERS.replace(s, "")] for s in LETTERS}
ACTIVE = ("0000", "0111", "1011", "1111")
KEYS = ("alarm", "gain")


def table(seed, extra=False):
    r = random.Random(seed)
    data = {}
    for k in STATES.values():
        data[k] = {}
        for n in KEYS:
            low = r.choice(range(7, 12))
            high = low + r.choice((0, 1, 2))
            data[k][n] = Cost(low, r.randint(low, high), high)
    if extra:
        data["parent"] = data["0000"]
        for v in LETTERS:
            data[v] = data[ADDS[v]]
        repl = {s: "r-" + s for s in DROPS if "A" in s}
        for s, name in repl.items():
            data[name] = data[STATES[s]]
        return Menu(data, "parent", STATES, {s: s for s in LETTERS}, repl)
    return Menu(data, "0000", STATES, ADDS)


def enumerate_values(m, allowed, caps):
    params = list(itertools.product(ACTIVE, KEYS))
    intervals = [m.values[k][s] for k, s in params]
    possibilities = [range(x.low, x.high + 1) for x in intervals]
    masks = []
    sizes = []
    optima = []
    for sample in itertools.product(*possibilities):
        values = dict(zip(params, sample, strict=True))
        passed = set()
        for k in allowed:
            if all(
                values[k, s] * caps[s].denominator
                <= (caps[s].denominator + caps[s].numerator) * values[ref, s]
                for s, ref in zip(KEYS, ("0000", "1111"))
            ):
                passed.add(k)
        optimum = min((v.count("0") for v in passed), default=None)
        optima.append({v for v in passed if v.count("0") == optimum})
        masks.append(passed)
        sizes.append(optimum)
    return masks, set(sizes), set.intersection(*optima)


class Stability(unittest.TestCase):
    def test_joint_extremes(self):
        observed = set()
        for i in range(42):
            menu = table(i)
            allowed = {k for j, k in enumerate(ACTIVE) if (i + 3) & (1 << j)}
            caps = {"alarm": Fraction(i % 3, 10), "gain": Fraction(i % 2, 20)}
            masks, opt, uniform = extreme_sets(menu, ("alarm",), allowed, ("gain",), False, caps)
            truth, sizes, certain = enumerate_values(menu, allowed, caps)
            lower = min((n for n in sizes if n is not None), default=None)
            upper = None if None in sizes else max(sizes)
            self.assertEqual(masks[0], set.union(*truth))
            self.assertEqual(masks[-1], set.intersection(*truth))
            self.assertIn(masks[0], truth)
            self.assertIn(masks[-1], truth)
            self.assertEqual((opt[0].size, opt[-1].size), (lower, upper))
            self.assertEqual(uniform, certain)
            record = report(menu, ("alarm",), allowed, ("gain",), False, caps)
            observed.add(record["status"])
        self.assertEqual(observed, {"stable", "variable", "infeasible"})

    def test_replacement_self_and_invalid_caps(self):
        m = table(22, True)
        out = report(m, ("alarm",), {"r-A"}, ("gain",), True, dict(alarm=5, gain=5))
        self.assertEqual((out["always_optimal"], out["low"]), ("r-A", 1))
        out = report(table(22), ("alarm",), {"0000"}, (), False, dict(alarm=0))
        self.assertEqual((out["status"], out["high"]), ("stable", 4))
        for caps in [dict(alarm=-1), {}, dict(gain=2)]:
            with self.assertRaises(ValueError):
                report(m, ("alarm",), set(), (), False, caps)

    def test_rebuild_and_omission(self):
        m = table(102)
        rule = [("both", set(m.values), ("gain",), False)]
        n = dict(alarm="project", gain="library")
        rows = list(analyze(m, ("alarm",), rule, n, rebuild=m.values[m.whole]))
        self.assertEqual(len(rows), 12)
        self.assertEqual({r["omitted"] for r in rows}, {"", "library"})
        self.assertEqual({r["gains"] for r in rows if r["variation"] == "omit"}, {0})
        for i in range(4):
            self.assertEqual(rows[i] | {"variation": "rebuild"}, rows[i + 4])
        n.update(gain="project")
        single = list(analyze(m, ("alarm",), rule, n))
        self.assertEqual(len(single), 4)

    def test_checks(self):
        data = [dict(state=x, cell=123, low=100, mid=y, high=102) for x, y in zip("ab", [100, 101])]
        flags = list(checks(data))
        self.assertEqual([p["any_both"] for p in flags], [1] * 4)
        self.assertEqual(flags[-1]["both_out_of_all"], 2)
        self.assertEqual(flags[-1]["assignments"], 12)
        with self.assertRaises(ValueError):
            list(checks(data + [data[1]]))


if __name__ == "__main__":
    unittest.main()
