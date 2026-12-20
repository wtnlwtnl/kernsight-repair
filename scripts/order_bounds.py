"""Recount the false reports in the common-coin order game."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from math import comb
from pathlib import Path

from kernsight import order_game as game


def outcome(n, b):
    d = game.design(n, b)

    def leaves(prob):
        value = prob * (1 << n)
        if value.denominator != 1:
            raise ArithmeticError("Non-integral leaf count")
        return int(value)

    naive = 10 if n == 13 else 18
    simple = next(
        k
        for k in range(n // 2 + 1, d.opposite + 1)
        if game.elementary(n, k, b) + game.elementary(n, d.opposite, b, opposite=True)
        <= Fraction(1, 20)
    )
    return {
        "n": n,
        "columns": b,
        "average": d.average,
        "opposite": d.opposite,
        "leaves": 1 << n,
        "bad_at_most": leaves(d.risk),
        "proof": d.method,
        "ordinary": naive,
        "ordinary_iid": sum(comb(n, i) for i in range(naive, n + 1)),
        "ordinary_one_adaptive": leaves(game.single(n, naive)),
        "union_average": simple,
        "union_at_cutoffs": leaves(
            game.elementary(n, d.average, b) + game.elementary(n, d.opposite, b, opposite=True)
        ),
        "opposite_single": leaves(game.single(n, d.opposite, opposite=True)),
    }


def report():
    rows = [outcome(26, 1)] + [outcome(13, b) for b in range(3, 11)]
    # One case of each failed improvement suffices: duplicating a
    # column does not change a strategy or its event of over-reporting.
    lower = {
        "13_10_1_average": game.exact_count(13, 10, 1),
        "13_11_5_average": game.exact_count(13, 11, 5),
        "13_12_2_opposite": game.exact_count(13, 12, 2, strong=12),
        "26_18_1_average": game.exact_count(26, 18, 1),
        "26_21_1_opposite": game.exact_count(26, 21, 1, strong=21),
    }
    # For an upper threshold equal to the lower, any error in the
    # average with k visible hits also fails the opposite majority.
    if any(20 * v <= 1 << int(tag.split("_")[0]) for tag, v in lower.items()):
        raise ValueError("Failed lower bound")
    if any(20 * r["bad_at_most"] > r["leaves"] for r in rows):
        raise ValueError("Insufficient bound")
    return {"designs": rows, "counterexamples_in_binary_game": lower}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/order-game"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    path = args.out / "bounds.json"
    results = report()
    if args.verify:
        if json.loads(path.read_text()) != results:
            raise ValueError("Order thresholds changed")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump(results, f, indent=2, allow_nan=False)
            f.write("\n")
    print(results["counterexamples_in_binary_game"])
    print([s["bad_at_most"] for s in results["designs"]])
