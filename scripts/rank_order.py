"""Conditional exact tests on the balanced three-method SQLite experiment."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
from math import comb
from pathlib import Path

import rank_live as live


def balanced(signs):
    """Keep the third method's periods fixed. Assign the left method first in exactly half."""
    if not signs or len(signs) % 2 or any(type(x) is not int or abs(x) > 1 for x in signs):
        raise ValueError("Need a nonempty even group of signed binary contrasts")
    n = len(signs) // 2
    plus = signs.count(1)
    minus = signs.count(-1)
    same = len(signs) - plus - minus
    weights = Counter()
    for a in range(plus + 1):
        for b in range(minus + 1):
            k = n - a - b
            if 0 <= k <= same:
                d = 2 * (a - b) - plus + minus
                weights[d] += comb(plus, a) * comb(minus, b) * comb(same, k)
    if sum(weights.values()) != comb(2 * n, n) or any(weights[x] != weights[-x] for x in weights):
        raise ValueError("Unbalanced assignment distribution")
    return weights


def contrast(blocks, left, right):
    (third,) = set(live.METHODS) - {left, right}
    positions = defaultdict(list)
    first = Counter()
    observed = 0
    for order, answers in blocks:
        held = order.index(third)
        a, b = sorted((order.index(left), order.index(right)))
        sign = answers[order[a]] - answers[order[b]]
        first[held] += int(order[a] == left)
        positions[held].append(sign)
        observed += answers[left] - answers[right]
    weights = {0: 1}
    detail = []
    for j in range(3):
        values = positions[j]
        if len(values) != 40 or first[j] != 20:
            raise ValueError("Wrong group size or orientation balance")
        detail.append([values.count(s) for s in (-1, 0, 1)])
        nxt = Counter()
        for d, mass in balanced(values).items():
            for x, n in weights.items():
                nxt[x + d] += n * mass
        weights = nxt
    if not weights.get(observed):
        raise ValueError("Observed assignment absent from support")
    tail = sum(v for x, v in weights.items() if abs(x) >= abs(observed))
    p = Fraction(tail, sum(weights.values()))
    return {
        "first": left,
        "second": right,
        "held": third,
        "strata": detail,
        "positive_minus_negative": observed,
        "p": str(p),
        "decimal": float(p),
    }


def holm(raw):
    previous = Fraction(0)
    out = {}
    for j, key in enumerate(sorted(raw, key=raw.get)):
        previous = max(previous, min(Fraction(1), (len(raw) - j) * raw[key]))
        out[key] = previous
    return out


def analyze(root):
    blocks = []
    with gzip.open(root / "blocks.jsonl.gz", "rt") as f:
        for seed, group in live.schedule():
            answers = {}
            for k in group:
                method, receipt, summary = json.loads(next(f))
                if k != method:
                    raise ValueError("Changed method order")
                answers[k] = live.classify(seed, k, receipt, summary)["success"]
            blocks.append((group, answers))
        if f.read():
            raise ValueError("Extra trial")
    pairs = json.loads((root / "study.json").read_text())["paired"]
    result = {}
    for earlier, later in combinations(live.METHODS, 2):
        r = contrast(blocks, later, earlier)
        pair = pairs[earlier + "_vs_" + later]
        if r["positive_minus_negative"] != pair["second_only"] - pair["first_only"]:
            raise ValueError("Different endpoint")
        result[later + "_vs_" + earlier] = r
    adjusted = holm({k: Fraction(r["p"]) for k, r in result.items()})
    for k, v in result.items():
        v.update(adjusted=str(adjusted[k]), adjusted_decimal=float(adjusted[k]))
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/rank-live"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    rows = analyze(args.out)
    dest = args.out / "order.json"
    if args.verify:
        if json.loads(dest.read_text()) != rows:
            raise ValueError("Changed assignment contrast")
    else:
        with dest.open("x") as f:
            json.dump(rows, f, indent=2)
            f.write("\n")
    print(
        {
            k: [v["positive_minus_negative"], v["decimal"], v["adjusted_decimal"]]
            for k, v in rows.items()
        }
    )
