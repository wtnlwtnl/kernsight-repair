"""Evaluate all 32,768 answers on the recorded four-version Polars suite."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import statistics as st
import time
from collections import Counter
from pathlib import Path

import numpy as np
import suite_trial as trial

from kernsight import assignment_table as ref
from kernsight import deadline_trial as sparse
from kernsight import deadlines as dd
from kernsight import minimal

WIDTH = len(trial.data.TASKS)
FAMILY = (0, 1, 2, 3)
ALTERNATIVES = ("fixed", "switch", "independent", "sites", "enumerate", "boundary")


def rank(chart, t):
    expected = chart.expected[t - 1 : t + 1]
    times = chart.times[t - 1 : t + 1]
    total = times.sum(axis=1)
    need = np.maximum(0.2 * total, total - 1.5 * expected.sum(axis=1))
    signed = ((times - expected) / need[:, None]).min(axis=0)
    scores = [sum(float(s) for j, s in enumerate(signed) if site >> j & 1) for site in trial.SITES]
    return tuple(sorted((0, 1), key=lambda b: -scores[b]))


def mapping(pilot, target, order):
    plan = dd.plan(pilot, target, order)
    direct = ref.full(pilot, target.limits, FAMILY, dict.fromkeys(FAMILY, True))
    if plan is None:
        if direct.eligible(2)[:, -1].any():
            raise ValueError("Unrecognized initial proposal")
        return None, {}
    if plan.design.k != 12 or plan.design.n != 16:
        raise ValueError("Unexpected confirmation horizon")
    labels = plan.rule.cases
    maps = ref.assignments(direct, order, trial.SITES, plan.rule.default, labels)
    if plan.rule.default == 3:
        # Recover all maximal pilot masks by enumerating the pilot alone.
        accepted = direct.eligible(2)[1:3].any(0)
        maximal = accepted.copy()
        for b in range(WIDTH):
            grid = maximal.reshape(-1, 2, 1 << b)
            grid[:, 0, :] &= ~accepted.reshape(-1, 2, 1 << b)[:, 1, :]
        if sorted([m for m, _ in labels]) != np.flatnonzero(maximal).tolist():
            raise ValueError("Pilot region incomplete")
        priority = {1 << j: i for i, j in enumerate(order)}
        if [a for _, a in labels] != [
            min((a for a in (1, 2) if direct.eligible(2)[a, m]), key=priority.get)
            for m, _ in labels
        ]:
            raise ValueError("Pilot tie breaking changed")
        if not np.array_equal(maps["boundary"] != 3, accepted):
            raise ValueError("Pilot mapping is not exact")
    return plan, maps


def verify_radius(plan, rows, guards, k, maps, direct):
    panel = dd.Panel(plan, rows, guards)
    levels = {}
    for name in ("boundary", "fixed"):
        level = panel.level(k, constant=(name == "fixed"))
        at = direct.accepted(maps[name], k)
        if (level >= 0) != bool(at[-1]) or (level >= 1) != bool(at.all()):
            raise ValueError("Direct check disagrees at original numbers")
        if level >= 1:
            for r, desired in ((level - 1, True), (level, False)):
                if r > 2000:
                    continue
                v = ref.full(rows, plan.limits, plan.arms, guards, r)
                if v.accepted(maps[name], k).all() != desired:
                    raise ValueError("Direct radius check did not agree")
        levels[name] = level
    return levels


def cost(plan, rows, guard, level):
    ans = []
    for anchor in (True, False):
        check = sparse.Trial(plan, anchor_only=anchor)
        for row in rows:
            if not check.needed:
                break
            check.add(row.restrict(check.needed))
        report = check.result(guard)
        if report.level != (min(0, level) if anchor else level):
            raise ValueError("Sparse decision differs")
        ans.append(report.cost)
    if not 0 <= ans[1] - ans[0] <= (8 if plan.rule.default == 3 else 0):
        raise ValueError("Cost difference outside budget")
    return ans


def benchmark(plan, rows, guards):
    def compact():
        return dd.Panel(plan, rows, guards).complete(12)

    def expanded():
        table = ref.full(rows, plan.limits, plan.arms, guards)
        keys = ref.expand(plan.rule.default, plan.rule.cases, WIDTH)
        return table.accepted(keys, 12).all()

    wanted = compact()
    if expanded() != wanted:
        raise ValueError("Optimized and explicit check disagree")
    times = {"compact": [], "expanded": []}
    for i in range(7):
        for fn in (compact, expanded) if i % 2 == 0 else (expanded, compact):
            t0 = time.perf_counter_ns()
            ok = fn()
            times[fn.__name__].append(time.perf_counter_ns() - t0)
            if ok != wanted:
                raise ValueError("Verdict changed during measurement")
    return times


def review(order, limits, decision, held, checks, audit, timer=None):
    plan, maps = mapping(decision[:3], minimal.Target(limits, order), order)
    result = {"rank": list(order), "mask": 0, "cost": 12, "sparse": [12, 12]}
    if not plan:
        return result
    rows = decision[3:]
    d = ref.full(rows, limits, plan.arms, checks)
    level = verify_radius(plan, rows, checks, 12, maps, d)
    dense = plan.confirm(rows, checks)
    if dense.level != level["boundary"]:
        raise ValueError("Full schedule disagreement")
    small = cost(plan, rows, checks, dense.level)
    if timer is not None:
        timer.update(benchmark(plan, rows, checks))
    validation = verify_radius(plan, held, checks, 33, maps, audit)
    comparisons = {}
    for key, m in maps.items():
        ok = d.accepted(m, 12)
        support = audit.accepted(m, 33)
        comparisons[key] = {
            "different": int(np.count_nonzero(m != maps["boundary"])),
            "assigned": int(np.count_nonzero(m)),
            "nominal": int(ok.sum()),
            "held": int(support.sum()),
            "simple": int(np.count_nonzero((m != plan.rule.default) & support)),
            "returned": bool(ok.all()),
            "supported": bool(ok.all() and support.all()),
        }
    return {
        **result,
        "mask": plan.rule.default,
        "labels": [list(t) for t in plan.rule.cases],
        "single_gate": plan.rule.single_gate,
        "anchor": dense.level >= 0,
        "anchor_supported": dense.level >= 0 and validation["boundary"] >= 0,
        "level": level,
        "held_level": validation,
        "cost": dense.cost,
        "sparse": small,
        "maps": comparisons,
    }


def examine(s, transcript, timer=None):
    chart, decision, held, checks, invalid = transcript
    t = chart.first("combined", "contract", 1)
    valid = t is not None and t >= s["change"]
    limits = tuple(map(float, 1.5 * chart.expected[0]))
    audit = ref.full(held, limits, FAMILY, checks)
    ok = audit.eligible(33)
    marked_rank = rank(chart, s["change"] + 1)
    marked = review(marked_rank, limits, decision, held, checks, audit, timer)
    regular = {}
    if valid:
        order = rank(chart, t)
        regular = (
            marked if order == marked_rank else review(order, limits, decision, held, checks, audit)
        )
    return {
        **s,
        "invalid": invalid,
        "timely": valid,
        "early": t is not None and t < s["change"],
        "alarm": t,
        "possible": bool(ok.any(0).all()),
        "available": int(ok.any(0).sum()),
        "constant_possible": bool(ok.all(1).any()),
        "simple_available": int(ok[1:3].any(0).sum()),
        "possible_anchor": bool(ok[:, -1].any()),
        "possible_pair": bool(ok[3, -1]),
        "regular": regular,
        "marked": marked,
    }


def verdicts(records):
    picks = [r for r in records if r["mask"]]
    a = {
        "tested": len(records),
        "picks": len(picks),
        "pairs": sum(r["mask"] == 3 for r in picks),
        "anchor": sum(r["anchor"] for r in picks),
        "anchor_supported": sum(r["anchor_supported"] for r in picks),
        "full": sum(r["cost"] for r in records),
        "sparse": [sum(r["sparse"][i] for r in records) for i in range(2)],
    }
    a["methods"] = {}
    for m in ALTERNATIVES:
        data = [r["maps"][m] for r in picks]
        baseline = [r["maps"]["boundary"]["supported"] for r in picks]
        a["methods"][m] = {
            "different": sum(bool(x["different"]) for x in data),
            "issued": sum(x["returned"] for x in data),
            "supported": sum(x["supported"] for x in data),
            "gain": sum(b and not x["supported"] for b, x in zip(baseline, data, strict=True)),
            "loss": sum(x["supported"] and not b for b, x in zip(baseline, data, strict=True)),
        }
        if m in ("fixed", "boundary"):
            a["methods"][m].update(
                {
                    "five": sum(r["level"][m] >= 501 for r in picks),
                    "five_supported": sum(
                        min(r["level"][m], r["held_level"][m]) >= 501 for r in picks
                    ),
                    "exact": sum(1 <= r["level"][m] <= r["held_level"][m] for r in picks),
                }
            )
    useful = [r for r in picks if r["maps"]["boundary"]["supported"] and r["labels"]]
    a["simpler"] = [r["maps"]["boundary"]["simple"] for r in useful]
    a["one_switch"] = sum(bool(r["single_gate"]) for r in useful)
    a["label_counts"] = dict(Counter(str(len(r["labels"])) for r in picks))
    return a


def summarize(records):
    return {
        "n": len(records),
        **{
            k: sum(r[k] for r in records)
            for k in (
                "early",
                "timely",
                "possible_anchor",
                "possible_pair",
                "possible",
                "constant_possible",
                "invalid",
            )
        },
        "regular": verdicts([r["regular"] for r in records if r["timely"]]),
        "marked": verdicts([r["marked"] for r in records]),
    }


def describe_times(times, rows):
    expected = [r["index"] for r in rows if r["marked"]["mask"]]
    if expected != [t["index"] for t in times]:
        raise ValueError("Timing cohort does not match the marked pilot proposals")
    medians = {}
    for kind in ("compact", "expanded"):
        if not all(
            len(t[kind]) == 7 and all(type(v) is int and v > 0 for v in t[kind]) for t in times
        ):
            raise ValueError("Missing benchmark repetitions")
        medians[kind] = [st.median(t[kind]) for t in times]
    return {
        "proposals": len(times),
        "median_ns": {k: st.median(v) if v else None for k, v in medians.items()},
    }


def evaluate(out, verify):
    times = []
    rows = []
    if not verify and len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Time the compact and explicit versions on one CPU")
    for spec, data in trial.stream(out):
        item = {}
        rows.append(examine(spec, data, None if verify else item))
        if item:
            times.append({"index": spec["index"], **item})
    summary = {
        cell + ("_sham" if sham else ""): summarize(
            [r for r in rows if r["cell"] == cell and r["sham"] == sham]
        )
        for cell in trial.CHANGES
        for sham in (False, True)
    }
    log = out / "check_times.json"
    archive = out / "decisions.json.gz"
    result = out / "study.json"
    if verify:
        times = json.loads(log.read_text())
    summary["performance"] = describe_times(times, rows)
    if verify:
        with gzip.open(archive, "rt") as f:
            if json.load(f) != rows or json.loads(result.read_text()) != summary:
                raise ValueError("Study results changed")
    else:
        if any(p.exists() for p in (log, archive, result)):
            raise FileExistsError("Do not replace archived analyses")
        log.write_text(json.dumps(times, indent=2) + "\n")
        archive.write_bytes(gzip.compress(json.dumps(rows, allow_nan=False).encode(), mtime=0))
        result.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/suite"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    evaluate(args.out, args.verify)
