"""Test a uniform, complementary partition model on previously frozen complete rules."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import deadline_study as earlier
import physical_trial
from redraw_study import ballots

from kernsight import deadlines, grades, minimal, pilot, redraw

SIZES = {"discovery": 336, "original": 336, "one": 336, "paths": 960, "physical": 120}


def count(index, limits, assignment, guard, short, long, before, after, *, fixed=None):
    plan = grades.design(21, 1 << assignment[-1].bit_count(), 26)
    n, k, h = plan.n, plan.k, len(long) // 2 + 1
    if (
        len(assignment) != 1 << len(limits)
        or len(short) != n
        or len(long) not in (20, 64, 200)
        or not set(assignment) <= set(pilot.subsets(assignment[-1]))
    ):
        raise ValueError("Missing design input")
    atoms = tuple(
        (a, j, a == chosen) for j, chosen in enumerate(assignment) for a in pilot.subsets(chosen)
    )
    pop = ballots(short + long, atoms, limits, 0, guard)
    first = (1 << n) - 1
    last = (1 << pop.size) - 1 - first

    def original(mask, need):
        votes = [(mask & ~f).bit_count() for f in pop.against]
        good = not pop.veto & mask and pop.eligible
        least = min(votes)
        return {
            "pass": good and least >= need,
            "behavior": good,
            "minimum": least,
            "first_weakest": list(atoms[votes.index(least)]),
        }

    left = original(first, k)
    right = original(last, h)
    if (left["pass"], right["pass"]) != (before, after):
        raise ValueError("Cannot reconstruct the nominal level")
    bins = redraw.partitions(pop, n, k, h)
    observed = (
        ("both" if after else "first_only") if before else ("second_only" if after else "neither")
    )
    if not getattr(bins, observed):
        raise ArithmeticError("Observed partition has zero count")
    return {
        "index": index,
        "mask": assignment[-1],
        "n": n,
        "k": k,
        "remaining": len(long),
        "h": h,
        "outcome": observed,
        "first": left,
        "second": right,
        "counts": bins._asdict(),
    }


def software(root, source, evaluate=count):
    with gzip.open(root / "deadlines" / (source + ".json.gz"), "rt") as handle:
        reference = json.load(handle)
    for vals, doc in zip(earlier.panels(root, source), reference, strict=True):
        spec, group, active, limits, rank, rows, guard, held, *legacy = vals
        index = spec["index"]
        if doc["group"] != group or doc["index"] != index or doc["active"] != bool(active):
            raise ValueError("Original rollout disagrees")
        if group != "standard":
            continue
        p = None
        if active:
            target = minimal.Target(tuple(limits), tuple(rank[:2]))
            p = deadlines.plan(rows[:3], target, rank)
        if bool(p) != ("mask" in doc):
            raise ValueError("Missing or extra proposal")
        if not p:
            yield {"index": index, "outcome": "no_proposal"}
            continue
        n, k = p.design.n, p.design.k
        if (p.rule.default, n, k, [list(x) for x in p.rule.cases]) != (
            doc["mask"],
            doc["n"],
            doc["k"],
            doc["cases"],
        ):
            raise ValueError("Pilot changed")
        fresh = (
            earlier.grade_study.schedule(n, rows[:10], rows[10:-10], rows[-10:])
            if legacy and legacy[0]
            else rows[3 : 3 + n]
        )
        if set(p.tokens) & {x.token for x in fresh + held}:
            raise ValueError("Pilot information reused")
        assignment = [p.rule.lookup(mask) for mask in range(1 << len(limits))]
        yield evaluate(
            index,
            limits,
            assignment,
            guard,
            fresh,
            held,
            doc["level"] >= 1,
            doc["held_level"] >= 1,
            fixed=p,
        )


def native(root, evaluate=count):
    for r in physical_trial.stream(root / "physical"):
        case, d = r["case"], r["decision"]
        if case["group"] != "mixed":
            continue
        i = case["index"]
        if not d.get("mask"):
            yield {"index": i, "outcome": "no_proposal"}
            continue
        arms = {0, *pilot.subsets(d["mask"])}
        guard = dict.fromkeys(arms, True)
        data = {"required": [], "held": [], "pilot": []}
        for tag, (token, order, times, delta) in r["log"]:
            if tag not in ("edge", "required", "held", "pilot"):
                continue
            if tag != "pilot" and set(order) != arms:
                raise ValueError("Incomplete nominal comparison")
            valid = {a: not any(v) for a, v in zip(order, delta, strict=True)}
            if tag == "edge":
                guard = {a: guard[a] and valid[a] for a in arms}
            else:
                ns = dict(zip(order, map(tuple, times), strict=True))
                data[tag].append(pilot.Block(token, tuple(order), ns, valid))
        info = d["reports"]["required"]
        rank = tuple(d["rank"])
        target = minimal.Target(tuple(d["limits"]), rank[:2])
        plan = deadlines.plan(data["pilot"], target, rank)
        if not plan or [plan.rule.lookup(j) for j in range(8)] != info["choices"]:
            raise ValueError("Native pilot changed")
        yield evaluate(
            i,
            d["limits"],
            info["choices"],
            guard,
            data["required"],
            data["held"],
            info["level"] >= 1,
            r["held"]["required"] >= 1,
            fixed=plan,
        )


def p_value(row):
    if row["outcome"] != "first_only":
        return Fraction(1)
    return Fraction(row["counts"]["first_only"], sum(row["counts"].values()))


def holm(rows):
    ordered = sorted(rows, key=p_value)
    prev = Fraction(0)
    for i, r in enumerate(ordered):
        p = p_value(r)
        adjusted = min(Fraction(1), max(prev, p * (len(rows) - i)))
        prev = adjusted
        r["p"] = float(p)
        r["adjusted"] = float(adjusted)
        r["reject"] = adjusted <= Fraction(1, 20)


def summary(rows):
    names = redraw.Split._fields
    expected = {k: Fraction(0) for k in names}
    seen = Counter()
    for r in rows:
        seen[r["outcome"]] += 1
        if "counts" not in r:
            continue
        total = sum(r["counts"].values())
        for name in names:
            expected[name] += Fraction(r["counts"][name], total)
    conflicts = seen["first_only"]
    upper = min(Fraction(1), expected["first_only"] / conflicts) if conflicts else Fraction(1)
    return {
        "total": len(rows),
        "observed": {k: seen[k] for k in (*names, "no_proposal")},
        "expected": {k: float(v) for k, v in expected.items()},
        "markov": float(upper),
        "smallest": min(row["p"] for row in rows),
        "flagged": sum(row["reject"] for row in rows),
    }


def study(root):
    rows = []
    for source, target in SIZES.items():
        batch = list(native(root) if source == "physical" else software(root, source))
        print(source, len(batch), flush=True)
        if len(batch) != target or len({r["index"] for r in batch}) != target:
            raise ValueError("Changed rollout count")
        rows.extend({"source": source, **r} for r in batch)
    holm(rows)
    return {
        **{s: summary([r for r in rows if r["source"] == s]) for s in SIZES},
        "combined": summary(rows),
    }, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/split"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    table, records = study(args.root)
    path = args.out / "study.json"
    detail = args.out / "splits.jsonl.gz"
    if args.verify:
        with gzip.open(detail, "rt") as handle:
            if table != json.loads(path.read_text()) or records != [json.loads(s) for s in handle]:
                raise ValueError("Changed count or coefficient")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        raw = "".join(json.dumps(r, allow_nan=False) + "\n" for r in records)
        with detail.open("xb") as handle:
            handle.write(gzip.compress(raw.encode(), mtime=0))
        with path.open("x") as handle:
            json.dump(table, handle, indent=2, allow_nan=False)
            handle.write("\n")
    for name, row in table.items():
        print(name, row["observed"]["first_only"], row["expected"]["first_only"], row["flagged"])


if __name__ == "__main__":
    main()
