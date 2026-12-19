"""Run and reconstruct four-arm decisions on dependent, two-stage CPU jobs."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import operator
import random
import statistics
import time
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from kernsight import assessment as sc
from kernsight import minimal as mi
from kernsight import pipelines as pl
from kernsight.jobs import WARM, Job, Observation, detect
from kernsight.restore import measure, plan
from kernsight.subsets import edits

SEED = 539127
COUNTS = (1, 1)


def schedule():
    rng = random.Random(SEED)
    units = list(product(pl.FAMILIES, pl.REGIMES, range(4), range(5)))
    rng.shuffle(units)
    for i, (f, regime, start, j) in enumerate(units):
        yield {
            "index": i,
            "family": f,
            "regime": regime,
            "before": start,
            "after": start if j == 4 else 3 ^ start,
            "rep": j,
            "seed": rng.getrandbits(52),
            "change": rng.randint(20, 28),
        }


def requests(spec):
    rng = random.Random(spec["seed"])
    prefix = [rng.getrandbits(60) for _ in range(3 + spec["change"] + 12)]
    batches = [plan(rng, n) for n in (10, 10, 20)]
    edge = rng.getrandbits(60)
    seen = [*prefix, edge, *(s for batch in batches for s, _ in batch)]
    if len(set(seen)) != len(seen):
        raise ValueError("Reused request seed")
    return prefix, batches, edge


def setup(spec, timing):
    trace = [Observation(x, COUNTS) for x in timing]
    alarm = detect(trace, monitor_components=True)
    enabled = alarm is not None and alarm.index >= spec["change"]
    slots = alarm.order["projection"] if enabled else (0, 1)
    limits = tuple((1.5 * np.median(timing[:WARM], axis=0)).tolist())
    if enabled and alarm.limits != limits:
        raise ValueError("Changed contract at alarm")
    return alarm, enabled, mi.Target(limits, slots, local=False)


def encode(batch):
    return [
        [r.seed, r.order, [r.elapsed[i] for i in range(4)], [r.valid[i] for i in range(4)]]
        for r in batch
    ]


def measure_episode(spec):
    def build(s, edge=False):
        return pl.request(spec["family"], spec["regime"], s, edge)

    prefix, batches, edge = requests(spec)
    old, current = (pl.implementations(spec["family"], spec[k]) for k in ("before", "after"))
    job = Job(old)
    trace = []
    for t, seed in enumerate(prefix, start=-3):
        if t == spec["change"]:
            job.live = current
        times, _ = pl.execute(job.live, COUNTS, build(seed))
        if t >= 0:
            trace.append(times)
    _, enabled, target = setup(spec, trace)
    versions = {0: current, **{m: job.restore(old, edits(target.slots, m)) for m in mi.MASKS}}

    def observe(index, active=0):
        tables = versions.copy()
        if active:
            tables[active] = job.live
        return [
            measure(draw, tables, COUNTS, build, operator.eq, pl.execute) for draw in batches[index]
        ]

    first = observe(0)
    screen = mi.Screen(target, prune=False)
    for row in first:
        screen.add(row)
    chosen = screen.decision() if enabled else 0
    audit = []
    boundary = []

    def check():
        audit.extend(observe(1, chosen))
        passed = False
        if chosen:
            trial = mi.Screen(target, audit=chosen, prune=False)
            for row in audit:
                trial.add(row.restrict(trial.required()))
            passed = trial.decision() == chosen
        results = []
        for role in range(4):
            binding = job.live if chosen and role == chosen else versions[role]
            _, v = pl.execute(binding, COUNTS, build(edge, True))
            results.append(v)
        boundary.extend(v == results[0] for v in results)
        return passed and boundary[chosen]

    held = job.commit(current, versions[chosen], check) if chosen else check()
    active = chosen if held else 0
    if job.live is not versions[active]:
        raise RuntimeError("Unexpected retained binding")
    reference = observe(2)
    return {
        "spec": spec,
        "timing": trace,
        "batches": list(map(encode, [first, audit, reference])),
        "chosen": chosen,
        "active": active,
        "boundary": boundary,
    }


def decode(record, spec):
    if record["spec"] != spec:
        raise ValueError("Unplanned release")
    prefix, schedules, _ = requests(spec)
    trace = record["timing"]
    guard = record["boundary"]
    if (
        len(trace) != len(prefix) - 3
        or any(len(r) != 2 or any(type(v) is not int or v <= 0 for v in r) for r in trace)
        or len(guard) != 4
        or not guard[0]
        or any(type(v) is not bool for v in guard)
    ):
        raise ValueError("Invalid release evidence")
    batches = []
    for scheduled, actual in zip(schedules, record["batches"], strict=True):
        out = []
        for (seed, order), row in zip(scheduled, actual, strict=True):
            if row[0] != seed or tuple(row[1]) != order:
                raise ValueError("Unexpected seed or randomized order")
            out.append(
                mi.Row(
                    seed,
                    order,
                    {i: tuple(x) for i, x in enumerate(row[2])},
                    dict(enumerate(row[3])),
                )
            )
        batches.append(out)
    return trace, batches, guard


def evaluate(record, spec):
    trace, (first, audit, assessment), guard = decode(record, spec)
    alarm, enabled, objective = setup(spec, trace)
    decisions = {}
    for contract in ("job", "local"):
        target = mi.Target(objective.limits, objective.slots, local=contract == "local")
        policies = sc.decide(first, audit, target)
        for policy, plan_ in policies.items():
            chosen, confirmed, n = plan_ if enabled else (0, 0, 0)
            held = confirmed if guard[confirmed] else 0
            if (
                contract == "job"
                and policy == "joint"
                and (chosen != record["chosen"] or held != record["active"])
            ):
                raise ValueError("Live decision differs from the matched test")
            decisions[contract, policy] = (chosen, confirmed, held, n)
    reference = sc.evaluate(assessment, objective)
    safe = sc.evaluate(
        [
            mi.Row(r.seed, r.order, r.elapsed, {k: ok and guard[k] for k, ok in r.valid.items()})
            for r in assessment
        ],
        objective,
    )

    def opportunity(stats):
        x, y, z = (stats[k].feasible for k in mi.MASKS)
        return {
            "available": x or y or z,
            "substitutes": x and y,
            "nonmonotone": (x or y) and not z,
            "pair_needed": z and not x and not y,
        }

    flags = opportunity(safe)
    for (contract, policy), (s, c, m, cost) in decisions.items():
        moved = any(
            statistics.median(r.elapsed[m][i] / r.elapsed[0][i] for r in assessment) > 1.2
            for i in (0, 1)
        )
        yield {
            "index": spec["index"],
            "family": spec["family"],
            "regime": spec["regime"],
            "release": spec["before"],
            "kind": "changed" if spec["rep"] < 4 else "control",
            "contract": contract,
            "policy": policy,
            "alarm": enabled,
            "premature": alarm is not None and not enabled,
            "lost_to_clock": flags["available"] and not enabled,
            "confirmed": bool(c),
            "veto": bool(c and not m),
            "perf_success": reference[c].minimal,
            "perf_feasible": reference[c].feasible,
            "moved": moved and safe[m].feasible,
            "uncertain_timing": bool(m and reference[m].unknown),
            "selected_mask": s,
            "held_mask": m,
            **flags,
            **{"performance_" + k: v for k, v in opportunity(reference).items()},
            **sc.score(safe, s, m, cost),
        }


def summarize(file):
    rows = []
    with gzip.open(file, "rt") as data:
        for spec, line in zip(schedule(), data, strict=True):
            rows.extend(evaluate(json.loads(line), spec))
    table = pd.DataFrame.from_records(rows)
    if (
        table.isna().any().any()
        or table.duplicated(["index", "contract", "policy"]).any()
        or not table.groupby(["policy", "contract"]).size().eq(360).all()
    ):
        raise ValueError("Incomplete comparisons")

    def reduce(t):
        return {
            contract: {
                k: sc.summary(a.drop(columns=["release", "regime"])) for k, a in v.groupby("policy")
            }
            for contract, v in t.groupby("contract")
        }

    cases = table[table.kind == "changed"]
    primary = cases[cases.contract == "job"]
    return {
        "seed": SEED,
        "episodes": int(table["index"].nunique()),
        "changed": reduce(cases),
        "control": reduce(table[table.kind == "control"]),
        "by_family": {k: reduce(v) for k, v in cases.groupby("family")},
        "by_regime": {k: reduce(v) for k, v in cases.groupby("regime")},
        "by_release": {str(k): reduce(v) for k, v in cases.groupby("release")},
        "paired": {k: sc.matched(primary, k) for k in mi.POLICIES if k != "joint"},
    }, table


def version():
    root = Path(__file__).resolve().parents[1]
    state = hashlib.sha256()
    for name in (
        "pipelines",
        "assessment",
        "minimal",
        "restore",
        "subsets",
        "jobs",
        "verification",
        "contrast",
    ):
        state.update((root / "kernsight" / (name + ".py")).read_bytes())
    state.update(Path(__file__).read_bytes())
    return state.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/pipelines"))
    p.add_argument("--decisions", type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = p.parse_args()
    file = args.out / "pipelines.jsonl.gz"
    summary = args.out / "pipelines.json"
    if not args.verify:
        progress = args.out / "progress"
        if file.exists() or summary.exists():
            raise FileExistsError("Use --verify or a new folder")
        marker = progress / "version"
        if progress.exists():
            if not args.resume or marker.read_text() != version():
                raise ValueError("Use the original code with --resume")
        else:
            progress.mkdir(parents=True)
            marker.write_text(version())
        start = time.monotonic()
        pieces = []
        for spec in schedule():
            i = spec["index"]
            dest = progress / f"{i:03}.json.gz"
            pieces.append(dest)
            if not dest.exists():
                row = measure_episode(spec)
                tmp = dest.with_suffix(".partial")
                with gzip.open(tmp, "wt") as f:
                    f.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
                tmp.replace(dest)
            with gzip.open(dest, "rt") as f:
                list(evaluate(json.load(f), spec))
            print(i + 1, spec["family"], round(time.monotonic() - start, 2), flush=True)
        with file.open("xb") as f:
            for path in pieces:
                f.write(path.read_bytes())
    doc, t = summarize(file)
    if args.verify:
        if json.loads(summary.read_text()) != doc:
            raise ValueError("Pipeline metrics differ")
    else:
        summary.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    if args.decisions:
        t.to_csv(args.decisions, index=False, mode="x")
    print(
        pd.DataFrame(doc["changed"]["job"])
        .T[
            [
                "available",
                "alarm",
                "confirmed",
                "veto",
                "kept",
                "minimal",
                "overreach",
                "late",
                "moved",
                "executions",
            ]
        ]
        .to_string()
    )


if __name__ == "__main__":
    main()
