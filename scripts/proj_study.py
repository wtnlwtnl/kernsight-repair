"""Reconstruct a PROJ decision and compare it with every subpatch on separate launches."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

import deadline_study as ds
import proj_trial as trial

from kernsight import policy_controls as pc
from kernsight.pilot import family

ALL = (1 << len(trial.NAMES)) - 1


def evaluate_decision(data, checks):
    series, t, target, rank, pilot, plan, confirmation, held, _ = data
    record, fixed = ds.decision([*pilot, *confirmation], target, rank, checks, False)
    if fixed != plan:
        raise ValueError("Nominee changed")
    timely = t is not None and t >= trial.CHANGE
    info = {
        "timely": timely,
        "alarm": t,
        "first_aggregate": series.first("aggregate", "contract", 1),
        "reference_ms": series.expected[0].tolist(),
        "limits_ms": list(target.limits),
        "rank": list(rank),
        "pilot_votes": {
            str(a): [
                sum(parts)
                for parts in zip(*(r.witness(a, target, "separate") for r in pilot), strict=True)
            ]
            for a in family(rank)
        },
        **record,
    }
    if not plan:
        return info
    if len(confirmation) != plan.design.n or len(held) != 20:
        raise ValueError("Missing launches")
    assessment = ds.assessment(plan, held, checks, record["level"])
    d = pc.Counts(confirmation, target, plan.arms[1:])
    h = pc.Counts(held, target, plan.arms[1:])

    # Report the observed success count separately from the critical value.
    def nominee(rows, counts):
        a = plan.rule.default
        return {
            "n": len(rows),
            "job_hits": counts.table[a].hits[0],
            "all_hits": counts.table[a].hits[ALL],
            "ms": median(sum(r.elapsed[a]) for r in rows),
            "over_limit": [
                sum(r.elapsed[a][j] > b for r in rows) for j, b in enumerate(target.limits)
            ],
        }

    methods = {}
    for name, mapping in pc.proposals(pilot, target, rank, allow_open=False).items():
        issued = bool(mapping and d.confirms(mapping, plan.design.k, checks))
        supports = bool(mapping and h.confirms(mapping, 11, checks))
        methods[name] = {
            "issued": issued,
            "supported": issued and supports,
            "held": supports,
            "mapping": list(mapping),
        }
    for m, k in (("boundary", "level"), ("fixed", "constant")):
        if methods[m]["issued"] != (record[k] >= 1) or methods[m]["held"] != (
            assessment["held_" + k] >= 1
        ):
            raise ValueError("Explicit method disagrees with compressed method")
    return {
        **info,
        **assessment,
        "methods": methods,
        "confirmation_nominee": nominee(confirmation, d),
        "assessment_nominee": nominee(held, h),
        "exact_supported": record["level"] >= 1 and assessment["held_level"] >= record["level"],
        "pipeline_supported": timely and methods["boundary"]["supported"],
    }


def panels(data, guards):
    _, _, target, rank, _, _, _, held, _ = data
    order = family(rank)
    panel = pc.Counts(held, target, list(range(1, 16)))
    results = []
    for action in range(16):
        draws = [row.elapsed[action] for row in held]
        successes = sum(row.valid[action] for row in held)
        hits = panel.table[action].hits if action else [0] * (ALL + 1)
        table = [
            j for j in range(ALL + 1) if action and guards[action] and panel.passes(action, j, 11)
        ]
        for j in range(ALL + 1):
            count = sum(
                row.valid[action]
                and target.timely(row.elapsed[0], row.elapsed[action], total_only=True)
                and all(
                    x <= b
                    for i, (x, b) in enumerate(zip(row.elapsed[action], target.limits, strict=True))
                    if j >> i & 1
                )
                for row in held
            )
            if count != hits[j]:
                raise ValueError("Subpatch vote mismatch")
        results.append(
            {
                "mask": action,
                "shortlisted": action in order,
                "valid": successes,
                "guard": guards[action],
                "ms": median(map(sum, draws)),
                "by_group_ms": [median(z) for z in zip(*draws, strict=True)],
                "rank_ratio": median(sum(r.elapsed[action]) / sum(r.elapsed[0]) for r in held),
                "job_hits": hits[0],
                "all_hits": hits[ALL],
                "counts": list(hits),
                "minimal_at": table,
            }
        )
    return results


def alternatives(panels):
    def which(mask):
        return [r["mask"] for r in panels if mask in r["minimal_at"]]

    return {
        "job": which(0),
        "anchor": which(ALL),
        "omitted_at_anchor": [
            r["mask"] for r in panels if not r["shortlisted"] and ALL in r["minimal_at"]
        ],
        "decidable": sum(bool(which(mask)) for mask in range(ALL + 1)),
    }


def release_stats(other, log):
    totals = {}
    for v in trial.rt.build.ENGINES:
        samples = [{a: (sum(times), ok) for w, a, times, ok in block if w == v} for block in other]
        ratios = [r[15][0] / r[0][0] for r in samples]
        summary = {"paired_ratio": median(ratios)}
        for a in (0, 15):
            selected = [d for d in log if d["spec"][0] == "release" and d["spec"][2:] == [v, a]]
            if len(selected) != len(samples) or len(selected) != 5:
                raise ValueError("Incomplete release comparison")
            summary[str(a)] = {
                "valid": sum(block[a][1] for block in samples),
                "ms": median(block[a][0] for block in samples),
                "wall_ms": median(r["wall_ns"] / 1e6 for r in selected),
            }
        totals[v] = summary
    return totals


def summarize(guard, roster, log, data):
    checks = trial.rt.guard(guard, trial.NEW)
    decision = evaluate_decision(data, checks)
    table = panels(data, checks)
    phases = {}
    for phase in dict.fromkeys(row["spec"][0] for row in log):
        selected = [r for r in log if r["spec"][0] == phase]
        phases[phase] = {
            "n": len(selected),
            "seconds": sum(r["wall_ns"] for r in selected) / 1e9,
            "invalid": sum(not trial.valid(r, log[0]["signature"]) for r in selected),
        }
    if phases["pilot"]["n"] + phases.get("confirmation", {}).get("n", 0) != decision["cost"]:
        raise ValueError("Different execution count")
    losses, order = trial.rt.ordering(guard)
    monitor = [r for r in log if r["spec"][0] == "monitor"]
    return {
        "launches": len(log),
        "phases": phases,
        "names": list(trial.NAMES),
        "suite_counts": dict(Counter(t[0] for t in roster)),
        "test_statuses": dict(Counter(t[3] for t in roster)),
        "residual": losses,
        "probe_rank": list(order),
        "phases_wall_check": {
            "old_ms": median(r["wall_ns"] / 1e6 for r in monitor[: trial.CHANGE]),
            "new_ms": median(r["wall_ns"] / 1e6 for r in monitor[trial.CHANGE :]),
            "old_sum": median(sum(trial.stages(r)) for r in monitor[: trial.CHANGE]),
            "new_sum": median(sum(trial.stages(r)) for r in monitor[trial.CHANGE :]),
        },
        "decision": decision,
        "held": table,
        "alternatives": alternatives(table),
        "releases": release_stats(data[-1], log),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/proj"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    record = summarize(*trial.read(args.out))
    path = args.out / "study.json"
    if args.verify:
        if record != json.loads(path.read_text()):
            raise ValueError("PROJ study changed")
    else:
        with path.open("x") as fp:
            json.dump(record, fp, indent=2, allow_nan=False)
            fp.write("\n")
    print(json.dumps({k: v for k, v in record.items() if k != "held"}, indent=2))
