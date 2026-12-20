"""Check both the joint risk and the largest admissible distance cutoffs for early release."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from functools import cache
from pathlib import Path

from kernsight import immediate, neutral

if __package__:
    from . import neutral_proof as base
else:
    import neutral_proof as base

H = base.H
SCALE = base.UNIT


def edge(state, symbol):
    informative, calendar = base.next_state(state, symbol) or (None, None)
    if calendar is None:
        return -1
    if informative is None:
        d = 0
        while calendar is not None:
            d += 1
            calendar = base.advance(calendar, True)
        if not 1 <= d <= 7:
            raise ValueError("Unexpected binary distance")
        return -1 - d
    return informative, calendar


@cache
def machine():
    ids = {base.START: 0}
    states = [base.START]
    moves = []
    for s in states:
        row = []
        for v in base.SIGNS:
            child = edge(s, v)
            if type(child) is int:
                row.append(child)
                continue
            if child not in ids:
                ids[child] = len(states)
                states.append(child)
            row.append(ids[child])
        moves.append(tuple(row))
    return moves


def profile(price, cuts):
    if set(cuts) != set(neutral.DEFER) or any(
        type(x) is not int or not 0 <= x <= 7 for x in cuts.values()
    ):
        raise ValueError("Need four integer cutoffs in 0..7")
    moves = machine()
    # Index -1 denotes an immediate binary alarm, -2 is one vote short, etc.
    post = [[0] * len(moves) for _ in range(H + 1)]
    for t in range(H, 0, -1):
        cost = []
        for d in reversed(range(8)):
            j = t if d <= cuts.get(t, 7) else neutral.DEFER[t]
            cost.append(base.charge(j, price))
        v = post[t] + cost
        post[t - 1] = [max(v[minus], v[plus], v[idle]) for minus, plus, idle in moves]
    result = []
    for m in range(H + 1):
        v = post[m]
        # If a stop happens in this recursion, ignore any shift in the
        # confirmation schedule and charge the full price of an early alarm.
        for j in range(m):
            c = v + [SCALE << j] * 8
            v = [max(c[a] + c[b], 2 * c[a], 2 * c[z]) for a, b, z in moves]
        result.append(Fraction(v[0], SCALE << m))
    return result


def experiment():
    output = {"states": len(machine()), "cuts": immediate.CUTS, "schedules": {}}
    comparison = output["schedules"]
    for name, f in base.FORMS.items():
        risk = profile(f, immediate.CUTS)
        if risk != base.risk(f)[0] or max(risk) > base.LIMIT:
            raise ArithmeticError("Different bound from the deferred procedure")
        comparison[name] = base.summarize(risk)
    for time, cut in immediate.CUTS.items():
        candidate = dict.fromkeys(immediate.CUTS, 0)
        candidate[time] = cut + 1
        risk = profile(base.FORMS["priority"], candidate)
        if max(risk) <= base.LIMIT:
            raise ArithmeticError("A larger cutoff still works")
        comparison[f"raise-{time}"] = base.summarize(risk)
    for t in range(8, 25):
        for d in range(8):
            j = t if d <= immediate.CUTS.get(t, 7) else neutral.DEFER[t]
            if immediate.requirement(t, d) != j:
                raise ValueError("Incorrect controller mapping")
    return output


def check(data, raw):
    rows = {}
    for line in raw.decode().splitlines():
        k, *v = line.split()
        if k in rows:
            raise ValueError("Duplicate check")
        rows[k] = [Fraction(int(x), 1 << 50) for x in v]
    if rows != {k: r["fees"] for k, r in data["schedules"].items()}:
        raise ValueError("Different exact costs in literal window computation")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("results/immediate"))
    cli.add_argument("--source", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.source and not args.verify:
        cli.error("Supply the independent table when creating the archive")
    table = args.out / "literal.txt"
    raw = (args.source or table).read_bytes()
    data = experiment()
    check(data, raw)
    encoded = (json.dumps(data, indent=2, sort_keys=True, default=base.encode) + "\n").encode()
    args.out.mkdir(exist_ok=True, parents=True)
    for p, body in ((table, raw), (args.out / "proof.json", encoded)):
        if args.verify:
            if p.read_bytes() != body:
                raise ValueError("Different proof or checker data")
        else:
            with p.open("xb") as f:
                f.write(body)
    print(data["states"], "states")
    for name, v in data["schedules"].items():
        print(name, v["maximum"], v["worst_m"])


if __name__ == "__main__":
    main()
