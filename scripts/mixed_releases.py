"""Run and replay mixed-direction releases on every triple of the GSO functions.

Protocols, cohorts and endpoint definitions are in docs/mixed.md. --verify
reads only the compressed measurement ledger and never executes revision code.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import time
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from factorial import compare
from replay_functions import load, manifest
from replay_jobs import COUNTS, KEYS, execute, prepare
from threadpoolctl import threadpool_limits

from kernsight import mixed as mx
from kernsight.jobs import Job, Observation, detect

SEED = 994203
MONITORS = ("aggregate", "combined")
TYPES = ("forward", "single", "double", "triple")
CHECKS = (10, 10, 10, 20)


def schedule():
    jobs = [(triple, num) for triple in combinations(KEYS, 3) for num in range(10)]
    rng = random.Random(SEED)
    rng.shuffle(jobs)
    for index, (triple, num) in enumerate(jobs):
        seed = rng.getrandbits(52)
        r = random.Random(seed)
        keys = list(triple)
        r.shuffle(keys)
        slow = [k for i, k in enumerate(triple) if num < 8 and num & (1 << i)]
        expected = sum(1 << keys.index(k) for k in slow)
        kind = TYPES[len(slow)] if num < 8 else ("volume" if num == 8 else "unmetered")
        change = r.randint(20, 28)
        slot = r.randrange(3)
        warm = [COUNTS[k] for k in keys]
        measured = warm.copy()
        if kind == "volume":
            measured[slot] *= 3
        actual = measured.copy()
        if kind == "unmetered":
            actual[slot] *= 12
        yield {
            "index": index,
            "keys": keys,
            "expected": expected,
            "kind": kind,
            "warm": warm,
            "counts": measured,
            "actual": actual,
            "seed": seed,
            "change": change,
        }


def draws(spec):
    """Plan inputs and arm order independently of any observed timings."""
    r = random.Random(str(spec["seed"]) + " mixed")
    requests = [r.getrandbits(60) for _ in range(spec["change"] + 12 + 3)]
    batches = []
    seen = set(requests)
    for n in CHECKS:
        batch = []
        for _ in range(n):
            order = list(range(8))
            r.shuffle(order)
            seed = r.getrandbits(60)
            if seed in seen:
                raise ValueError("Duplicate seed")
            seen.add(seed)
            batch.append((seed, order))
        batches.append(batch)
    return requests, batches


def complete(keys, counts, tables, plan):
    rows = []
    for seed, order in plan:
        observations = [None] * 8
        for arm in order:
            observations[arm] = execute(tables[arm], counts, prepare(keys, seed))
        elapsed, outputs = zip(*observations, strict=True)
        valid = (True, *(compare(keys, outputs[0], o) for o in outputs[1:]))
        rows.append(mx.Trial(seed, order, elapsed, valid))
        del observations, outputs
    return rows


def predictions(trace, changed, first, second):
    plans = {}
    for kind in MONITORS:
        alarm = detect(trace, monitor_components=kind == "combined")
        enabled = alarm is not None and alarm.index >= changed
        choices = {
            policy: mx.select(policy, alarm, trace[: alarm.index + 1], first, second)
            if enabled
            else mx.Selection(0, 0, 0)
            for policy in mx.POLICIES
        }
        plans[kind] = (alarm, choices)
    return plans


def episode(spec, functions):
    keys = spec["keys"]
    reverse = mx.bits(spec["expected"])
    previous = tuple(
        functions[k]["optimized" if i in reverse else "base"] for i, k in enumerate(keys)
    )
    now = tuple(functions[k]["base" if i in reverse else "optimized"] for i, k in enumerate(keys))
    if any(a is b for a, b in zip(previous, now, strict=True)):
        raise ValueError("All bindings must change")
    job = Job(previous)
    requests, plan = draws(spec)
    for seed in requests[:3]:
        execute(previous, spec["warm"], prepare(keys, seed))
    trace = []
    for tick, seed in enumerate(requests[3:]):
        if tick == spec["change"]:
            job.live = now
        changed = tick >= spec["change"]
        n = spec["actual" if changed else "warm"]
        times, _ = execute(job.live, n, prepare(keys, seed))
        trace.append(Observation(times, spec["counts" if changed else "warm"]))
    # The initial and final arms share no callable, despite API compatibility.
    arms = [now] + [job.restore(previous, mx.bits(m)) for m in range(1, 7)] + [previous]

    def measure(round_id, tables):
        return complete(keys, spec["actual"], tables, plan[round_id])

    first = measure(0, arms)
    second = measure(1, arms)
    alarm, selection = predictions(trace, spec["change"], first, second)["combined"]
    choice = selection["adaptive"]
    target = choice.chosen
    audit = []

    def confirm():
        observed = arms.copy()
        observed[target] = job.live
        audit.extend(measure(2, observed))
        return mx.passes("adaptive", audit, alarm, target)

    if target:
        kept = job.commit(now, arms[target], confirm)
    else:
        kept = False
        audit = measure(2, arms)
    active = target if kept else 0
    if job.live is not arms[active]:
        raise RuntimeError("Unexpected live bindings")
    assessment = measure(3, arms)
    return {
        "spec": spec,
        "trace": [r.durations for r in trace],
        "selected": list(choice),
        "active": active,
        "trials": [
            [[r.seed, r.order, r.elapsed, r.outputs] for r in batch]
            for batch in [first, second, audit, assessment]
        ],
    }


def inspect_record(record, spec):
    if record["spec"] != spec or len(record["trace"]) != spec["change"] + 12:
        raise ValueError("Wrong release or trace length")
    if any(len(x) != 3 or any(type(t) is not int or t <= 0 for t in x) for x in record["trace"]):
        raise ValueError("Missing duration")
    trace = [
        Observation(x, spec["warm" if i < spec["change"] else "counts"])
        for i, x in enumerate(record["trace"])
    ]
    _, plan = draws(spec)
    batches = []
    for schedule_, batch in zip(plan, record["trials"], strict=True):
        rows = [mx.Trial(*x) for x in batch]
        if [(r.seed, r.order) for r in rows] != schedule_:
            raise ValueError("Request or randomized order changed")
        batches.append(rows)
    return trace, batches


def evaluate(record, spec):
    trace, (first, second, audit, assessment) = inspect_record(record, spec)
    plans = predictions(trace, spec["change"], first, second)
    limits = (
        1.5
        * np.median([np.asarray(x.durations) / x.calls for x in trace[:16]], axis=0)
        * spec["counts"]
    )
    stats = mx.untouched(assessment, limits)
    available = any(stats[m]["common"] for m in range(1, 7))
    earlier = plans["aggregate"][0]
    hidden = available and (earlier is None or earlier.index < spec["change"])
    truth = spec["expected"]
    for monitor, (alarm, decisions) in plans.items():
        early = alarm is not None and alarm.index < spec["change"]
        eligible = alarm is not None and not early
        if eligible and not np.allclose(alarm.limits, limits, rtol=1e-12, atol=0):
            raise ValueError("Altered reference")
        a, b = mx.shortlist(alarm) if eligible else (0, 0)
        for policy, s in decisions.items():
            held = bool(s.chosen and mx.passes(policy, audit, alarm, s.chosen))
            mask = s.chosen if held else 0
            if (
                policy == "adaptive"
                and monitor == "combined"
                and (list(s) != record["selected"] or mask != record["active"])
            ):
                raise ValueError("Live decision disagrees with replay")
            result = stats[mask]
            exact = bool(held and mask == truth)
            common = bool(held and result["common"])
            successful = common and exact
            yield {
                "index": spec["index"],
                "monitor": monitor,
                "policy": policy,
                "kind": spec["kind"],
                "early": early,
                "alarm": eligible,
                "root": bool(a & truth),
                "cover": bool(truth and truth & (a | b) == truth),
                "proposals": bool(s.first) + int(bool(s.second)) if policy != "release" else 0,
                "rechecks": bool(s.first and s.first == s.second),
                "committed": bool(s.chosen),
                "undo": bool(s.chosen and not held),
                "kept": held,
                "exact": exact,
                "extra": bool(mask & ~truth),
                "partial": bool(held and mask != truth and not mask & ~truth),
                "benefit": common,
                "verified_exact": successful,
                "residual": held and result["unresolved"],
                "output_loss": held and not result["valid"],
                "harm": held and result["harm"],
                "dominated": held and result["dominated"],
                "available": available,
                "missed_opportunity": available and not eligible,
                "masked": hidden,
                "masked_benefit": hidden and common,
                "masked_exact": hidden and successful,
                "executions": mx.executions(policy, s),
                "gain": result["gain"],
            }


def reduced(table):
    metrics = [k for k in table if k not in ("index", "monitor", "policy", "kind", "gain")]
    return {
        "n": len(table),
        **table[metrics].sum().astype(int).to_dict(),
        "median_gain": float(table.gain.median()),
        "mean_gain": float(table.gain.mean()),
    }


def summarize(file):
    planned = list(schedule())
    rows = []
    with gzip.open(file, "rt", encoding="utf8") as f:
        for line, spec in zip(f, planned, strict=True):
            rows.extend(evaluate(json.loads(line), spec))
    data = pd.DataFrame(rows)
    if data.duplicated(["monitor", "policy", "index"]).any() or data.isna().any().any():
        raise ValueError("Inconsistent results")

    def summaries(table):
        return {
            m: {k: reduced(v) for k, v in t.groupby("policy")} for m, t in table.groupby("monitor")
        }

    primary = data[data.kind.isin(["single", "double"])]
    control = data[data.kind.isin(["volume", "unmetered", "forward"])]
    loo = {}
    for key in KEYS:
        ix = [s["index"] for s in planned if key not in s["keys"]]
        loo[key] = summaries(primary[primary["index"].isin(ix)])
    return {
        "episodes": len(planned),
        "seed": SEED,
        "blocks": list(CHECKS),
        "primary": summaries(primary),
        "controls": summaries(control),
        "by_kind": {k: summaries(t) for k, t in data.groupby("kind")},
        "without": loo,
    }


def version():
    here = Path(__file__).resolve().parent
    files = [
        here / k
        for k in ("mixed_releases.py", "replay_jobs.py", "replay_functions.py", "factorial.py")
    ] + [
        here.parent / "kernsight" / (k + ".py")
        for k in ("mixed", "jobs", "subsets", "verification", "contrast")
    ]
    h = hashlib.sha256()
    for f in files:
        h.update(f.read_bytes())
    return h.hexdigest()


def run(args):
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    file = out / "mixed.jsonl.gz"
    report = out / "mixed.json"
    if not args.verify:
        if file.exists() or report.exists():
            raise FileExistsError("Existing experiment. Use --verify or a new --out directory.")
        progress = out / "progress"
        marker = progress / "version"
        if progress.exists():
            if not args.resume or marker.read_text() != version():
                raise ValueError("Only resume on the same code with --resume")
        else:
            progress.mkdir()
            marker.write_text(version())
        functions = {
            k: {tag: load(args.data, k, tag, source) for tag in ("base", "optimized")}
            for k, source in manifest().items()
        }
        start = time.perf_counter()
        paths = []
        for spec in schedule():
            i = spec["index"]
            dest = progress / f"{i:03d}.json.gz"
            paths.append(dest)
            if args.resume and dest.exists():
                with gzip.open(dest, "rt", encoding="utf8") as f:
                    list(evaluate(json.load(f), spec))
                continue
            result = episode(spec, functions)
            tmp = dest.with_suffix(".partial")
            with gzip.open(tmp, "wt", encoding="utf8") as f:
                f.write(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
            tmp.replace(dest)
            list(evaluate(json.loads(json.dumps(result)), spec))
            print(
                "completed", i + 1, spec["kind"], round(time.perf_counter() - start, 2), flush=True
            )
        with file.open("xb") as f:
            for dest in paths:
                f.write(dest.read_bytes())
    print("Reconstructing outcomes", flush=True)
    d = summarize(file)
    if args.verify:
        if json.loads(report.read_text()) != d:
            raise ValueError("Mixed release statistics differ")
        print("Verified", d["episodes"], "eight-arm mixed deployments")
    else:
        report.write_text(json.dumps(d, indent=2, allow_nan=False) + "\n")
    for name, methods in d["primary"].items():
        print(name, pd.DataFrame(methods).T.to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/gso"))
    parser.add_argument("--out", type=Path, default=Path("runs/mixed"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", FutureWarning)
        run(args)


if __name__ == "__main__":
    main()
