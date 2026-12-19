"""Run the pinned NumPy and pandas code in controlled multi-worker releases."""

from __future__ import annotations

import argparse
import gzip
import json
import random
import time
import warnings
from dataclasses import asdict
from itertools import product
from pathlib import Path

import pandas as pd
from replay_functions import ROUTINES, equal, load, manifest, workload
from threadpoolctl import threadpool_limits

from kernsight.jobs import GATE, RANKERS, Comparison, Job, Observation, assess, detect, fallback

KEYS = tuple(sorted(ROUTINES))
COUNTS = dict(zip(KEYS, (1, 8, 2, 12, 2, 2, 2, 1), strict=True))
KINDS = ("single", "mixed", "double", "load", "steady")


def prepare(keys, seed):
    return [workload(key, seed + i) for i, key in enumerate(keys)]


def execute(table, counts, requests):
    outputs = []
    ns = []
    for fn, n, (args, kwargs) in zip(table, counts, requests, strict=True):
        start = time.perf_counter_ns()
        values = [fn(*args, **kwargs) for _ in range(n)]
        ns.append(time.perf_counter_ns() - start)
        outputs.append(values)
    return tuple(ns), outputs


def measure(keys, control, after, counts, rng):
    ids = []
    traces = []
    for _ in range(GATE.samples):
        seed = rng.getrandbits(60)
        ids.append(seed)
        data = [prepare(keys, seed), prepare(keys, seed)]
        edited_first = bool(rng.getrandbits(1))
        results = [None, None]
        for i in [1, 0] if edited_first else [0, 1]:
            results[i] = execute(after if i else control, counts, data[i])
        valid = True
        try:
            for slot, key in enumerate(keys):
                for a, b in zip(results[0][1][slot], results[1][1][slot], strict=True):
                    equal(key, a, b)
        except AssertionError:
            valid = False
        traces.append(Comparison(results[0][0], results[1][0], valid, edited_first))
    return ids, traces


def open_job(index, kind, functions, seed):
    rng = random.Random(seed)
    change = rng.randint(20, 28)
    original = [KEYS[(index + i) % len(KEYS)] for i in (0, 2, 5)]
    keys = original.copy()
    rng.shuffle(keys)
    faulty = original[: (2 if kind == "double" else 1 if kind in ("single", "mixed") else 0)]
    expected = sorted(keys.index(k) for k in faulty)
    warm = tuple(COUNTS[k] for k in keys)
    counts = tuple(
        n * (3 if kind in ("mixed", "load") and k == original[1] else 1)
        for k, n in zip(keys, warm, strict=True)
    )
    previous = tuple(functions[k]["optimized"] for k in keys)
    active = tuple(functions[k]["base" if k in faulty else "optimized"] for k in keys)
    job = Job(previous)
    for _ in range(3):
        execute(job.live, warm, prepare(keys, rng.getrandbits(60)))
    records = []
    for tick in range(change + 12):
        if tick == change:
            job.live = active
        c = counts if tick >= change else warm
        ns, _ = execute(job.live, c, prepare(keys, rng.getrandbits(60)))
        records.append(Observation(ns, c))
        alarm = detect(records)
        if alarm is not None:
            break
    info = {
        "template": KEYS[index],
        "kind": kind,
        "seed": seed,
        "keys": keys,
        "change": change,
        "expected": expected,
        "trace": [asdict(v) for v in records],
        "alarm": asdict(alarm) if alarm else None,
        "probes": [],
        "audit": None,
        "status": "abstain",
        "kept": [],
    }
    return info, job, previous, counts, alarm, rng


def episode(index, kind, functions, seed):
    info, job, previous, counts, alarm, rng = open_job(index, kind, functions, seed)
    active = job.live
    keys = info["keys"]
    if not alarm or job.live is previous:
        return info
    order = alarm.order["projection"]
    actions = (order[0],)
    for attempt in range(GATE.budget):
        candidate = job.restore(previous, actions)
        ids, measurements = measure(keys, active, candidate, counts, rng)
        decision = assess(measurements, alarm.limits)
        info["probes"].append(
            {
                "action": actions,
                "ids": ids,
                "pairs": [asdict(v) for v in measurements],
                "assessment": asdict(decision),
            }
        )
        if not decision.accepted:
            if attempt == 0:
                actions = fallback(order, decision)
            continue

        def audit():
            sample_ids, pairs = measure(keys, active, job.live, counts, rng)
            holdout = assess(pairs, alarm.limits)
            info["audit"] = {
                "ids": sample_ids,
                "pairs": [asdict(v) for v in pairs],
                "assessment": asdict(holdout),
            }
            return holdout.accepted

        keep = job.commit(active, candidate, audit)
        info["status"] = "kept" if keep else "rolled_back"
        if keep:
            info["kept"] = sorted(actions)
        break
    return info


def audit_record(record):
    raw = [Observation(**v) for v in record["trace"]]
    alarm = detect(raw)
    if json.loads(json.dumps(asdict(alarm) if alarm else None)) != json.loads(
        json.dumps(record["alarm"])
    ):
        raise ValueError("Invalid alarm record")
    early = alarm is not None and alarm.index < record["change"]
    ok = alarm is not None and not early
    expected = set(record["expected"])
    probes = record["probes"]
    check = record["audit"]
    if len(probes) > GATE.budget or (not ok and (probes or check)) or (ok and not probes):
        raise ValueError("Invalid candidate count")
    restored = []
    status = "abstain"
    seen = set()

    def review(probe):
        if seen.intersection(probe["ids"]) or len(set(probe["ids"])) != GATE.samples:
            raise ValueError("Overlapping verification inputs")
        seen.update(probe["ids"])
        decision = assess([Comparison(**pair) for pair in probe["pairs"]], alarm.limits)
        if json.loads(json.dumps(asdict(decision))) != json.loads(json.dumps(probe["assessment"])):
            raise ValueError("Invalid aggregate")
        return decision

    first_total = False
    if probes:
        order = alarm.order["projection"]
        correct = (order[0],)
        for i, probe in enumerate(probes):
            if tuple(probe["action"]) != correct:
                raise ValueError("Invalid candidate order")
            decision = review(probe)
            if not i:
                first_total = decision.total.accepted
            if decision.accepted:
                if i + 1 != len(probes) or not check:
                    raise ValueError("Missing fresh execution")
                holdout = review(check)
                status = "kept" if holdout.accepted else "rolled_back"
                if holdout.accepted:
                    restored = sorted(correct)
                break
            correct = fallback(order, decision)
        if status == "abstain" and (check or len(probes) != GATE.budget):
            raise ValueError("Invalid abstention")
    if record["kept"] != restored or record["status"] != status:
        raise ValueError("Unexpected retained changes")
    return {
        "kind": record["kind"],
        "template": record["template"],
        "seed": record["seed"],
        "early": int(early),
        "timely": int(ok),
        "delay": alarm.index - record["change"] if ok else None,
        "committed": int(status != "abstain"),
        "rolled_back": int(status == "rolled_back"),
        "kept": int(status == "kept"),
        "exact": int(bool(expected) and set(restored) == expected),
        "partial": int(bool(restored) and set(restored) < expected),
        "extra": int(bool(set(restored) - expected)),
        "probes": len(probes),
        "first_total": int(first_total),
        "first_total_wrong_set": int(first_total and {alarm.order["projection"][0]} != expected),
        "composite": int(any(len(p["action"]) == 2 for p in probes)),
        "mismatches": sum(
            int(not p["same_result"])
            for probe in (probes + ([check] if check else []))
            for p in probe["pairs"]
        ),
        **{k: int(ok and alarm.order[k][0] in expected) for k in RANKERS},
    }


def totals(records):
    data = pd.DataFrame(audit_record(r) for r in records)
    if data.seed.duplicated().any():
        raise ValueError("Duplicate episode seed")

    def group(frame):
        return {
            "n": len(frame),
            **frame.drop(columns=["seed", "template", "kind", "delay"]).sum().astype(int).to_dict(),
            "delay_median": float(frame.delay.median()) if frame.delay.notna().any() else None,
        }

    return {
        "by_kind": {k: group(g) for k, g in data.groupby("kind")},
        "by_template": {k: group(g) for k, g in data.groupby("template")},
        "overall": group(data),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/jobs"))
    cli.add_argument("--data", type=Path, default=Path("data/gso"))
    cli.add_argument("--seed", type=int, default=48293)
    cli.add_argument("--repeats", type=int, default=8)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.repeats < 1:
        cli.error("Positive repetition count required")
    args.out.mkdir(exist_ok=True, parents=True)
    output = args.out / "jobs.json"
    log = args.out / "jobs.jsonl.gz"
    if args.verify:
        stats = json.loads(output.read_text())
        with gzip.open(log, "rt", encoding="utf8") as f:
            if totals(json.loads(line) for line in f) != stats["results"]:
                raise ValueError("Logged totals differ")
        print("Verified", stats["results"]["overall"]["n"], "multi-worker episodes.")
        return
    functions = {
        k: {v: load(args.data, k, v, spec) for v in ("optimized", "base")}
        for k, spec in manifest().items()
    }
    rng = random.Random(args.seed)
    jobs = list(product(range(len(KEYS)), KINDS, range(args.repeats)))
    rng.shuffle(jobs)
    records = []
    start = time.perf_counter()
    with gzip.open(log, "wt", encoding="utf8") as f:
        for count, (index, kind, _) in enumerate(jobs):
            r = episode(index, kind, functions, rng.getrandbits(52))
            records.append(r)
            f.write(json.dumps(r, allow_nan=False) + "\n")
            if count % 20 == 0:
                print(count + 1, len(jobs), round(time.perf_counter() - start, 1), flush=True)
    results = totals(records)
    stats = {
        "seed": args.seed,
        "repeats": args.repeats,
        "results": results,
        "seconds": time.perf_counter() - start,
    }
    output.write_text(json.dumps(stats, indent=2, allow_nan=False) + "\n")
    print(pd.DataFrame(results["by_kind"]).T.to_string())


if __name__ == "__main__":
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", FutureWarning)
        main()
