"""All feasible sample sizes for the fixed complementary-partition cohorts."""

from __future__ import annotations

import argparse
import gzip
import json
from fractions import Fraction
from functools import lru_cache
from math import comb
from pathlib import Path

import split_study as old

from kernsight import pilot, redraw, remaining

METHODS = ("simple", "optimized")
REPORT = ("cap", "one_less", "two_less", "power")


@lru_cache(maxsize=8192)
def compare(n, N, b):
    m = N - n
    lower = remaining.design(n, m, 1)
    a, c, x = [remaining.design(n, m, b, method=t) for t in remaining.METHODS]
    y = min((a, c), key=lambda t: (t.k, t.error))
    if not lower.k <= x.k <= y.k:
        raise ArithmeticError("Inconsistent design")
    return lower, x, y


def power(n, k):
    return Fraction(sum(comb(n, i) * 4**i for i in range(k, n + 1)), 5**n)


def point(pop, b, n):
    m = pop.size - n
    lower, x, y = compare(n, pop.size, b)

    def checks(t):
        if not t.possible:
            return [0, 0]
        counts = redraw.partitions(pop, n, t.k, m // 2 + 1)
        if Fraction(counts.first_only, counts.total) > t.error or t.error > remaining.ALPHA:
            raise ArithmeticError("Invalid partition probability")
        return [counts.both, counts.first_only]

    opt = checks(x)
    return {
        "n": n,
        "denominator": comb(pop.size, n),
        "lower": lower.k,
        "optimized": [x.k, *opt],
        "simple": [y.k, *(opt if x.k == y.k else checks(y))],
    }


def count(index, limits, assignment, guard, short, long, before, after, *, fixed):
    b = remaining.obligations(fixed.rule)
    atoms = tuple((a, j, a == x) for j, x in enumerate(assignment) for a in pilot.subsets(x))
    pop = old.ballots(short + long, atoms, limits, 0, guard)
    if pop.veto or not pop.eligible or fixed.screening != 21:
        raise ValueError("Unexpected behavior or budget")
    cap = (80 - fixed.screening) // len(fixed.arms)
    if cap not in (14, 29) or cap >= pop.size:
        raise ValueError("Insufficient population")
    curve = [point(pop, b, n) for n in range(1, cap + 1)]
    return {"index": index, "columns": b, "size": pop.size, "arms": len(fixed.arms), "curve": curve}


def criterion(row, regime, method):
    curve = row["curve"]
    if regime == "power":
        # max keeps the first (smallest) n when power ties
        return max(curve, key=lambda x: power(x["n"], x[method][0]))
    return curve[-1 - REPORT.index(regime)]


def summary(rows):
    out = {"proposals": len(rows)}
    for regime in REPORT:
        digest = {}
        for method in METHODS:
            good = bad = Fraction()
            cost = efficient = strict = helped = 0
            for row in rows:
                pt = criterion(row, regime, method)
                k, both, only = pt[method]
                total = pt["denominator"]
                good += Fraction(both, total)
                bad += Fraction(only, total)
                cost += 21 + (pt["n"] * row["arms"] if k <= pt["n"] else 0)
                efficient += int(k == pt["lower"])
                strict += int(pt["optimized"][0] < pt["simple"][0])
                helped += int(pt["optimized"][1] > pt["simple"][1])
            digest[method] = {
                "supported": float(good),
                "unsupported": float(bad),
                "calls": cost,
                "meets_lower_cutoff": efficient,
                "lower_k_at_n": strict,
                "gain_at_n": helped,
            }
        out[regime] = digest
    return out


def study(root):
    with gzip.open(root / "remaining" / "partitions.jsonl.gz", "rt") as src:
        earlier = {(r["source"], r["index"]): r for r in map(json.loads, src)}
    panels = []
    table = {}
    for source, size in old.SIZES.items():
        raw = old.native(root, count) if source == "physical" else old.software(root, source, count)
        sample = list(raw)
        print(source, len(sample), flush=True)
        if len(sample) != size:
            raise ValueError("Opportunity omitted")
        chosen = []
        for r in sample:
            previous = earlier.pop((source, r["index"]))
            if "curve" not in r:
                if previous["outcome"] != "no_proposal":
                    raise ValueError("Missing study")
                continue
            p = r["curve"][previous["n"] - 1]
            for method, entry in [
                ("optimized", previous["crossing"]),
                (
                    "simple",
                    min(
                        (previous["union"], previous["independent_of_width"]), key=lambda x: x["k"]
                    ),
                ),
            ]:
                if p[method] != [
                    entry["k"],
                    entry["counts"]["both"],
                    entry["counts"]["first_only"],
                ]:
                    raise ValueError("Original size/count changed")
            chosen.append({"source": source, **r})
        panels.extend(chosen)
        table[source] = summary(chosen)
    if earlier or len(panels) != 933:
        raise ValueError("Incomplete cohort")
    table["combined"] = summary(panels)
    return table, panels


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/remaining-budget"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    table, records = study(args.root)
    summary_path = args.out / "study.json"
    detail = args.out / "curves.jsonl.gz"
    if args.verify:
        with gzip.open(detail, "rt") as handle:
            if table != json.loads(summary_path.read_text()) or records != list(
                map(json.loads, handle)
            ):
                raise ValueError("Curve or decision changed")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        raw = "".join(json.dumps(r, allow_nan=False) + "\n" for r in records)
        with detail.open("xb") as handle:
            handle.write(gzip.compress(raw.encode(), mtime=0))
        with summary_path.open("x") as handle:
            json.dump(table, handle, indent=2, allow_nan=False)
            handle.write("\n")


if __name__ == "__main__":
    main()
