"""Replay complementary partitions of every post-pilot table and compare fixed vote designs."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import split_study as old

from kernsight import deadlines, pilot, redraw, remaining

METHODS = ("binomial", *remaining.METHODS)


def count(index, limits, assignment, guard, short, long, before, after, *, fixed):
    rule = fixed.rule
    columns = remaining.obligations(rule)
    n, m = len(short), len(long)
    h = m // 2 + 1
    if n != fixed.design.n or list(assignment) != [rule.lookup(i) for i in range(1 << rule.width)]:
        raise ValueError("Pilot changed")
    atoms = tuple((a, j, a == x) for j, x in enumerate(assignment) for a in pilot.subsets(x))
    pop = old.ballots(short + long, atoms, limits, 0, guard)
    if pop.veto or not pop.eligible:
        raise ValueError(
            "This cohort has no pooled vetoes. Extend timing-only analysis separately."
        )
    first = deadlines.Panel(fixed, short, guard)
    held = deadlines.Panel(fixed, long, guard).level(h)
    levels = {}
    if (first.level(fixed.design.k) >= 1, held >= 1) != (before, after):
        raise ValueError("Level disagrees with original split")
    result = {
        "index": index,
        "n": n,
        "m": m,
        "columns": columns,
        "held_level": held,
        "mask": rule.default,
    }
    split_by_k = {}
    for method in METHODS:
        if method == "binomial":
            k = fixed.design.k
            cutoff = remaining.bound(n, m, columns, k)
        else:
            cutoff = remaining.design(n, m, columns, method=method)
            if cutoff.error > remaining.ALPHA or not cutoff.possible:
                raise ArithmeticError("Unexpected budget")
            k = cutoff.k
        if k not in split_by_k:
            split_by_k[k] = redraw.partitions(pop, n, k, h)
            levels[k] = first.level(k)
        bins = split_by_k[k]
        if Fraction(bins.first_only, bins.total) > cutoff.error:
            raise ArithmeticError("More unsupported subsets than the derived bound")
        outcome = (
            ("both" if after else "first_only")
            if levels[k] >= 1
            else ("second_only" if after else "neither")
        )
        if getattr(bins, outcome) == 0:
            raise ArithmeticError("Observed split impossible")
        result[method] = {
            "k": k,
            "s": cutoff.s,
            "bound": str(cutoff.error),
            "counts": bins._asdict(),
            "outcome": outcome,
            "level": levels[k],
        }
    return result


def summary(rows):
    arrivals = [r for r in rows if "mask" in r]
    output = {"releases": len(rows), "proposals": len(arrivals)}
    for method in METHODS:
        expected = Counter()
        nominal = Counter()
        observed = Counter()
        for row in arrivals:
            r = row[method]
            nominal[r["outcome"]] += 1
            total = sum(r["counts"].values())
            for name, value in r["counts"].items():
                expected[name] += Fraction(value, total)
            level = r["level"]
            if level >= 0:
                item = "anchor_only" if level == 0 else "complete"
                observed[item] += 1
                if level <= row["held_level"]:
                    observed[item + "_at_level"] += 1
                if level >= 501:
                    observed["at_five"] += 1
                    observed["supported_five"] += int(row["held_level"] >= 501)
        output[method] = {
            "expected": {k: float(v) for k, v in expected.items()},
            "nominal": dict(nominal),
            "observed": dict(observed),
        }
    return output


def study(root):
    with gzip.open(root / "split" / "splits.jsonl.gz", "rt") as src:
        prior = {(r["source"], r["index"]): r for r in map(json.loads, src)}
    all_rows = []
    designs = Counter()
    for source, size in old.SIZES.items():
        records = (
            old.native(root, count) if source == "physical" else old.software(root, source, count)
        )
        batch = []
        for row in records:
            r = prior.pop((source, row["index"]))
            if "mask" in row:
                for item in ("counts", "outcome", "k"):
                    if row["binomial"][item] != r[item]:
                        raise ValueError(f"Original {item} differs")
                designs[(row["n"], row["m"], row["columns"], *(row[j]["k"] for j in METHODS))] += 1
            elif r["outcome"] != "no_proposal":
                raise ValueError("Missing trial")
            batch.append(dict(source=source, **row))
        if len(batch) != size:
            raise ValueError("Release count differs")
        all_rows.extend(batch)
        print(source, size, flush=True)
    if prior:
        raise ValueError("Unexpected omissions")
    table = {k: summary([r for r in all_rows if r["source"] == k]) for k in old.SIZES}
    table["combined"] = summary(all_rows)
    table["designs"] = [
        dict(zip(("n", "remaining", "columns", *METHODS, "count"), (*key, value), strict=True))
        for key, value in sorted(designs.items())
    ]
    return table, all_rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/remaining"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    summary, rows = study(args.root)
    path = args.out / "study.json"
    detail = args.out / "partitions.jsonl.gz"
    if args.verify:
        with gzip.open(detail, "rt") as handle:
            if summary != json.loads(path.read_text()) or rows != list(map(json.loads, handle)):
                raise ValueError("Changed decision or partition")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        raw = "".join(json.dumps(r, allow_nan=False) + "\n" for r in rows)
        with detail.open("xb") as handle:
            handle.write(gzip.compress(raw.encode(), mtime=0))
        with path.open("x") as handle:
            json.dump(summary, handle, indent=2, allow_nan=False)
            handle.write("\n")


if __name__ == "__main__":
    main()
