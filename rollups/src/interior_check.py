"""Independent count of errors on combinations of two and three changes.

Read measured triplicates directly, enumerate possible endpoint inputs and
check the interval and binary outputs of the four-member analysis.
"""

import argparse
import itertools
import json
from collections import Counter
from pathlib import Path
from statistics import median

from records import ROOT, check, rows
from score import write

LOCATIONS = {162859: "powerset", 164224: "controls/164224", 166613: "controls/166613"}
INTERIOR = [i for i in range(16) if i.bit_count() in (2, 3)]
ONE = (8, 4, 2, 1)


def estimates(base, whole, one):
    """Use a shared parent to compute both projections in each assignment."""
    effects = [value - base for value in one]
    pred = {}
    for state in INTERIOR:
        retained = sum(delta for bit, delta in zip(ONE, effects, strict=True) if bit & state)
        pred[state] = (base + retained, whole - (sum(effects) - retained))
    return pred


def span(data):
    lo = {}
    hi = {}
    for p, w, *single in itertools.product(*(data[i] for i in (0, 15, *ONE))):
        for s, pair in estimates(p, w, single).items():
            lo[s] = min(lo.get(s, min(pair)), *pair)
            hi[s] = max(hi.get(s, max(pair)), *pair)
    return {s: (lo[s], hi[s]) for s in INTERIOR}


def gaps(actual, pair, wide):
    mid = median(actual)
    outside = max(min(pair) - mid, mid - max(pair), 0)
    persistent = max(wide[0] - max(actual), min(actual) - wide[1], 0)
    check(0 <= persistent <= outside, "not a relaxation")
    return outside, persistent


def read(menu, key):
    data = {}
    for s in range(16):
        mask = f"{s:04b}"
        r = json.loads((menu / "observations" / f"{mask}-{key}.json").read_bytes())
        check(int(key) == r["cell"] and r["label"] == mask, "wrong subset")
        a = [y["instructions"] for y in r["runs"]]
        check(len(a) == 3 and min(a) > 0, "incomplete triplicate")
        data[s] = a
    return data


def tally(folder):
    inputs = [r["cell"] for r in rows(folder / "menu.csv") if r["group"] != "protect"]
    actual = {k: read(folder, k) for k in inputs}
    brackets = {(r["state"], r["cell"]): r for r in rows(folder / "results/brackets.csv")}
    observed = {
        (r["tolerance"], r["state"], r["cell"]): r
        for r in rows(folder / "results/binary_keys.csv")
        if r["method"] == "observed"
    }
    values = {bp: Counter() for bp in [10, 20, 50, 100]}
    covers = {bp: {} for bp in values}
    for k, records in actual.items():
        y = {s: median(a) for s, a in records.items()}
        wide = span(records)
        pair = estimates(y[0], y[15], [y[i] for i in ONE])
        for s in INTERIOR:
            name = f"{s:04b}"
            g, h = gaps(records[s], pair[s], wide[s])
            b = brackets[name, k]
            check(
                (g, h, *wide[s])
                == tuple(
                    int(b[q]) for q in ("outside_ir", "still_outside_ir", "wide_low", "wide_high")
                ),
                "different interval or excursion",
            )
            for bp, counter in values.items():
                counter.update(
                    n=1, outside=int(g > 0), persistent=int(h > 0), large=int(g * 10000 > bp * y[0])
                )
                limit = (10000 + bp) * y[0]
                predicted = any(10000 * y[i] > limit for i in ONE if i & s)
                measured = 10000 * y[s] > limit
                item = observed[f"{bp / 100:g}%", name, k]
                check(
                    (predicted, measured)
                    == (bool(int(item["predicted"])), bool(int(item["measured"]))),
                    "different binary flags",
                )
                counter.update(
                    missed=int(measured and not predicted), extra=int(predicted and not measured)
                )
                p, q = covers[bp].get(s, (False, False))
                covers[bp][s] = (p or predicted, q or measured)
    for bp, counter in values.items():
        states = covers[bp]
        counter.update(
            states=len(states),
            failing=sum(q for _, q in states.values()),
            wrong_decision=sum(p != q for p, q in states.values()),
        )
        check(counter["n"] == len(brackets) == len(inputs) * 10, "interior coverage")
    return values


def report(root=ROOT):
    all_data = {n: tally(root / name) for n, name in LOCATIONS.items()}
    for bp in (10, 20, 50, 100):
        total = Counter()
        for n, table in all_data.items():
            yield dict(event=n, bp=bp, **table[bp])
            total.update(table[bp])
        yield dict(event="all", bp=bp, **total)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "controls/results/interior_check.csv")
    args = p.parse_args()
    result = list(report())
    write(args.output, result)
    for r in result:
        if r["event"] == "all":
            print(r)
