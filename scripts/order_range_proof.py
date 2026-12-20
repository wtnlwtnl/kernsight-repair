"""Exact upper counts for reporting an adaptive range on randomized histories."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path

if __package__:
    from . import serial_proof
else:
    import serial_proof

from kernsight import order_game, order_range, range_game, ranges, serial


def counterexample(n=13, k=11):
    # Choose the greatest radius where the observed default hits k times.
    # Two valid proper subsets always miss, including at the relaxed corner.
    outcomes = Counter()
    grid_size = comb(n, 2 * k - n)
    if grid_size > 2001:
        raise ValueError("Example does not fit on the grid")
    for bits in product((0, 1), repeat=n):
        choices = range_game.example(bits, k)
        # Current total 10,000, each ceiling 7,500 and stage times
        # 4,000 and 3,999-endpoint, so the relative limit binds.
        costs = [(7999 - x, 7999 - y) for x, y in choices]
        radius = 7999 - sorted(a for a, b in costs)[k - 1]
        bad = radius >= 0 and sum(int(t < 8000 - radius) for pair in costs for t in pair) <= n
        if bad != (sum(bits) >= 2 * k - n):
            raise ValueError("A sign sequence failed to attain the upper bound")
        if bad:
            outcomes[sum(bits)] += 1
    bound = range_game.split_bound(n, {k: grid_size})
    if any(outcomes[h] != value for h, value in enumerate(bound)):
        raise ValueError("Mismatch with the sign counts")
    return {
        "n": n,
        "cutoff": k,
        "grid": grid_size,
        "fixed": int(order_game.single(n, k) * (1 << n)),
        "adaptive": sum(outcomes.values()),
        "leaves": 1 << n,
        "by_heads": list(bound),
    }


def single(t):
    rule = serial.design(t, 1)
    n, k, l = rule.n, rule.average, rule.opposite
    grid = order_range.grid(t, 1)
    counts = Counter(min(c for step, c in grid if not r % step) for r in range(1, ranges.GAIN + 1))
    nominal = range_game.nominal(n, k, l)
    if sum(nominal) != order_game.exact_count(n, k, 1, strong=l):
        raise ArithmeticError("Conditional relaxation is not tight on the nominal design")
    parts = range_game.split_bound(n, counts, nominal)
    return {
        "average": k,
        "opposite": l,
        "prices": {str(c): counts[c] for c in sorted(counts)},
        "original": sum(nominal),
        "joint": sum(parts),
        "denominator": 1 << n,
        "heads_original": nominal,
        "heads_joint": parts,
    }


def pair_bounds():
    result = {}
    for k, B in [(11, 3), (11, 4), (12, 4)]:
        result[f"{k}_{B}"] = {
            "original": order_game.exact_count(13, k, B, strong=13),
            "joint": range_game.joint_count(13, k, 13, 12, B),
        }
    return result


def pair(t, b, certificate):
    rule = serial.design(t, b)
    k = rule.average
    if rule.opposite != 13 or rule.n != 13:
        raise ArithmeticError("Only the two-edit case is calibrated here")
    ((step, K),) = order_range.grid(t, b)
    if step != 1 or K not in (12, 13) or K < k:
        raise ValueError("Unknown range test")
    if k == 11:
        if K != 12:
            raise ArithmeticError("Unexpected schedule")
        return certificate[f"11_{b}"]["joint"]
    if k == 12:
        groups = (b + 3) // 4
        full = certificate["12_4"]
        if K == 12:
            return full["joint"] + (groups - 1) * full["original"]
        return groups * full["original"] + 1
    # With unanimity the original opposite claim subsumes the average.
    # Every false unanimous scan needs n favorable signs.
    return (1 << (13 // 2)) + 1


def analyze():
    example = counterexample()
    bound = pair_bounds()
    rates = {}
    bands = {}
    for t in range(8, 25):
        end = next(hi for hi, _ in serial.BANDS if t <= hi)
        if str(end) not in bands:
            certificate = single(t)
            prices = {str(b): pair(t, b, bound) for b in (*range(3, 18), 10000)}
            bands[str(end)] = {"single": certificate, "pair": prices}
        row = bands[str(end)]
        if (
            serial.design(t, 1) != serial.design(end, 1)
            or order_range.grid(t, 1) != order_range.grid(end, 1)
            or any(pair(t, int(b), bound) != v for b, v in row["pair"].items())
        ):
            raise ValueError("A schedule changed inside a band")
        rates[t] = max(
            Fraction(row["single"]["joint"], 1 << 26), Fraction(max(row["pair"].values()), 1 << 13)
        )
        if rates[t] != order_range.price(t):
            raise ValueError("Price mismatch")
    costs = serial_proof.fees(serial_proof.burden(), rates)
    if any(serial_proof.bellman(m, rates) != p for m, p in enumerate(costs)):
        raise ArithmeticError("Backward charge disagrees with prefix accounting")
    if max(costs) > Fraction(1, 20):
        raise ValueError("Joint budget exceeded")
    return {
        "example": example,
        "pair_counts": bound,
        "bands": bands,
        "rates": list(rates.values()),
        "risk_by_m": costs,
        "maximum": max(costs),
        "worst": costs.index(max(costs)),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/order-range"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    cert = analyze()
    data = json.dumps(cert, default=serial_proof.encode, indent=2) + "\n"
    path = args.out / "proof.json"
    if args.verify:
        if json.loads(path.read_text()) != json.loads(data):
            raise ValueError("Range certificate changed")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as stream:
            stream.write(data)
    print(cert["example"], cert["pair_counts"], cert["maximum"])


if __name__ == "__main__":
    main()
