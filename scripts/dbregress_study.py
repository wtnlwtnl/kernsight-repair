"""Offline reconstruction of the alarm, observed output agreements, and rollback size."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

import dbregress_data as data
import dbregress_trial as trial

from kernsight import component_rules as rules
from kernsight import jobs, monitor
from kernsight import necessity as ns

KEYS = ("job", *data.STAGES)
MASK = 3


def duration(ref, row):
    if not row["valid"] or any(trial.output(row[k]) != trial.output(ref[k]) for k in data.STAGES):
        return None
    return tuple(row[k]["time"] for k in data.STAGES)


def aggregate(r):
    return (sum(r), *r)


def clocks(ref, samples):
    history = []
    for case in samples:
        d = duration(ref, case)
        if d is None:
            return None
        history.append(jobs.Observation(d, (1, 1)))
    return monitor.Stream.from_records(history)


def alarm(trace):
    t = trace.first("combined", "contract", 1)
    fired = (
        []
        if t is None
        else [
            k for k, x in zip(KEYS, trace.charts["contract"][t - jobs.WARM], strict=True) if x > 1
        ]
    )
    return {
        "index": t,
        "trigger": fired,
        "job_only": trace.first("aggregate", "contract", 1),
        "status": "silent" if t is None else ("early" if t < trial.CHANGE else "timely"),
    }


def summary(ref, batches, role, limits):
    paired = []
    for b in batches.values():
        control = duration(ref, b["candidate"])
        t = duration(ref, b[role])
        if control is not None and t is not None:
            paired.append((control, t))
    if not paired:
        return {"pairs": 0}
    counts = [
        sum(
            5 * sum(t) < 4 * sum(control)
            and sum(t) <= sum(limits)
            and all(t[j] <= limits[j] for j in range(2) if m & (1 << j))
            for control, t in paired
        )
        for m in range(4)
    ]
    return {
        "pairs": len(paired),
        "hits": counts,
        "median_ns": [median(aggregate(t)[j] for _, t in paired) for j in range(3)],
        "median_vs_installed": [
            median(aggregate(t)[j] / aggregate(c)[j] for c, t in paired) for j in range(3)
        ],
        "installed_vs_arm": [
            median(aggregate(c)[j] / aggregate(t)[j] for c, t in paired) for j in range(3)
        ],
    }


def samples(ref, blocks, offset, count):
    rows = []
    for i, b in blocks.items():
        rec = {j: duration(ref, b[str(j) if j else "candidate"]) for j in range(1 << count)}
        if rec[0] is None:
            return None
        rows.append(rules.Row(offset + i, rec))
    return rows


def evaluate(plan, rows, cut, guard):
    """Cross-check compressed and explicit decisions on all four deadline choices."""
    f = plan.policy
    table = {a: rules.votes(rows, plan.limits, a) for a in plan.edits}
    outcomes = {}
    for name, policy in [("rule", f), ("fixed", ns.Policy(f.width, f.default, ()))]:
        selected = [policy.choose(m) for m in range(4)]
        evidence = [list(rules.obligations(table, a, m)) for m, a in enumerate(selected)]
        direct = [
            table[a].valid and guard[a] and min(nums) >= cut
            for a, nums in zip(selected, evidence, strict=True)
        ]
        hit = ns.violation(policy, table, cut, cut, guard)
        if (hit is None) != all(direct):
            raise ValueError("Incomplete mask test")
        outcomes[name] = {
            "edits": selected,
            "votes": evidence,
            "passed": direct,
            "all": all(direct),
            "shortfall": None if hit is None else list(hit),
        }
    if outcomes["rule"]["passed"][MASK] != outcomes["fixed"]["passed"][MASK]:
        raise ValueError("No shared anchor")
    return {"n": len(rows), "cut": cut, "anchor": outcomes["rule"]["passed"][MASK], **outcomes}


def one(spec, build, phases):
    pre = phases["preflight"][0]
    ref = pre["candidate"]
    count = len(build["groups"])
    events = Counter(
        d[k]["status"]
        for p in phases.values()
        for b in p.values()
        for d in b.values()
        for k in data.STAGES
    )
    base = {
        "name": spec["name"],
        "groups": count,
        "source_units": len(spec["units"]),
        "calls": dict(events),
        "eligible": {a: r["valid"] for a, r in pre.items()},
        "status": "ineligible",
        "issued": False,
        "supported": False,
        "partial": False,
        "complete": False,
        "constant": False,
        "varying": False,
    }
    if not ref["valid"] or not pre["base"]["valid"]:
        return base
    baseline = [r["base"] for r in phases["reference"].values()]
    control = clocks(ref, baseline + [r["base"] for r in phases["monitor"].values()])
    stream = clocks(ref, baseline + [r["candidate"] for r in phases["monitor"].values()])
    if control is None or stream is None:
        return base
    flicker = alarm(stream)
    limits = tuple(map(float, stream.expected[0] * 1.5))
    base.update(
        {
            "alarm": flicker,
            "status": flicker["status"],
            "unchanged": alarm(control),
            "limits": list(limits),
            "assessment": {a: summary(ref, phases["assess"], a, limits) for a in build["versions"]},
        }
    )
    if count == 0 or flicker["status"] != "timely":
        return base
    screen = samples(ref, phases["pilot"], 0, count)
    if screen is None:
        return base
    order = list(range(count))
    proposal = rules.plan(screen, limits, order)
    table = {s: rules.votes(screen, limits, s) for s in range(1, 1 << count)}
    base["pilot"] = {str(a): list(rules.obligations(table, a, MASK)) for a in table}
    if proposal is None:
        return base
    choice = proposal.policy
    which = [j for i, unit in enumerate(build["groups"]) if choice.default >> i & 1 for j in unit]
    base.update(
        {
            "nominee": choice.default,
            "units": which,
            "cost": proposal.cost,
            "policy": [choice.choose(j) for j in range(4)],
        }
    )
    fresh = {i: phases["confirm"][i] for i in range(proposal.horizon.n)}
    confirm = samples(ref, fresh, 3, count)
    if confirm is None:
        return base
    guard = {a: pre[str(a)]["valid"] for a in proposal.edits}
    verdict = proposal.confirm(confirm, guard)
    base["confirmation"] = evaluate(proposal, confirm, proposal.horizon.k, guard)
    if (verdict.anchor_error is None) != base["confirmation"]["anchor"] or (
        verdict.rule_error is None
    ) != base["confirmation"]["rule"]["all"]:
        raise ValueError("Decision mismatch")
    base["issued"] = verdict.anchor_error is None
    held = samples(ref, phases["assess"], 29, count)
    if held is None:
        return base
    base["held"] = evaluate(proposal, held, 11, guard)
    base["supported"] = base["issued"] and base["held"]["anchor"]
    base["partial"] = base["supported"] and choice.default.bit_count() < count
    for name, column in [("rule", "complete"), ("fixed", "constant")]:
        base[column] = base["confirmation"][name]["all"] and base["held"][name]["all"]
    base["varying"] = base["complete"] and bool(choice.labels)
    return base


def tally(rows):
    metrics = {
        k: sum(r[k] for r in rows)
        for k in ("issued", "supported", "partial", "complete", "constant", "varying")
    }
    return {
        "n": len(rows),
        "multiple": sum(r["groups"] >= 2 for r in rows),
        "units": dict(Counter(str(r["source_units"]) for r in rows)),
        "groups": dict(Counter(str(r["groups"]) for r in rows)),
        "alarm": dict(Counter(r["status"] for r in rows)),
        "unchanged": sum(r["unchanged"]["index"] is not None for r in rows if "unchanged" in r),
        "proposed": sum("nominee" in r for r in rows),
        "launches": dict(sum((Counter(r["calls"]) for r in rows), Counter())),
        **metrics,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    cases = [one(*row) for row in trial.read_archived(args.out)]
    results = {"totals": tally(cases), "cases": cases}
    dest = args.out / "study.json"
    if args.verify:
        if json.loads(dest.read_text()) != results:
            raise ValueError("New decision on identical measurements")
    else:
        data.save(dest, results)
    print(json.dumps(results["totals"]))


if __name__ == "__main__":
    main()
