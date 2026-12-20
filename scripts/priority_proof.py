"""Certify a preselected extra point and compare all serial cutoffs."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

if __package__:
    from . import order_range_study, serial_proof
else:
    import order_range_study
    import serial_proof

from kernsight import order_game, order_range, priority, priority_game, range_game, ranges, serial


def single(t):
    d = serial.design(t, 1)
    menu = order_range.grid(t, 1)
    cutoffs = {j: min(k for step, k in menu if j % step == 0) for j in range(1, ranges.GAIN + 1)}
    base = Counter(cutoffs.values())
    fixed = order_range_study.extra_cutoffs(t, 1)["full_fixed"]
    nominal = range_game.nominal(d.n, d.average, d.opposite)
    cases = {}
    for j, q in cutoffs.items():
        k = priority.Priority(j).cutoff(t, 1)
        if k > q or fixed is not None and k > fixed:
            raise ValueError("Lost a singleton result")
        if (q, k) not in cases:
            adjusted = base.copy()
            adjusted[q] -= 1
            adjusted[k] += 1
            parts = range_game.split_bound(d.n, adjusted, nominal)
            cases[q, k] = {"was": q, "now": k, "fixed": fixed, "heads": parts, "total": sum(parts)}
    return list(cases.values())


def pair(t, b, games, quartet):
    d = serial.design(t, b)
    step, grid = order_range.grid(t, b)[0]
    k = d.average
    if len(order_range.grid(t, b)) != 1 or step != 1 or d.n != 13 or d.opposite != 13:
        raise ValueError("Unexpected pair design")
    cuts = {priority.Priority(j).cutoff(t, b) for j in range(1, ranges.GAIN + 1)}
    if len(cuts) != 1:
        raise ValueError("The pair design must use one cutoff at any preselected point")
    pref = cuts.pop()
    fixed = order_range_study.extra_cutoffs(t, b)["full_fixed"]
    if pref > grid or fixed is not None and pref > fixed:
        raise ValueError("Lost a prespecified extension")
    if b <= 4:
        if (grid, pref) != (12, 11):
            raise ValueError("Unaccounted small game")
        total = games[f"{k}_{b if k == 11 else 4}"]
    elif k == 12 and grid == 12 and pref == 11:
        total = games["12_4"] + ((b + 3) // 4 - 1) * quartet
    elif k in (12, 13) and grid == 13:
        # A false 13-of-13 scan is contained in one sequence of 13 signs.
        base = 64 if k == 13 else min(quartet * ((b + 3) // 4), 15 * b + 64)
        extra = 0 if pref == 13 else int(order_game.single(13, pref) * 8192)
        total = base + 1 + extra
    else:
        raise ValueError("Unaccounted game")
    return {"nominal": k, "grid": grid, "priority": pref, "fixed": fixed, "total": total}


def analyze():
    games = {
        f"{k}_{b}": priority_game.count(13, k, b, 11, 12) for k, b in ((11, 3), (11, 4), (12, 4))
    }
    quartet = order_game.exact_count(13, 12, 4, strong=13)
    if (
        order_game.single(13, 12) * 8192 != 15
        or order_game.single(13, 13, opposite=True) * 8192 != 64
        or quartet != 76
    ):
        raise ArithmeticError("Unexpected nominal costs")
    bands = {}
    rates = {}
    for t in range(8, 25):
        end = str(next(u for u, _ in serial.BANDS if t <= u))
        data = {
            "single": single(t),
            "pairs": {str(b): pair(t, b, games, quartet) for b in (*range(3, 18), 10000)},
        }
        if bands.setdefault(end, data) != data:
            raise ValueError("Schedule changed inside a band")
        if data["pairs"]["17"] != data["pairs"]["10000"]:
            raise ValueError("The constant terminal regime changed")
        rates[t] = max(
            Fraction(max(x["total"] for x in data["single"]), 1 << 26),
            Fraction(max(x["total"] for x in data["pairs"].values()), 8192),
        )
        if rates[t] != priority.price(t):
            raise ValueError("Price mismatch")
    costs = serial_proof.fees(serial_proof.burden(), rates)
    if any(serial_proof.bellman(m, rates) != p for m, p in enumerate(costs)):
        raise ArithmeticError("Backward and forward alarm counts differ")
    if max(costs) != Fraction(104019, 2097152):
        raise ValueError("Joint limit changed")
    return {
        "pair_counts": games,
        "bands": bands,
        "rates": list(rates.values()),
        "risk_by_m": costs,
        "maximum": max(costs),
        "worst": costs.index(max(costs)),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/priority"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    cert = analyze()
    data = json.dumps(cert, default=serial_proof.encode, indent=2) + "\n"
    path = args.out / "proof.json"
    if args.verify:
        if json.loads(path.read_text()) != json.loads(data):
            raise ValueError("Priority certificate changed")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as stream:
            stream.write(data)
    print(cert["pair_counts"], cert["maximum"])


if __name__ == "__main__":
    main()
