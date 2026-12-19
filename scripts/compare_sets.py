"""Compare frozen scope tests using the same first and third mixed-release batches."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
from mixed_releases import KEYS, inspect_record, predictions, schedule

from kernsight import assessment as sc
from kernsight import minimal as mi
from kernsight import mixed as mx
from kernsight.jobs import WARM

CONTRACTS = {
    "local20": (20, True),
    "local10": (10, True),
    "local30": (30, True),
    "total20": (20, False),
}
STRATEGIES = (*mi.POLICIES, "pruned")
PRIMARY = ("single", "double")
CONTROL = ("forward", "volume", "unmetered")


class Full(NamedTuple):
    seed: int
    order: tuple
    elapsed: tuple
    valid: tuple


def restrict(rows, mapping):
    lookup = {m: j for j, m in enumerate(mapping)}
    return [
        mi.Row(
            x.seed,
            tuple(lookup[m] for m in x.order if m in lookup),
            {j: tuple(x.elapsed[m]) for j, m in enumerate(mapping)},
            {j: x.outputs[m] for j, m in enumerate(mapping)},
        )
        for x in rows
    ]


def results(record, spec):
    trace, (first, second, audit, held) = inspect_record(record, spec)
    if len({r.seed for b in (first, second, audit, held) for r in b}) != 50:
        raise ValueError("Unmatched or reused requests")
    history = np.median([np.asarray(x.durations) / x.calls for x in trace[:WARM]], axis=0)
    limits = tuple((1.5 * history * spec["counts"]).tolist())
    plans = predictions(trace, spec["change"], first, second)
    choices = {}
    for monitor, (alarm, older) in plans.items():
        active = alarm is not None and alarm.index >= spec["change"]
        choices[monitor] = {}
        a, b = mx.shortlist(alarm) if active else (0, 0)
        arms = (0, a, b, a | b)
        if active:
            x, y = restrict(first, arms), restrict(audit, arms)
            if not np.allclose(limits, alarm.limits, atol=0, rtol=1.0e-12):
                raise ValueError("Timing contract differs at alarm")
        for name, (pct, local) in CONTRACTS.items():
            if active:
                target = mi.Target(limits, alarm.order["projection"][:2], pct, local)
                policies = {
                    k: (arms[s], arms[h], cost)
                    for k, (s, h, cost) in sc.decide(x, y, target).items()
                }
            else:
                policies = dict.fromkeys(STRATEGIES, (0, 0, 0))
            if name == "local20":
                for policy, plan in older.items():
                    kept = (
                        plan.chosen
                        if plan.chosen and mx.passes(policy, audit, alarm, plan.chosen)
                        else 0
                    )
                    if (
                        monitor == "combined"
                        and policy == "adaptive"
                        and (list(plan) != record["selected"] or kept != record["active"])
                    ):
                        raise ValueError("Physical switch differs from archived decision")
                    policies["prior-" + policy] = (plan.chosen, kept, mx.executions(policy, plan))
            choices[monitor][name] = (active, arms, policies)

    # Only after fixing every choice, unseal the reference sample.
    ref = mx.untouched(held, limits)
    truth = spec["expected"]
    for name, (pct, local) in CONTRACTS.items():
        stats = sc.evaluate(
            [Full(r.seed, r.order, r.elapsed, r.outputs) for r in held],
            mi.Target(limits, (0, 1), pct, local),
        )
        possible = any(stats[i].feasible for i in range(1, 7))
        for monitor, contracts in choices.items():
            eligible, arms, policies = contracts[name]
            within = any(stats[i].feasible for i in arms)
            for p, (s, m, n) in policies.items():
                score = sc.score(stats, s, m, n)
                yield {
                    "index": spec["index"],
                    "kind": spec["kind"],
                    "monitor": monitor,
                    "policy": p,
                    "contract": name,
                    "selected_mask": s,
                    "held_mask": m,
                    "alarm": eligible,
                    "opportunity": possible,
                    "shortlisted": within,
                    "missed_alarm": possible and not eligible,
                    "missed_list": eligible and possible and not within,
                    "missed_screen": within and not s,
                    "missed_audit": within and bool(s) and not m,
                    "missed_selection": within and bool(m) and not stats[m].minimal,
                    "recovered": within and stats[m].minimal,
                    "exact": bool(m and m == truth),
                    "extra": bool(m & ~truth),
                    "verified_exact": bool(m and m == truth and ref[m]["common"]),
                    "common": bool(m and ref[m]["common"]),
                    "harm": bool(m and ref[m]["harm"]),
                    "dominated": bool(m and ref[m]["dominated"]),
                    **score,
                }


def rebuild(folder):
    f = folder / "mixed.jsonl.gz"
    specs = list(schedule())
    records = []
    with gzip.open(f, "rt") as data:
        for line, spec in zip(data, specs, strict=True):
            records.extend(results(json.loads(line), spec))
    table = pd.DataFrame.from_records(records)
    if (
        table.isna().any().any()
        or table.duplicated(["index", "monitor", "contract", "policy"]).any()
    ):
        raise ValueError("Incomplete decision table")

    def group(t):
        values = {k: sc.summary(v) for k, v in t.groupby("policy")}
        for v in values.values():
            if (
                sum(
                    v[k]
                    for k in (
                        "missed_alarm",
                        "missed_list",
                        "missed_screen",
                        "missed_audit",
                        "missed_selection",
                        "recovered",
                    )
                )
                != v["opportunity"]
            ):
                raise ValueError("Incomplete accounting of eligible solutions")
        return values

    def blocks(t):
        return {k: group(v) for k, v in t.groupby("monitor")}

    dev = table[table.kind.isin(PRIMARY)]
    main = table[table.contract == "local20"]
    primary = main[main.kind.isin(PRIMARY)]
    removed = {}
    for key in KEYS:
        ix = [s["index"] for s in specs if key not in s["keys"]]
        removed[key] = blocks(primary[primary["index"].isin(ix)])
    return {
        "input_sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
        "primary": blocks(primary),
        "controls": blocks(main[main.kind.isin(CONTROL)]),
        "by_kind": {k: blocks(g) for k, g in main.groupby("kind")},
        "sensitivity": {k: blocks(g) for k, g in dev.groupby("contract") if k != "local20"},
        "paired": {
            m: {p: sc.matched(g, p) for p in sorted(set(g.policy) - {"joint", "pruned"})}
            for m, g in primary.groupby("monitor")
        },
        "without": removed,
    }, table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/mixed"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--decisions", type=Path, help="Optional new CSV with the policy-by-release table"
    )
    args = parser.parse_args()
    path = args.out / "sets.json"
    doc, t = rebuild(args.out)
    if args.verify:
        if doc != json.loads(path.read_text()):
            raise ValueError("Set comparisons differ from the archived decisions")
    else:
        with path.open("x") as file:
            json.dump(doc, file, indent=2, allow_nan=False)
            file.write("\n")
    if args.decisions:
        t.to_csv(args.decisions, index=False, mode="x")
    print("Verified comparisons for", len(t), "policy-release combinations")
    print(
        pd.DataFrame(doc["primary"]["combined"])
        .T[
            [
                "opportunity",
                "kept",
                "minimal",
                "late",
                "overreach",
                "verified_exact",
                "harm",
                "executions",
            ]
        ]
        .to_string()
    )


if __name__ == "__main__":
    main()
