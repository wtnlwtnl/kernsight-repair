"""Noisy reduction search in controlled releases, with matched confirmation horizons."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import grade_study as gs
import numpy as np
import pandas as pd
import pilot_study as ps

from kernsight import grades, pilot, shortlist


def select(batches, target, rank, active):
    first, middle, last = batches
    sample = first[:3]
    decisions = {}
    for mode in ("pass", "levels"):
        rule = grades.PURPOSE[mode]
        base = pilot.nominate(sample, target, rank, rule=rule) if active else None
        for method in shortlist.RULES:
            name = f"{method}-{mode}"
            if not active:
                decisions[name] = (
                    grades.Decision(0, grades.Level.NONE, 0, 0, 0, 0, 0, 0, False),
                    0,
                )
                continue
            result = shortlist.propose(method, sample, target, rank, rule)
            pick = result.choice
            if method == "size" and (pick.mask, pick.executions) != (base.mask, base.executions):
                raise ValueError("Different size-first pilot")
            draws = []
            if pick.mask:
                horizon = 26 if pick.mask.bit_count() == 1 or mode == "pass" else 13
                draws = gs.schedule(horizon, first, middle, last)
            answer = grades.decide(pick, draws, 26, mode=mode)
            if (
                answer.claim != gs.dense(pick, draws, answer, mode)
                or answer.horizon != len(draws)
                or answer.executions > answer.full_cost
                or answer.full_cost > 76
                or result.sequential_pilot > pick.executions
            ):
                raise ValueError("Wrong statement or design")
            decisions[name] = (answer, pick.executions - result.sequential_pilot)
    return decisions


def read(record, spec):
    trace, (one, two, final, reference) = ps.mixed.inspect_record(record, spec)
    alarm = ps.detect(trace, monitor_components=True)
    active = alarm is not None and alarm.index >= spec["change"]
    rank = alarm.order["projection"] if active else (0, 1, 2)
    rates = np.median([np.asarray(x.durations) / x.calls for x in trace[: ps.WARM]], axis=0)
    limits = tuple((1.5 * rates * spec["counts"]).tolist())
    batches = tuple([ps.block(x) for x in data] for data in (one, two, final))
    if len(
        {z.token for batch in batches for z in batch} | {z.seed for z in reference}
    ) != 50 or not all(len(batch) == 10 for batch in batches):
        raise ValueError("Invalid split")
    for local in (True, False):
        target = ps.mi.Target(limits, rank[:2], local=local)
        results = select(batches, target, rank, active)
        assessment = [ps.block(r) for r in reference]
        stats = ps.sc.evaluate(
            [ps.Full(r.token, r.order, r.elapsed, r.valid) for r in assessment], target
        )
        pilot_pick = pilot.nominate(batches[0][:3], target, rank, width=3, rule="pass")
        full_miss = active and (7 in pilot_pick.invalid or pilot_pick.counts[7][0] < 2)
        pilot_ok = bool(active and 0 < pilot_pick.mask < 7)
        if full_miss and results["ddmin-pass"][0].mask:
            raise ValueError("Invalid reduction after failed start")
        for name, (decision, saved) in results.items():
            wanted = grades.Level.RESTORE if name.endswith("-pass") else grades.Level.MINIMAL
            m = decision.mask if decision.claim >= wanted else 0
            if m and m.bit_count() > 2:
                raise ValueError("Action too wide")
            metric = ps.sc.score(stats, decision.mask, m, decision.executions)
            strong = ps.confidence(stats, m)
            yield {
                "index": spec["index"],
                "kind": spec["kind"],
                "contract": "local" if local else "job",
                "policy": name,
                "alarm": active,
                "full_failed": full_miss,
                "pilot_available": pilot_ok,
                "full_lost_opportunity": full_miss and pilot_ok,
                "missed_start_minimal": full_miss and metric["minimal"],
                "selected_mask": decision.mask,
                "held_mask": m,
                "full_cost": decision.full_cost,
                "sequential_cost": decision.executions - saved,
                "strong_minimal": strong == "strong_minimal",
                "strong_excess": strong == "strong_excess",
                "strong_late": strong == "strong_late",
                "unresolved": strong == "unresolved",
                "exact": bool(m and m == spec["expected"]),
                "extra": bool(m and m & ~spec["expected"]),
                **metric,
            }


def paired(frame, primary):
    result = {}
    a = frame.loc[frame.policy == primary].sort_values("index")
    for name, group in frame.groupby("policy"):
        if name == primary:
            continue
        b = group.sort_values("index")
        if a["index"].duplicated().any() or list(a["index"]) != list(b["index"]):
            raise ValueError("Inconsistent search strata")
        comparison = {}
        for key in (
            "minimal",
            "kept",
            "overreach",
            "invalid",
            "late",
            "exact",
            "extra",
            "strong_minimal",
        ):
            u = a[key].to_numpy(bool)
            v = b[key].to_numpy(bool)
            comparison[key] = [int(x.sum()) for x in (u & v, u & ~v, v & ~u, ~u & ~v)]
        result[name] = comparison
    return result


def rebuild(folder):
    with gzip.open(folder / "mixed.jsonl.gz", "rt") as data:
        frame = pd.DataFrame.from_records(
            row
            for spec, line in zip(ps.mixed.schedule(), data, strict=True)
            for row in read(json.loads(line), spec)
        )
    if frame.duplicated(["index", "policy", "contract"]).any() or frame.isna().any().any():
        raise ValueError("Missing data or duplicate decisions")
    original = json.loads((folder / "grades.json").read_text())
    results = {}
    for contract, group in frame.groupby("contract"):
        primary = group[group.kind.isin(ps.PRIMARY)]
        results[contract] = {
            "primary": ps.summary(primary),
            "paired": {k: paired(primary, k) for k in ("size-levels", "size-pass")},
            "kinds": {key: ps.summary(g) for key, g in group.groupby("kind")},
        }
        for kind, a in {
            "primary": results[contract]["primary"],
            **results[contract]["kinds"],
        }.items():
            b = (
                original[contract]["primary"]
                if kind == "primary"
                else original[contract]["kinds"][kind]
            )
            for mode in ("pass", "levels"):
                prior = b[f"sized-{mode}"]
                current = a[f"size-{mode}"]
                if any(prior[k] != current[k] for k in prior.keys() & current.keys()):
                    raise ValueError("Difference from registered design")
    return results, frame


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/mixed"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    dest = args.out / "search.json"
    report, frame = rebuild(args.out)
    if args.verify:
        if json.loads(dest.read_text()) != report:
            raise ValueError("Different search results")
    else:
        with dest.open("x") as output:
            json.dump(report, output, indent=2, allow_nan=False)
            output.write("\n")
    if args.decisions:
        frame.to_csv(args.decisions, index=False)
    for contract, doc in report.items():
        print(contract)
        for method, stats in doc["primary"].items():
            print(
                method,
                *(
                    stats[k]
                    for k in ("minimal", "overreach", "late", "executions", "sequential_cost")
                ),
            )


if __name__ == "__main__":
    main()
