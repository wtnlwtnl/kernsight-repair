"""Frozen first alarms, two matched preparation policies, two disjoint assessment contexts."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

import deadline_study as ds
import preparation_trial as prep
from grouping_study import paired_test

from kernsight import policy_controls as pc

MODES = prep.ORDERS
SIZE = ("one", "two")


def hit_by_order(plan, fresh, target):
    result = {name: [0, 0] for name in ("current_first", "candidate_first")}
    mask = plan.rule.default
    for block in fresh:
        key = (
            "current_first" if block.order.index(0) < block.order.index(mask) else "candidate_first"
        )
        result[key][0] += int(
            block.valid[mask] and target.timely(block.elapsed[0], block.elapsed[mask])
        )
        result[key][1] += 1
    return result


def check(spec, plan, rows, guards, assess, expected):
    _, target, rank = spec
    choices = pc.proposals(rows[:3], target, rank, allow_open=False)
    if plan is None:
        if choices or expected["level"] != -1:
            raise ValueError("Missing nomination")
        return {}
    if {r.token for r in rows} & {r.token for panel in assess.values() for r in panel}:
        raise ValueError("Decision input leaked into assessment")
    fresh = rows[3:]
    direct = pc.Counts(fresh, target, plan.arms[1:])
    held = {mode: pc.Counts(panel, target, plan.arms[1:]) for mode, panel in assess.items()}
    info, fixed = ds.decision(rows, target, rank, guards, False)
    if fixed != plan or info["level"] != expected["level"] or info["cost"] != expected["cost"]:
        raise ValueError("Different decision")
    views = {}
    for mode, panel in assess.items():
        record = ds.assessment(plan, panel, guards, info["level"])
        views[mode] = {k: record[k] for k in ("held_level", "held_constant", "held", "eligible")}
    flags = {}
    for method, mapping in choices.items():
        good = bool(mapping and direct.confirms(mapping, plan.design.k, guards))
        possible = {
            v: bool(mapping and counts.confirms(mapping, 33, guards)) for v, counts in held.items()
        }
        if method in ("boundary", "fixed"):
            key = "level" if method == "boundary" else "constant"
            if good != (info[key] >= 1) or any(
                possible[v] != (views[v]["held_" + key] >= 1) for v in MODES
            ):
                raise ValueError("Policy implementation disagreement")
        flags[method] = {"issued": good, **{v: good and possible[v] for v in MODES}}
    return {
        "size": SIZE[plan.rule.default.bit_count() - 1],
        "labels": [list(t) for t in plan.rule.cases],
        "gate": plan.rule.single_gate,
        "by_order": hit_by_order(plan, fresh, target),
        "assess": views,
        "alternatives": flags,
    }


def measure(spec, doc, transcript):
    s, target, _ = spec
    guards, pending, held = transcript
    row = {**s, "invalid": sum(not g for g in guards.values())}
    for mode in MODES:
        plan, rows, _ = pending[mode]
        record = doc["verdicts"][mode]
        invalid = sum(not good for block in [*rows, *held[mode]] for good in block.valid.values())
        row["invalid"] += invalid
        row[mode] = {
            **record,
            "decision_ns": doc["elapsed"][s["decision"].index(mode)],
            "held_ns": doc["elapsed"][2 + s["held"].index(mode)],
            **check((s, target, spec[2]), plan, rows, guards, held, record),
        }
    return row


def ordering(records):
    doc = {}
    for size in SIZE:
        group = [r for r in records if r.get("size") == size]
        doc[size] = {"n": len(group)}
        for setting in ("current_first", "candidate_first"):
            counts = [r["by_order"][setting] for r in group]
            doc[size][setting] = [sum(p) for p in zip(*counts, strict=True)] if counts else [0, 0]
    return doc


def original(engine):
    rows = []
    for s, _, x in prep.et.stream(engine):
        if s["group"] != "primary" or s["sham"]:
            continue
        record = {"timely": bool(x.rank)}
        if x.fixed:
            m = x.fixed.rule.default
            record["size"] = SIZE[m.bit_count() - 1]
            record["by_order"] = hit_by_order(x.fixed, x.decision[3:], x.target)
            record["assessed"] = ds.assessment(x.fixed, x.held, x.guard, x.level)["held_level"]
        rows.append(record)
    available = json.loads((engine / "study.json").read_text())["primary"]["change"]
    if len(rows) != 455 or sum(r["timely"] for r in rows) != available["timely"]:
        raise ValueError("Changed original census")
    return {
        "proposed": ordering(rows),
        "held_anchor": sum(r.get("assessed", -1) >= 0 for r in rows),
        "held_complete": sum(r.get("assessed", -1) >= 1 for r in rows),
    }


def supported(r, assess, cut):
    level = r["level"]
    return bool(
        level >= (cut if cut is not None else 1)
        and r["assess"][assess]["held_level"] >= (cut if cut is not None else level)
    )


def period(rows, method):
    all_runs = [r[method] for r in rows]
    picks = [r for r in all_runs if r["arm"]]
    target = {
        "n": len(rows),
        "first": sum(r["decision"][0] == method for r in rows),
        "picks": len(picks),
        "labeled": sum(bool(r["labels"]) for r in picks),
        "pairs": sum(r["size"] == "two" for r in picks),
        "cost": sum(r["cost"] for r in all_runs),
        "decision_seconds": sum(r["decision_ns"] for r in all_runs) / 1e9,
        "assessment_seconds": sum(r["held_ns"] for r in all_runs) / 1e9,
        "median_ms": median(r["decision_ns"] for r in all_runs) / 1e6,
        "anchor": sum(r["level"] >= 0 for r in picks),
        "complete": sum(r["level"] >= 1 for r in picks),
        "five": sum(r["level"] >= 501 for r in picks),
        "order": ordering(picks),
    }
    for mode in MODES:
        summary = {
            key: sum(supported(r, mode, v) for r in picks)
            for key, v in (("anchor", 0), ("complete", 1), ("five", 501), ("exact", None))
        }
        summary["nonconstant"] = sum(bool(r["labels"]) and supported(r, mode, 1) for r in picks)
        summary["single_gate"] = sum(bool(r["gate"]) and supported(r, mode, 1) for r in picks)
        summary["possible"] = sum(r["assess"][mode]["held_level"] >= 1 for r in picks)
        summary["alternatives"] = {
            policy: [sum(r["alternatives"][policy][key] for r in picks) for key in ("issued", mode)]
            for policy in ("fixed", "switch", "restricted", "boundary")
        }
        target[mode] = summary
    return target


def contrast(rows, context, level=1):
    c = Counter(
        (supported(r["shared"], context, level), supported(r["separate"], context, level))
        for r in rows
    )
    return {
        "both": c[True, True],
        "neither_triggered": c[False, False],
        **paired_test(c[False, True], c[True, False]),
    }


def summarize(rows, n):
    summary = {
        "n": n,
        "active": len(rows),
        "invalid": sum(r["invalid"] for r in rows),
        "same": sum(r["shared"]["arm"] == r["separate"]["arm"] != 0 for r in rows),
        **{m: period(rows, m) for m in MODES},
        "paired": {m: contrast(rows, m) for m in MODES},
        "anchor_paired": {m: contrast(rows, m, 0) for m in MODES},
        "by_first": {
            m: contrast([r for r in rows if r["decision"][0] == m], "separate") for m in MODES
        },
    }
    for m in MODES:
        c = summary["paired"][m]
        if summary["separate"][m]["complete"] - summary["shared"][m]["complete"] != c["difference"]:
            raise ValueError("Inconsistent paired difference")
    return summary


def evaluate(out, engine, verify):
    records = [measure(*args) for args in prep.stream(out, engine)]
    answer = {"original": original(engine)}
    for sham, n in ((False, 455), (True, 91)):
        answer["sham" if sham else "changes"] = summarize(
            [r for r in records if r["sham"] == sham], n
        )
    result = out / "study.json"
    file = out / "decisions.json.gz"
    if verify:
        with gzip.open(file, "rt") as src:
            if json.load(src) != records or json.loads(result.read_text()) != answer:
                raise ValueError("Stored summaries differ")
    else:
        if file.exists() or result.exists():
            raise FileExistsError("Use --verify for an existing study")
        file.write_bytes(gzip.compress(json.dumps(records, allow_nan=False).encode(), mtime=0))
        result.write_text(json.dumps(answer, indent=2, allow_nan=False) + "\n")
    print(json.dumps(answer, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=Path("results/engine"))
    parser.add_argument("--out", type=Path, default=Path("runs/preparation"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    evaluate(args.out, args.engine, args.verify)
