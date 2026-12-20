"""Compare saved upstream setup-only results across every subset of the two forward edits."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

import chainer_trial as trial
import deadline_study as ds

from kernsight import policy_controls as pc

NAMES = ("Installed", "D", "E", "DE")


def guards(ready, index):
    base = json.loads((index / "study.json").read_text())
    if base["edits"]["early"] != ready["machine"]["overlays"]:
        raise ValueError("A behavioral test of another framework cannot serve as a guard")
    checks = base["panels"]["early"]
    return {a: checks["roles"][str(a)]["compatible"] for a in trial.ARMS}, sum(
        checks["stable"].values()
    )


def summarize(rows, data, flags):
    chart, t, target, pilot, plan, fresh, held = data
    wall = {}
    for r in rows:
        phase, i, _, arm = r["spec"]
        wall[phase, i, arm] = r["result"]["ns"][2]
    times = [r["result"] for r in rows if r["spec"][0] == "monitor"]
    timely = t is not None and t >= trial.CHANGE
    recorded, same = ds.decision([*pilot, *fresh], target, trial.RANK, flags, False)
    if same != plan:
        raise ValueError("Changed proposal")
    baseline = times[:16]
    summary = {
        "launches": len(rows),
        "phases": dict(Counter(r["spec"][0] for r in rows)),
        "n": baseline[0]["n"],
        "distinct": baseline[0]["distinct"],
        "steps": baseline[0]["steps"],
        "previous_fixture_sets": len({v["names"] for v in times[: trial.CHANGE]}),
        "installed_fixture_sets": len({r["result"]["names"] for r in rows if r["spec"][-1] == 0}),
        "peak_kib": max(r["result"]["peak_kib"] for r in rows),
        "elapsed_s": sum(r["result"]["elapsed"] for r in rows) * 1e-9,
        "alarm": t,
        "timely": timely,
        "reference_s": (chart.expected[0] / 1e9).tolist(),
        "reference_wall_s": median(r["ns"][2] for r in baseline) * 1e-9,
        "limits_s": [x / 1e9 for x in target.limits],
        "decision": recorded if timely else None,
        "diagnostic": recorded,
        "guards": {NAMES[a]: flags[a] for a in trial.ARMS},
    }
    for name, sample in (("pilot", pilot), ("confirmation", fresh), ("assessment", held)):
        if not sample:
            continue
        sample_stats = {}
        votes = pc.Counts(sample, target, tuple(a for a in sample[0].order if a))
        for arm in sorted(sample[0].order):
            durations = [row.elapsed[arm] for row in sample]
            paired = [sum(row.elapsed[arm]) / sum(row.elapsed[0]) for row in sample]
            all_wall = [wall[name, i, arm] for i in range(len(sample))]
            wall_ratio = [x / wall[name, i, 0] for i, x in enumerate(all_wall)]
            hits = list(votes.table[arm].hits) if arm else [0] * 4
            for j in range(4):
                expected = sum(
                    row.valid[arm]
                    and 5 * sum(row.elapsed[arm]) < 4 * sum(row.elapsed[0])
                    and sum(row.elapsed[arm]) <= sum(target.limits)
                    and all(
                        not j & (1 << bit) or row.elapsed[arm][bit] <= target.limits[bit]
                        for bit in range(2)
                    )
                    for row in sample
                )
                if hits[j] != expected:
                    raise ValueError("Different direct hit counts")
            sample_stats[NAMES[arm]] = {
                "collection_s": median(x[0] for x in durations) / 1e9,
                "setup_s": median(x[1] for x in durations) / 1e9,
                "sum_s": median(map(sum, durations)) / 1e9,
                "wall_s": median(all_wall) / 1e9,
                "time_ratio": median(paired),
                "wall_ratio": median(wall_ratio),
                "valid": sum(row.valid[arm] for row in sample),
                "hits": hits,
                "minimal": [j for j in range(4) if arm and flags[arm] and votes.passes(arm, j, 11)]
                if name == "assessment"
                else [],
            }
        summary[name] = sample_stats

    if plan:
        support = ds.assessment(plan, held, flags, recorded["level"])
        d = pc.Counts(fresh, target, plan.arms[1:])
        h = pc.Counts(held, target, plan.arms[1:])
        methods = {}
        for key, rule in pc.proposals(pilot, target, trial.RANK, allow_open=False).items():
            issued = bool(rule and d.confirms(rule, 12, flags))
            ok = bool(rule and h.confirms(rule, 11, flags))
            methods[key] = {
                "issued": issued,
                "held": ok,
                "supported": issued and ok,
                "map": list(rule),
            }
        for key, field in (("boundary", "level"), ("fixed", "constant")):
            if (recorded[field] >= 1) != methods[key]["issued"] or (
                support["held_" + field] >= 1
            ) != methods[key]["held"]:
                raise ValueError("Explicit and compact calculations disagree")
        summary.update(support)
        summary["methods"] = methods
        summary["exact_support"] = (
            recorded["level"] >= 1 and support["held_level"] >= recorded["level"]
        )
        summary["pipeline_success"] = timely and methods["boundary"]["supported"]
    else:
        summary["pipeline_success"] = False
    return summary


def calculate(out, index):
    ready, rows, data = trial.read(out)
    flags, tests = guards(ready, index)
    records = [json.loads(r) for r in (out / "checks.jsonl").read_text().splitlines()]
    part = ready["part"]
    last = records[-2:]
    if (
        len(last) != 2
        or [r["arm"] for r in last] != ["previous", 0]
        or not all(r["part"] == part and trial.validate(r["result"]) for r in last)
    ):
        raise ValueError("Missing valid preflight")
    for prior in trial.rt.OPTIONS[: trial.rt.OPTIONS.index(part)]:
        if not any(r["part"] == prior and r["result"].get("timeout") for r in records[:-2]):
            raise ValueError("No justification for the smaller scope")
    return {
        "part": part,
        "preflights": len(records),
        "stable_tests": tests,
        **summarize(rows, data, flags),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/chainer"))
    cli.add_argument("--index", type=Path, default=Path("results/index"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    result = calculate(args.out, args.index)
    value = json.dumps(result, allow_nan=False, indent=2) + "\n"
    save = args.out / "study.json"
    if args.verify:
        if result != json.loads(save.read_text()):
            raise ValueError("Changed upstream setup result")
    else:
        save.write_text(value)
    print(value)


if __name__ == "__main__":
    main()
