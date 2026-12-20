"""Recount first alarms and content-preserving speed repairs of the AMTrace update job."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import self_trial as trial

from kernsight import component_rules as rules
from kernsight import deadlines, jobs, minimal, monitor, pilot


def batch(spec, by, clock):
    return pilot.Block(
        spec["token"],
        tuple(spec["arms"]),
        {a: tuple(r[clock]) for a, r in by.items()},
        {a: trial.ok(r) and trial.same(by[0], r) for a, r in by.items()},
    )


def votes(blocks, limits):
    rows = [
        rules.Row(r.token, {a: t if r.valid[a] else None for a, t in r.elapsed.items()})
        for r in blocks
    ]
    t = {a: rules.votes(rows, limits, a) for a in blocks[0].order if a}
    return {
        str(a): {
            "valid": v.valid,
            "hits": [len(v.hit_rows(j)) for j in range(8)],
            "minimal": [min(rules.obligations(t, a, j)) for j in range(8)],
        }
        for a, v in t.items()
    }


def evaluate(plan, rows, k):
    guard = dict.fromkeys(plan.arms, True)
    panel = deadlines.Panel(plan, rows, guard)
    direct = votes([row.restrict(plan.arms) for row in rows], plan.limits)
    report = {
        "anchor": panel.anchor(k),
        "fixed": panel.complete(k, constant=True),
        "rule": panel.complete(k),
        "k": k,
        "n": len(rows),
        "votes": direct,
    }
    for key in ("fixed", "rule"):
        arms = [plan.rule.default if key == "fixed" else plan.rule.lookup(j) for j in range(8)]
        explicit = [
            direct[str(a)]["valid"] and direct[str(a)]["minimal"][j] >= k
            for j, a in enumerate(arms)
        ]
        if report[key] != all(explicit) or report["anchor"] != explicit[7]:
            raise ValueError("Compressed check and direct enumeration disagree")
    return report


def decision(trace, panels):
    """No installed bit mask or assessment observations influence the choice."""
    st = monitor.Stream.from_records(trace)
    t = st.first("combined", "contract", 1)
    limits = tuple((1.5 * st.expected[0]).tolist())
    event = {
        "at": t,
        "limits": list(limits),
        "status": "silent" if t is None else ("early" if t < trial.CHANGE else "after"),
        "cost": 0,
    }
    if event["status"] != "after":
        return event
    order = st.rank(t)
    plan = deadlines.plan(panels["pilot"], minimal.Target(limits, tuple(order[:2])), order)
    event.update(rank=list(order), cost=21)
    if plan is None:
        return event
    data = panels["confirm"][: plan.design.n]
    verdict = evaluate(plan, data, plan.design.k)
    event.update(
        cost=plan.cost,
        proposal=plan.rule.default,
        policy=[plan.rule.lookup(j) for j in range(8)],
        confirmation=verdict,
    )
    return event


def one(state, observations, clock):
    trace = []
    panels = defaultdict(list)
    errors = 0
    for spec, by in observations:
        if spec["phase"] in ("previous", "installed"):
            if not trial.ok(by[0]):
                return {"status": "invalid", "at": None}
            trace.append(jobs.Observation(tuple(by[0][clock]), (1, 1, 1)))
        else:
            if not trial.ok(by[0]):
                return {"status": "invalid", "at": None}
            v = batch(spec, by, clock)
            panels[spec["phase"]].append(v)
            errors += sum(not ok for ok in v.valid.values())
    if len(trace) != trial.CHANGE + 12 or any(
        len(panels[p]) != trial.LENGTHS[p] for p in ("pilot", "confirm", "assess")
    ):
        raise ValueError("Incomplete period")
    record = decision(trace, panels)
    limits = tuple(record["limits"])
    held = panels["assess"]
    record.update(
        output_disagreements=errors,
        assessment=votes(held, limits),
        median_job_ms={str(a): median(sum(row.elapsed[a]) for row in held) / 1e6 for a in range(8)},
        median_stages_ms={
            str(a): [median(row.elapsed[a][j] for row in held) / 1e6 for j in range(3)]
            for a in range(8)
        },
    )
    if "rank" in record and state:
        rank = record["rank"]
        record["top_in_changed"] = bool(state & (1 << rank[0]))
        record["recalled"] = sum(bool(state & (1 << r)) for r in rank[: state.bit_count()])
    if "proposal" in record:
        a = record["proposal"]
        record["inert"] = a & ~state
        record["exact"] = a == state
        confirm = record["confirmation"]
        ready = record["assessment"]
        for k in ("anchor", "fixed", "rule"):
            masks = [7] if k == "anchor" else range(8)
            record.setdefault("supported", {})[k] = confirm[k] and all(
                ready[str(edit)]["valid"] and ready[str(edit)]["minimal"][j] >= 11
                for j in masks
                for edit in [record["policy"][j] if k == "rule" else a]
            )
    return record


def summarize(rows):
    cases = [r for state, r in rows.items() if state != "0"]
    return {
        "status": dict(Counter(r["status"] for r in cases)),
        "top_changed": sum(r.get("top_in_changed", False) for r in cases),
        "recalled": sum(r.get("recalled", 0) for r in cases),
        "ranked_changed": sum(
            int(s).bit_count() for s, r in rows.items() if s != "0" and "rank" in r
        ),
        "nominated": sum("proposal" in r for r in cases),
        "issued": {
            k: sum(r.get("confirmation", {}).get(k, False) for r in cases)
            for k in ("anchor", "rule", "fixed")
        },
        "supported": {
            k: sum(r.get("supported", {}).get(k, False) for r in cases)
            for k in ("anchor", "rule", "fixed")
        },
        "sham": rows["0"]["status"],
    }


def study(root, out):
    data = defaultdict(list)
    runs = 0
    bad = 0
    skipped = Counter()
    disagree = 0
    weights = set()
    elapsed = Counter()
    for spec, by in trial.read(out, trial.inventory(root)):
        data[spec["transition"]].append((spec, by))
        weights.add(by[0]["weights"])
        for r in by.values():
            runs += 1
            bad += not trial.ok(r)
            disagree += not trial.same(by[0], r)
            for k, v in r["status"].items():
                skipped[k] += v.get("skipped", 0)
            for key in ("wall", "cpu"):
                elapsed[key] += sum(r[key])
    if set(data) != set(range(8)):
        raise ValueError("Wrong transition set")
    result = {
        "jobs": runs,
        "mismatches": disagree,
        "invalid": bad,
        "skipped": dict(skipped),
        "distinct_weight_sets": len(weights),
        "time_ns": dict(elapsed),
    }
    for clock in ("wall", "cpu"):
        cases = {str(s): one(s, entries, clock) for s, entries in data.items()}
        result[clock] = {"summary": summarize(cases), "cases": cases}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/self"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = study(args.root, args.out)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != result:
            raise ValueError("Different decision on the same alerts")
    else:
        path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    for clock in ("wall", "cpu"):
        print(clock, result[clock]["summary"])


if __name__ == "__main__":
    main()
