"""Check the full fair-bit calculation and the two-piece power comparison exactly."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction as F
from pathlib import Path

from kernsight import shadow as s


def affected(d, prob, unchanged=8, changed=12):
    """Conditional crossing in changed rows given survival under fair initial bits."""
    q = s.survivors(d)[unchanged]
    original = sum(q)
    out = []
    for _ in range(changed):
        q = (sum(q) * (1 - prob), *(x * prob for x in q[:-1]))
        out.append(1 - sum(q) / original)
    return out


def summary(method):
    d = s.minimum(method)
    rates = s.rates(method)
    rows = []
    total = F(0)
    for t, cap in enumerate(rates, d):
        choices = []
        for v in s.designs(method, t):
            power = v.tail(s.ALT)
            total += power
            choices.append({"n": v.n, "k": v.k, "size": v.tail(s.NULL), "power": power})
        rows.append({"t": t, "design": choices, "r": cap})
    out = {"choices": rows}
    if method == "bet":
        out["ville_plus_confirmation"] = F(1, 40) + max(rates)
        if out["ville_plus_confirmation"] > s.ALPHA:
            raise ValueError("Mixture and confirmation exceed the cap")
        return out
    risks = s.risk(d, rates)
    if (max(risks) <= s.ALPHA) != (method not in ("loose", "fast")):
        raise ValueError("Changed risk classification")
    return {
        **out,
        "F": s.crossings(d),
        "R": risks,
        "upper": max(risks),
        "max_at": risks.index(max(risks)),
        "mean_power": total / (len(rates) * 2),
    }


def check_frontier():
    """A proof by dominance. Compare against every exact single-condition frontier."""
    alpha = s.ALPHA
    f = s.crossings(8)

    def limit(m):
        return (alpha - f[m]) / (1 - f[m])

    def best(cap):
        return (s.optimal(29, cap), s.optimal(14, cap))

    hi, lo = best(alpha), best(s.constant_cap())
    single, pair = (v.tail(s.NULL) for v in hi)
    one, two = (v.tail(s.ALT) for v in hi)
    other_one, other_two = (v.tail(s.ALT) for v in lo)
    penalty = F(3, 512) + F(255, 512) * single + F(254, 512) * pair
    below = max(rate for n in (14, 29) for rate, _, _ in s.frontier(n) if rate < single)
    if not all(
        (
            hi == (s.Design(28, 19), s.Design(13, 10)),
            lo == (s.Design(29, 20), s.Design(14, 11)),
            hi == s.designs("coupled", 16),
            lo == s.designs("coupled", 17),
            single < pair,
            best(below) == lo,
            best(limit(10)) == lo,
            limit(10) < single <= limit(9) < pair,
            best(limit(9)) == (hi[0], lo[1]),
            penalty > alpha,
            0 < one - other_one < two - other_two,
            s.survivors(8)[9][0] == F(255, 512),
            sum(s.survivors(8)[9][1:]) == F(254, 512),
            max(s.risk(8, s.rates("coupled"))) == F(52291, 1048576),
            max(s.risk(8, [s.constant_cap()] * 17)) == alpha,
            s.crossings(7)[24] > alpha > f[24],
        )
    ):
        raise ValueError("The proposed dominance proof did not verify")
    return {
        "cap_by_m9": limit(9),
        "cap_by_m10": limit(10),
        "constant": s.constant_cap(),
        "penalty": penalty,
        "single_gain": one - other_one,
        "pair_loss": two - other_two,
        "largest_frontier_below_19_of_28": below,
        "frontiers": {str(n): [[v.n, v.k, a, b] for a, b, v in s.frontier(n)] for n in (29, 14)},
    }


def study():
    return {
        "certificate": check_frontier(),
        "methods": {key: summary(key) for key in s.METHODS},
        "power_changed": {
            str(k): {str(d): affected(d, F(k, 100)) for d in (2, 7, 8, 9)}
            for k in (50, 60, 70, 80, 90, 95, 100)
        },
    }


def encode(x):
    if not isinstance(x, F):
        raise TypeError("Unexpected data in exact calculation")
    return str(x)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/shadow"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    answer = study()
    dest = args.out / "proof.json"
    text = json.dumps(answer, indent=2, default=encode) + "\n"
    if args.verify:
        if dest.read_text() != text:
            raise ValueError("Changed certificate")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        with dest.open("x") as f:
            f.write(text)
    for k, row in answer["methods"].items():
        upper = row.get("upper", row.get("ville_plus_confirmation"))
        print(k, "upper", round(float(upper), 8), row.get("max_at"))
    print(
        "d=8 timely given survival to m=8",
        {k: round(float(v["8"][-1]), 5) for k, v in answer["power_changed"].items()},
    )
