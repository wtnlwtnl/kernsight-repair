"""Confidence intervals over paired swaps in three completed experiments."""

import argparse
import json
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from kernsight.assignment import intervals

RISKS = (Fraction(1, 20), Fraction(1, 100))


def summarize(total, active, wins, losses):
    ties = active - wins - losses
    bounds = intervals(wins, losses, ties, inactive=total - active, risks=RISKS)
    return {
        "trials": total,
        "assigned": active,
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "net": wins - losses,
        "intervals": {str(int((1 - risk) * 100)): asdict(bounds[risk]) for risk in RISKS},
    }


def study(root):
    def source(name):
        return json.loads((root / name / "study.json").read_text())

    physical = source("physical")["mixed"]
    n, m = physical["n"], physical["picks"]
    results = {}
    for arm in ("fixed", "switch", "repeat"):
        comp = physical["rule_vs"][arm]
        wins, losses = comp["left_only"], comp["right_only"]
        if (
            wins + losses + comp["both"] + comp["neither"] != n
            or wins + comp["both"] != physical["methods"]["rule"]["support"]
            or losses + comp["both"] != physical["methods"][arm]["support"]
            or physical["methods"][arm]["voters"] != m
            or comp["neither"] < n - m
        ):
            raise ValueError("Invalid period totals")
        results["rule_" + arm] = summarize(n, m, wins, losses)
    for which, label in (("grouping", "chinook"), ("schedule", "sakila")):
        data = source(which)
        comp = data["primary"]
        n = data["all"]["anchor"]["eligible"]
        wins, losses = comp["improved"], comp["worsened"]
        if (
            comp["difference"] != wins - losses
            or abs(comp["difference_points"] - (wins - losses) / n * 100) > 1e-9
        ):
            raise ValueError("Invalid discordance counts")
        results[label] = summarize(n, n, wins, losses)
    if len(results) != 5:
        raise ValueError("Multiplicity family changed")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/assignment"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    observed = study(args.root)
    path = args.out / "study.json"
    if args.verify:
        if observed != json.loads(path.read_text()):
            raise ValueError("Assignment interval mismatch")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump(observed, f, allow_nan=False, indent=2)
            f.write("\n")
    for name, row in observed.items():
        print(
            name,
            row["net"],
            row["trials"],
            [[d["lower"], d["upper"], d["denominator"]] for d in row["intervals"].values()],
        )


if __name__ == "__main__":
    main()
