"""Compare every one-status simplification against the same actual confirmation and assessment."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import imaging_trial
import physical_trial
import policy_study as ps
import structure_study as prior
from deadline_reference import Reference

from kernsight import deadlines as dd
from kernsight import pilot, questions


def table(plan, rows, guard, k):
    check = Reference(plan, rows, guard)
    return tuple(
        frozenset(a for a in check.arms if check.clean[a] and min(check.facts(a, j, 0)) >= k)
        for j in check.masks
    )


def best(proposal, cells):
    """Try constant plus all one-bit functions agreeing with the nomination at all stages."""
    size = len(cells)
    if size < 4 or size & (size - 1):
        raise ValueError("Expected a complete cube")
    available = [a for a in range(1, proposal + 1) if a & proposal == a]

    def error(index, action):
        return tuple(
            j
            for j, options in enumerate(cells)
            if (proposal if j & (1 << index) else action) not in options
        )

    candidates = [(error(i, a), i, a) for i in range(size.bit_length() - 1) for a in available]
    failures, gate, swap = min(candidates, key=lambda x: (len(x[0]), x[1], x[2]))
    return {"loss": len(failures), "unmet": list(failures), "gate": gate, "swap": swap}


def audit(source, c):
    out = {"series": source, "index": c.spec["index"], "complete": False, "supported": False}
    if not c.active:
        return out
    plan = dd.plan(c.rows[:3], c.target, c.rank)
    if plan is None:
        return out
    rule = plan.rule
    copies = [row.restrict(plan.arms) for row in c.fresh(plan.design.n)]
    chosen = [rule.lookup(j) for j in range(1 << rule.width)]
    exposed = table(plan, copies, c.guard, plan.design.k)
    if not all(a in cell for a, cell in zip(chosen, exposed, strict=True)):
        return out
    if plan.design.k * 3 <= plan.design.n * 2:
        raise ValueError("Unexpected cutoff")
    held = table(plan, c.held, c.guard, len(c.held) // 2 + 1)
    joint = tuple(left & right for left, right in zip(exposed, held, strict=True))
    out["complete"] = True
    out["supported"] = all(a in cell for a, cell in zip(chosen, joint, strict=True))
    route = questions.compile_rule(rule)
    stages = questions.essential(route)
    cost = stages.bit_count()
    exposed_best = best(rule.default, exposed)
    out.update(
        {
            "nominee": rule.default,
            "choices": chosen,
            "mask": stages,
            "depth": cost,
            "groups": len(route) - 1,
            "width": rule.width,
            "confirm": exposed_best,
        }
    )
    if (cost <= 1) != (exposed_best["loss"] == 0):
        raise ValueError("One-gate bound contradicted by actual votes")
    varying = 0
    for i in range(rule.width):
        bit = 1 << i
        if any(
            (rule.default in x) != (rule.default in exposed[j ^ bit]) for j, x in enumerate(exposed)
        ):
            varying |= bit
    if varying != stages:
        raise ValueError("Wrong relevant statuses")
    if out["supported"]:
        selected = best(rule.default, joint)
        if (cost <= 1) != (selected["loss"] == 0) or selected["loss"] < exposed_best["loss"]:
            raise ValueError("Inconsistent support comparison")
        out["joint"] = selected
    return out


def native(root, evaluate=audit):
    for spec, d in imaging_trial.stream(root / "imaging", 0):
        if spec["group"] != "mixed":
            continue
        chart, decision, held, guards, _, _ = d
        t = chart.first("combined", "contract", 1)
        active = t is not None and t >= spec["change"]
        limits = tuple(map(float, 1.5 * chart.expected[0]))
        rank = chart.rank(t) if active else ()
        case = ps.Case(spec, "mixed", active, limits, rank, decision, guards, held)
        yield evaluate(spec["mode"], case)


def actual(root, evaluate=audit):
    for rec in physical_trial.stream(root / "physical"):
        spec, d = rec["case"], rec["decision"]
        if spec["group"] != "mixed":
            continue
        groups = defaultdict(list)
        guard = dict.fromkeys(range(8), True)
        for tag, (t, order, ns, delta) in rec["log"]:
            if tag not in ("edge", "held", "required", "pilot"):
                continue
            valid = {a: not any(dx) for a, dx in zip(order, delta, strict=True)}
            if tag == "edge":
                for a in order:
                    guard[a] &= valid[a]
                continue
            times = dict(zip(order, map(tuple, ns), strict=True))
            groups[tag].append(pilot.Block(t, tuple(order), times, valid))
        case = ps.Case(
            spec,
            "mixed",
            bool(d.get("mask")),
            tuple(d.get("limits", ())),
            tuple(d.get("rank", ())),
            groups["pilot"] + groups["required"],
            guard,
            groups["held"],
        )
        out = evaluate("required", case)
        if d.get("mask"):
            before = d["reports"]["required"]["level"] >= 1
            after = before and rec["held"]["required"] >= 1
            if out["complete"] != before or out["supported"] != after:
                raise ValueError("Wrong physical roster")
        yield out


def roster(root, evaluate=audit):
    for source in prior.SOURCES:
        labels = prior.NAMES.get(source, ("standard",))
        for c in ps.recordings(root, source):
            if c.group in labels:
                yield evaluate(source, c)
    yield from native(root, evaluate)
    yield from actual(root, evaluate)


def summarize(records):
    complete = [r for r in records if r["complete"]]
    held = [r for r in complete if r["supported"]]
    result = {"n": len(records), "complete": len(complete), "supported": len(held)}
    for key, rows in (("confirm", complete), ("joint", held)):
        result[key] = {
            "individual": dict(Counter(str(r["depth"]) for r in rows)),
            "grouped": dict(Counter(str(r["groups"]) for r in rows)),
            "require_more": sum(r[key]["loss"] > 0 for r in rows),
            "loss": sum(r[key]["loss"] for r in rows),
            "denominator": sum(len(r["choices"]) for r in rows),
            "affected": {str(r["index"]): r[key]["loss"] for r in rows if r[key]["loss"]},
        }
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/questions"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    dst = args.out / "cases.jsonl.gz"
    tab = args.out / "study.json"
    grouped = defaultdict(list)
    items = []
    for row in roster(args.root):
        grouped[row["series"]].append(row)
        items.append(json.dumps(row, separators=(",", ":"), sort_keys=True) + "\n")
    counts = json.loads((args.root / "structure/study.json").read_text())
    result = {name: summarize(cases) for name, cases in grouped.items()}
    for name, r in result.items():
        if name in prior.SOURCES:
            if any(r[k] != counts[name]["main"][k] for k in ("n", "complete", "supported")):
                raise ValueError("Structure denominator changed")
        elif r["n"] != 120:
            raise ValueError("Wrong image count")
        print(name, r["n"], r["complete"], r["supported"], r["joint"], flush=True)
    raw = "".join(items).encode()
    if args.verify:
        if json.loads(tab.read_text()) != result or gzip.decompress(dst.read_bytes()) != raw:
            raise ValueError("Gate comparison changed")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with dst.open("xb") as f:
            f.write(gzip.compress(raw, mtime=0))
        with tab.open("x") as f:
            json.dump(result, f, sort_keys=True, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
