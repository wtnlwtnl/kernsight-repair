"""Finite-horizon certificates for a paired alarm and fresh reversal experiment."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import pairwise
from math import ceil
from pathlib import Path

from kernsight import order_game as game
from kernsight import serial

ALPHA = Fraction(1, 20)


def hit(last, t, conditions):
    return any(t >= w and (last & ((1 << w) - 1)).bit_count() >= k for k, w in conditions)


def survivors(conditions, horizon=24, p=Fraction(1, 2)):
    """A suffix automaton. Multiplicities are integer probability numerators."""
    mask = (1 << (max(w for _, w in conditions) - 1)) - 1
    a, b = p.numerator, p.denominator
    row = Counter({0: 1})
    yield row
    for t in range(1, horizon + 1):
        child = Counter()
        for end, weight in row.items():
            for bit, factor in ((0, b - a), (1, a)):
                ext = (end << 1) | bit
                if not hit(ext, t, conditions):
                    child[ext & mask] += weight * factor
        row = child
        yield row


def probability(conditions, h=24, p=Fraction(1, 2)):
    result = list(survivors(conditions, h, p))[-1]
    return Fraction(p.denominator**h - sum(result.values()), p.denominator**h)


def burden(conditions=serial.WINDOWS, horizon=24):
    """Distribution of the earliest possible later alarm or a preceding error."""
    rows = []
    for m, alive in enumerate(survivors(conditions, horizon)):
        ends = Counter({0: (1 << m) - sum(alive.values())})
        for suffix, mass in alive.items():
            for t in range(m + 1, horizon + 1):
                suffix = suffix * 2 + 1
                if hit(suffix, t, conditions):
                    ends[t] += mass
                    break
            else:
                ends[horizon + 1] += mass
        if sum(ends.values()) != 1 << m:
            raise ArithmeticError("Lost prefixes")
        rows.append(ends)
    return rows


def fees(rows, rates):
    if any(a < b for a, b in pairwise(rates.values())) or set(rates) & {0, len(rows)}:
        raise ValueError("Need a nonincreasing error envelope")
    weights = {0: Fraction(1), len(rows): Fraction(0), **rates}
    return [sum(u * weights[t] for t, u in row.items()) / (1 << m) for m, row in enumerate(rows)]


def bellman(m, rates):
    """Independent maximization with zero or subfair pre-votes and arbitrary later votes.

    Keep the last eleven characters. Value after j tosses is in units 2**(26+24-j).
    This neither assumes the maximizing pre-votes are fair nor that the worst
    post-vote prefix consists of ones. Compute both children in either regime.
    """

    @cache
    def visit(j, suffix):
        if suffix.endswith("11111111") or len(suffix) == 11 and suffix.count("0") <= 1:
            loss = Fraction(1) if j <= m else rates[j]
            assert (1 << 26) % loss.denominator == 0
            return loss.numerator * (1 << (26 + 24 - j)) // loss.denominator
        if j == 24:
            return 0
        a, b = (visit(j + 1, suffix[-10:] + c) for c in "01")
        if j < m:
            return max(2 * a, a + b)
        return 2 * max(a, b)

    answer = Fraction(visit(0, ""), 1 << 50)
    visit.cache_clear()
    return answer


def certify():
    k11 = {b: game.exact(13, 11, b, strong=13) for b in (3, 4)}
    k12 = game.exact(13, 12, 4, strong=13)
    k13 = game.elementary(13, 13, 20, opposite=True)
    single = {m: game.exact(26, 19, 1, strong=m) for m in (22, 23, 24)}

    def upper(d):
        if d.columns == 1:
            if d.n != 26 or d.average != 19:
                raise ValueError("Bad one-edit design")
            return single[d.opposite]
        if d.opposite != 13 or d.n != 13:
            raise ValueError("Bad two-edit design")
        if d.average == 11:
            return k11[d.columns]
        if d.average == 12:
            return ceil(d.columns / 4) * k12
        if d.average == 13:
            return k13
        raise ValueError("Unsupported cutoff")

    rates = {}
    for t in range(8, 25):
        values = [upper(serial.design(t, b)) for b in (1, *range(3, 21), 100000)]
        rates[t] = max(values)
        if rates[t] != serial.price(t):
            raise ValueError("Schedule differs from promised risk bound")
    return rates, {
        "single": {str(m): v for m, v in single.items()},
        "k11": {str(b): v for b, v in k11.items()},
        "four_at_12": k12,
        "shared_unanimity": k13,
    }


def analyze():
    rows = burden()
    rates, checks = certify()
    costs = fees(rows, rates)
    if any(bellman(m, rates) != v for m, v in enumerate(costs)):
        raise ValueError("Backward optimization disagrees with the prefix calculation")
    if max(costs) > ALPHA:
        raise ValueError("Joint limit exceeded")
    changes = {}
    for t in (16, 19, 24):
        attempt = fees(rows, {**rates, t: rates[t - 1]})
        if max(attempt) <= ALPHA:
            raise ValueError("A cheaper boundary may exist")
        changes[str(t)] = {"maximum": max(attempt), "m": attempt.index(max(attempt))}
    masks = {}
    for name, windows in {
        "seven": ((7, 7),),
        "nine_of_ten": ((9, 10),),
        "eight": ((8, 8),),
        "ten_of_eleven": ((10, 11),),
        "serial": serial.WINDOWS,
        "two_gaps": ((11, 13), *serial.WINDOWS),
    }.items():
        masks[name] = probability(windows)
    if min(masks[k] for k in ("seven", "nine_of_ten", "two_gaps")) <= ALPHA:
        raise ValueError("Delay example no longer excludes the shorter rule")
    if masks["serial"] != costs[-1] or max(costs) != costs[-1]:
        raise ValueError("Worst case changed")
    power = {}
    for num in (50, 60, 70, 80, 90, 95, 100):
        p = Fraction(num, 100)
        power[str(num)] = {
            "eight": probability(((8, 8),), 12, p),
            "serial": probability(serial.WINDOWS, 12, p),
        }
    return {
        "checks": checks,
        "alarm": masks,
        "power_in_12": power,
        "rates": list(rates.values()),
        "risk_by_m": costs,
        "maximum": max(costs),
        "later_by_one": changes,
        "prefix_counts": [dict(sorted((str(t), v) for t, v in r.items())) for r in rows],
    }


def encode(rate):
    if isinstance(rate, Fraction):
        return [rate.numerator, rate.denominator]
    raise TypeError("Unexpected value")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/serial"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = analyze()
    blob = json.dumps(data, default=encode, indent=2) + "\n"
    artifact = args.out / "proof.json"
    if args.verify:
        if json.loads(artifact.read_text()) != json.loads(blob):
            raise ValueError("Different serial certificate")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        with artifact.open("x") as f:
            f.write(blob)
    print("Maximum", float(data["maximum"]), data["maximum"])
    for name, power in data["power_in_12"].items():
        print(name, *map(float, power.values()))
