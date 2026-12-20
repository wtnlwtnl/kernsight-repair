"""Finite horizon accounting for idle, plus and minus observations.

One proof uses pairs of run lengths. The independent C++ checker uses
literal windows, shared-bit replays and separately specified prices.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from pathlib import Path

from kernsight import neutral, order_range, priority, serial

H = 24
START = ((0, 0), (0, 0))
UNIT = 1 << 26
SIGNS = (-1, 1, 0)
LIMIT = Fraction(1, 20)
FORMS = {"nominal": serial.price, "range": order_range.price, "priority": priority.price}


def advance(pair, yes):
    a, b = pair
    if not yes:
        return (0, a)
    return None if a == 7 or a + b >= 9 else (a + 1, b)


def next_state(s, x):
    informative, calendar = s
    calendar = advance(calendar, x == 1)
    if calendar is None:
        return None
    if x and informative is not None:
        informative = advance(informative, x == 1)
    return informative, calendar


@cache
def network():
    nodes = [START]
    number = {START: 0}
    edges = []
    for pair in nodes:
        row = []
        for symbol in SIGNS:
            v = next_state(pair, symbol)
            if v is None:
                row.append(-1)
                continue
            if v not in number:
                number[v] = len(nodes)
                nodes.append(v)
            row.append(number[v])
        edges.append(tuple(row))
    automatic = tuple(tuple(-1 if j < 0 or nodes[j][0] is None else j for j in e) for e in edges)
    return tuple(nodes), tuple(edges), automatic


def charge(t, price):
    v = price(max(8, t)) * UNIT
    if v.denominator != 1:
        raise ValueError("Nondyadic charge")
    return int(v)


def risk(price, blocked=tuple(neutral.DEFER)):
    nodes, hold, go = network()
    edges = [None] + [hold if t in blocked else go for t in range(1, H + 1)]
    reachable = {0}
    sizes = [1]
    for t in range(1, H + 1):
        reachable = {v for state in reachable for v in edges[t][state] if v >= 0}
        sizes.append(len(reachable))
    # Post-change, maximize over each possible sign, including idle.
    after = [[0] * len(nodes) for _ in range(H + 1)]
    for t in range(H, 0, -1):
        c = after[t] + [charge(t, price)]
        after[t - 1] = [max(c[neg], c[pos], c[skip]) for neg, pos, skip in edges[t]]
    # Before change the three vertices are pure minus, pure idle and
    # an informative fair sign. Scale by 2 on every step toward the root.
    values = []
    for m in range(H + 1):
        v = after[m]
        for t in range(m, 0, -1):
            c = v + [UNIT << (m - t)]
            v = [max(2 * c[neg], 2 * c[skip], c[neg] + c[pos]) for neg, pos, skip in edges[t]]
        values.append(Fraction(v[0], UNIT << m))
    return values, sizes


def scenarios():
    """Profiles fixed in docs/neutral.md. No prior signs at onset."""
    profiles = {
        "always_slow": (10, 0, 0),
        "all_informative": (8, 2, 0),
        "some_quiet": (8, 0, 2),
        "intermittent": (6, 0, 4),
        "contrary": (6, 2, 2),
        "fair": (5, 5, 0),
    }
    d = {}
    for name, (plus, minus, idle) in profiles.items():

        def run(suppressed, probabilities=(minus, plus, idle)):
            masses = Counter({START: 1})
            first = []
            for t in range(1, H + 1):
                alarm = 0
                future = Counter()
                for s, mass in masses.items():
                    for symbol, weight in zip(SIGNS, probabilities, strict=True):
                        if not weight:
                            continue
                        v = next_state(s, symbol)
                        if v is None or v[0] is None and t not in suppressed:
                            alarm += mass * weight
                        else:
                            future[v] += mass * weight
                if alarm + sum(future.values()) != 10 * sum(masses.values()):
                    raise ValueError("Missing mass")
                masses = future
                first.append(Fraction(alarm, 10**t))
            return {
                "by_12": sum(first[:12]),
                "by_16": sum(first[:16]),
                "by_24": sum(first),
                "delay_or_25": 25 - sum((24 - i) * p for i, p in enumerate(first)),
                "first": first,
            }

        d[name] = {
            "tenths": [plus, minus, idle],
            "binary": run(range(1, 25)),
            "immediate": run(()),
            "revised": run(neutral.DEFER),
        }
    return d


def summarize(values):
    return {"maximum": max(values), "worst_m": values.index(max(values)), "fees": values}


def analyze():
    table = {}
    for key, p in FORMS.items():
        accepted, counts = risk(p)
        immediate, _ = risk(p, ())
        binary, _ = risk(p, tuple(range(1, 25)))
        if max(accepted) > LIMIT or max(accepted) != max(binary):
            raise ArithmeticError("Invalid calibration")
        table[key] = {
            "revised": summarize(accepted),
            "binary": summarize(binary),
            "immediate": summarize(immediate),
            "reachable": counts,
        }
    remove = {}
    for j in neutral.DEFER:
        alternative = risk(priority.price, tuple(t for t in neutral.DEFER if t != j))[0]
        if max(alternative) <= LIMIT:
            raise ArithmeticError("A release time did not need to be withheld")
        remove[str(j)] = summarize(alternative)
    return {
        "nodes": len(network()[0]),
        "defer": neutral.DEFER,
        "charges": table,
        "remove_one": remove,
        "scenarios": scenarios(),
    }


def encode(x):
    if isinstance(x, Fraction):
        return [x.numerator, x.denominator]
    raise TypeError("Unexpected value")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    d = analyze()
    data = (json.dumps(d, sort_keys=True, indent=2, default=encode) + "\n").encode()
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "proof.json"
    if a.verify:
        if path.read_bytes() != data:
            raise ValueError("Unmatched risk calculation")
    else:
        with path.open("xb") as f:
            f.write(data)
    print("Paired memory states", d["nodes"])
    for key, x in d["charges"].items():
        print(key, x["revised"]["maximum"], "immediate ceiling", float(x["immediate"]["maximum"]))
    for key, x in d["scenarios"].items():
        print(key, *(round(float(x[q]["by_12"]), 6) for q in ("binary", "revised")))


if __name__ == "__main__":
    main()
