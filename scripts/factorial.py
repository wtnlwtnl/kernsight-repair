"""Execute and audit the post-hoc, deletion-based intervention study."""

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
from replay_functions import equal, load, manifest
from replay_jobs import KEYS, KINDS, execute, open_job, prepare
from threadpoolctl import threadpool_limits

from kernsight.jobs import GATE, Observation, detect
from kernsight.subsets import POLICIES, Block, certify, edits, request_second


def compare(keys, left, right):
    try:
        for k, a, b in zip(keys, left, right, strict=True):
            for v, w in zip(a, b, strict=True):
                equal(k, v, w)
    except AssertionError:
        return False
    return True


def measure(keys, counts, arms, rng):
    blocks = []
    for _ in range(GATE.samples):
        seed = rng.getrandbits(60)
        data = [prepare(keys, seed) for _ in arms]
        order = list(range(len(arms)))
        rng.shuffle(order)
        executions = [None] * len(arms)
        for code in order:
            executions[code] = execute(arms[code], counts, data[code])
        elapsed, values = zip(*executions)
        same = (True, *(compare(keys, values[0], v) for v in values[1:]))
        blocks.append(Block(seed, tuple(order), elapsed, same))
    return blocks


def propose_first(alarm, blocks):
    first = certify(blocks, alarm, 1)
    return {p: request_second(p, alarm, first, blocks) for p in POLICIES}


def finalize(alarm, second, candidates):
    choices = {}
    for policy, target in candidates.items():
        if target is None:
            choices[policy] = 1
        else:
            choices[policy] = target if certify(second, alarm, target).passes(policy) else None
    return choices


def episode(index, kind, functions, seed):
    r, job, previous, counts, alarm, rng = open_job(index, kind, functions, seed)
    r.pop("probes")
    r.update(first=[], second=[], holdout=[], requested={}, choices={}, retained={})
    if not alarm or job.live is previous:
        return r
    current = job.live
    order = alarm.order["projection"]
    keys = r["keys"]
    arms = [current] + [job.restore(previous, edits(order, i)) for i in (1, 2, 3)]
    first = measure(keys, counts, arms[:2], rng)
    fixed = propose_first(alarm, first)
    second = measure(keys, counts, arms, rng) if any(v is not None for v in fixed.values()) else []
    choices = finalize(alarm, second, fixed)
    chosen = choices["adaptive"]
    r.update(
        first=[asdict(b) for b in first],
        second=[asdict(b) for b in second],
        requested=fixed,
        choices=choices,
    )

    def audit():
        observed = list(arms)
        if chosen:
            observed[chosen] = job.live
        block = measure(keys, counts, observed, rng)
        r["holdout"] = [asdict(b) for b in block]
        r["retained"] = {
            p: bool(mask and certify(block, alarm, mask).passes(p)) for p, mask in choices.items()
        }
        return r["retained"]["adaptive"]

    if chosen is not None:
        kept = job.commit(current, arms[chosen], audit)
        r["status"] = "kept" if kept else "rolled_back"
        if kept:
            r["kept"] = sorted(edits(order, chosen))
        if job.live is not (arms[chosen] if kept else current):
            raise RuntimeError("Unexpected dispatch table")
    elif any(choices.values()):
        audit()
    else:
        r["retained"] = dict.fromkeys(POLICIES, False)
    return r


def require(ok):
    if not ok:
        raise ValueError("Inconsistent factorial evidence")


def analyze(r):
    alarm = detect([Observation(**row) for row in r["trace"]])
    require(
        json.loads(json.dumps(asdict(alarm) if alarm else None))
        == json.loads(json.dumps(r["alarm"]))
    )
    early = alarm is not None and alarm.index < r["change"]
    eligible = alarm is not None and not early
    targets = set(r["expected"])
    keep = {}
    choices = {}
    request = {}
    order = []
    hold = []
    if eligible:
        order = alarm.order["projection"]
        first, second, hold = ([Block(**x) for x in r[k]] for k in ("first", "second", "holdout"))
        require(len({b.seed for b in first + second + hold}) == len(first + second + hold))
        require(
            all(len(v.elapsed) == 2 for v in first)
            and all(len(v.elapsed) == 4 for v in second + hold)
        )
        request = propose_first(alarm, first)
        require(request == r["requested"])
        require(bool(second) == any(x is not None for x in request.values()))
        choices = finalize(alarm, second, request)
        require(choices == r["choices"] and bool(hold) == any(choices.values()))
        keep = {p: bool(m and certify(hold, alarm, m).passes(p)) for p, m in choices.items()}
        require(keep == r["retained"])
    else:
        require(
            not any(
                r[k] for k in ("first", "second", "holdout", "choices", "retained", "requested")
            )
        )
    live = choices.get("adaptive")
    kept = keep.get("adaptive")
    status = "abstain" if not live else "kept" if kept else "rolled_back"
    require(r["status"] == status and r["kept"] == (sorted(edits(order, live)) if kept else []))
    out = []
    for p in POLICIES:
        m = choices.get(p)
        members = set(edits(order, m)) if m else set()
        applied = bool(m)
        held = bool(keep.get(p))
        result = certify(hold, alarm, m) if applied else None
        right = bool(applied and members == targets)
        # Compare on the same held-out benefit, independent of each admission policy.
        common = bool(applied and result.whole.total.accepted)
        out.append(
            {
                "template": r["template"],
                "kind": r["kind"],
                "seed": r["seed"],
                "policy": p,
                "alarm": int(eligible),
                "early": int(early),
                "commit": int(applied),
                "kept": int(held),
                "audit_rollback": int(applied and not held),
                "exact": int(held and right),
                "right_proposal": int(right),
                "wrong_proposal": int(applied and not right),
                "exact_common": int(right and common),
                "partial": int(held and members < targets),
                "extra": int(held and bool(members - targets)),
                "missing_benefit": int(applied and not common),
                "proposed_both": int(request.get(p) == 3),
                "recheck": int(request.get(p) == 1),
                "probes": int(eligible) + int(request.get(p) is not None),
                "gain": result.whole.total.median_gain if held and right else None,
            }
        )
    return out


def summarize(items):
    df = pd.DataFrame(row for item in items for row in analyze(item))
    require(not df.duplicated(["seed", "policy"]).any())

    def reduced(frame):
        return {
            "n": len(frame),
            **frame.drop(columns=["seed", "template", "kind", "policy", "gain"])
            .sum()
            .astype(int)
            .to_dict(),
            "median_gain": float(frame.gain.median()) if frame.gain.notna().any() else None,
        }

    return {
        "overall": {p: reduced(f) for p, f in df.groupby("policy")},
        "by_kind": {
            k: {p: reduced(t) for p, t in f.groupby("policy")} for k, f in df.groupby("kind")
        },
        "adaptive_by_template": {
            k: reduced(t) for k, t in df.query('policy=="adaptive"').groupby("template")
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/gso"))
    p.add_argument("--out", type=Path, default=Path("runs/factorial"))
    p.add_argument("--seed", type=int, default=340071)
    p.add_argument("--repeats", type=int, default=12)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.repeats < 1:
        p.error("Positive trial count required")
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    log = out / "factorial.jsonl.gz"
    doc = out / "factorial.json"
    if args.verify:
        meta = json.loads(doc.read_text())
        with gzip.open(log, "rt", encoding="utf8") as f:
            results = summarize(json.loads(line) for line in f)
            require(results == meta["results"])
            require(results["overall"]["adaptive"]["n"] == len(KEYS) * len(KINDS) * meta["repeats"])
        print("Verified", results["overall"]["adaptive"]["n"], "factorial episodes")
        return
    functions = {
        k: {tag: load(args.data, k, tag, spec) for tag in ("base", "optimized")}
        for k, spec in manifest().items()
    }
    jobs = list(product(range(len(KEYS)), KINDS, range(args.repeats)))
    rng = random.Random(args.seed)
    rng.shuffle(jobs)
    start = time.perf_counter()
    with gzip.open(log, "wt", encoding="utf8") as f:
        for j, (i, kind, _) in enumerate(jobs):
            record = episode(i, kind, functions, rng.getrandbits(52))
            f.write(json.dumps(record, allow_nan=False) + "\n")
            if j % 30 == 0:
                print(j + 1, len(jobs), round(time.perf_counter() - start, 1), flush=True)
    with gzip.open(log, "rt", encoding="utf8") as f:
        result = summarize(json.loads(line) for line in f)
    stats = {
        "seed": args.seed,
        "repeats": args.repeats,
        "seconds": time.perf_counter() - start,
        "results": result,
    }
    doc.write_text(json.dumps(stats, indent=2, allow_nan=False) + "\n")
    print(pd.DataFrame(result["overall"]).T.to_string())


if __name__ == "__main__":
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", FutureWarning)
        main()
