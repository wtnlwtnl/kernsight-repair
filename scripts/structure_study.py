"""Audit the two-thirds feasibility theorem on the original small-panel decisions."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import catalog_trial as io
import policy_study as ps
from deadline_reference import Reference

from kernsight import deadlines as dd
from kernsight import explain, structure

SOURCES = ("discovery", "original", "one", "pipelines", "catalog", "paths", "duck", "engine")
NAMES = {"catalog": ("direct", "joined"), "engine": ("primary",)}


def direct(reference, k, radius):
    """Try each available edit on each deadline set, keeping the proposal fixed at D."""
    vertices = set()
    proposal = reference.arms[0]
    for j in reference.masks:
        available = []
        for a in reference.arms:
            if j == reference.maximum and a != proposal:
                continue
            if reference.clean[a] and min(reference.facts(a, j, radius)) >= k:
                available.append(a)
        if not available:
            return None
        if proposal.bit_count() == 2 and any(a != proposal for a in available):
            if proposal in available:
                raise ValueError("The same edit both passed and failed")
            vertices = {s for s in vertices if (s & j) != s}
            vertices.add(j)
    return tuple(sorted(vertices))


def inspect(case):
    row = {"index": case.spec["index"], "group": case.group, "active": case.active}
    if not case.active:
        return row
    fixed = dd.plan(case.rows[:3], case.target, case.rank)
    if not fixed:
        return row
    n, k = fixed.design.n, fixed.design.k
    rows = [x.restrict(fixed.arms) for x in case.fresh(n)]
    panel = dd.Panel(fixed, rows, case.guard)
    oracle = Reference(fixed, rows, case.guard)
    check = structure.Check(panel, k)
    level = structure.level(panel, k)
    if level != panel.level(k) or check.frozen() != (level >= 1):
        raise ValueError("Frozen policy differs between the two procedures")
    audit = check.hindsight()
    for radius in sorted({0, 500, max(0, level - 1), min(2000, max(0, level))}):
        empirical = structure.Check(panel, k, radius).hindsight()
        full = direct(oracle, k, radius)
        if empirical.feasible != (full is not None) or empirical.maxima != (full or ()):
            raise ValueError("Hindsight ceiling disagrees with enumerating all actions at each set")
    f = fixed.rule
    incompatible = len({a for _, a in f.cases}) < len(f.cases)
    if audit.anchor != (level >= 0) or (level > 0 and (not audit.feasible or incompatible)):
        raise ValueError("Structural contradiction")
    row.update(
        mask=f.default,
        n=n,
        k=k,
        labels=len(f.cases),
        incompatible=incompatible,
        level=level,
        feasible=audit.feasible,
        reason=audit.reason,
        maxima=list(audit.maxima),
    )
    if level >= 1:
        maxima = tuple(sorted(m for m, _ in f.cases))
        if maxima != audit.maxima:
            raise ValueError("Maximal single-edit scopes differ")
        held = dd.Panel(fixed, case.held, case.guard)
        row["held"] = held.complete(len(case.held) // 2 + 1)
        if f.default.bit_count() == 2:
            p = explain.explain(
                dd.Report(f, level, fixed.cost),
                f.all,
                stages=list(map(str, range(f.width))),
                edits=list(map(str, range(f.width))),
            )
            by, edges = explain.counts(f)
            witness = list(map(int, p["smallest_forcing_set"]))
            if len(witness) > 2 or sum(by.values()) != 1 << f.width:
                raise ValueError("Too many deadlines or wrong total")
            tally = Counter(f.lookup(j) for j in oracle.masks)
            for j, (changed, pair) in enumerate(edges):
                flip = [
                    (f.lookup(m), f.lookup(m | (1 << j))) for m in oracle.masks if not m & (1 << j)
                ]
                if changed != sum(x != y for x, y in flip) or pair != sum(
                    x != f.default == y for x, y in flip
                ):
                    raise ValueError("Wrong edge count")
            if by != tally:
                raise ValueError("Wrong action counts")
            row.update(
                pair_sets=by[f.default],
                sets=1 << f.width,
                witness=witness,
                min_waiver=min((len(x["drop"]) for x in p["minimal_waivers"]), default=None),
                counts=list(by.items()),
                edges=list(edges),
            )
    return row


def summarize(rows):
    picks = [r for r in rows if "level" in r]
    pairs = [r for r in picks if r["mask"].bit_count() == 2]
    complete = [r for r in pairs if r["level"] >= 1 and r["held"]]
    return {
        "n": len(rows),
        "active": sum(r["active"] for r in rows),
        "proposals": len(picks),
        "anchor": sum(r["level"] >= 0 for r in picks),
        "ceiling": sum(r["feasible"] for r in picks),
        "complete": sum(r["level"] > 0 for r in picks),
        "supported": sum(r.get("held", False) for r in picks),
        "pairs": len(pairs),
        "labels": dict(Counter(str(r["labels"]) for r in pairs)),
        "incompatible": sum(r["incompatible"] for r in pairs),
        "incompatible_anchor": sum(r["incompatible"] and r["level"] >= 0 for r in pairs),
        "incompatible_feasible": sum(r["incompatible"] and r["feasible"] for r in pairs),
        "pair_anchor": sum(r["level"] >= 0 for r in pairs),
        "pair_ceiling": sum(r["feasible"] for r in pairs),
        "pair_complete": sum(r["level"] >= 1 for r in pairs),
        "pair_support": len(complete),
        "failure": dict(Counter(r["reason"] for r in pairs if not r["feasible"])),
        "min_force": dict(Counter(str(len(r["witness"])) for r in complete)),
        "min_drop": dict(Counter(str(r["min_waiver"]) for r in complete)),
        "pair_scope": dict(Counter(f"{r['pair_sets']}/{r['sets']}" for r in complete)),
    }


def study(root):
    groups = defaultdict(dict)
    full = []
    for source in SOURCES:
        rows = []
        labels = NAMES.get(source, ("standard",))
        for case in ps.recordings(root, source):
            record = inspect(case)
            record["source"] = source
            rows.append(record)
        groups[source]["main"] = summarize([r for r in rows if r["group"] in labels])
        for group in sorted({r["group"] for r in rows}):
            groups[source][group] = summarize([r for r in rows if r["group"] == group])
        print(source, groups[source]["main"], flush=True)
        full.extend(rows)
    return full, groups


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results"))
    p.add_argument("--out", type=Path, default=Path("runs/structure"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    rows, doc = study(args.root)
    path = args.out / "study.json"
    archive = args.out / "cases.jsonl.gz"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Changed feasibility results")
        with gzip.open(archive, "rt") as f:
            for line, r in zip(f, rows, strict=True):
                if json.loads(line) != json.loads(json.dumps(r)):
                    raise ValueError("Changed explanation")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        if archive.exists():
            raise FileExistsError(archive)
        with path.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")
        io.save_chunk(archive, rows)


if __name__ == "__main__":
    main()
