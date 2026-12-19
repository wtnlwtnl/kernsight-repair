"""Time full and rejection-only screening on fresh matched workloads."""

from __future__ import annotations

import argparse
import gzip
import json
import random
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
from check_evidence import GATE, KNOWN, ROOT, lines

from kernsight.replay import iter_pairs, request
from kernsight.verification import check, screen
from kernsight.workload import RELEASE, ExportService, rollback_edit


def timed(service, batches, actions, order_keys, limit, lazy):
    service.config = RELEASE
    for q in batches[:3]:
        service.measure(q)
    start = time.perf_counter_ns()
    decision = None
    log = []
    for act, seed in zip(actions, order_keys):
        measured = []

        def stream(act=act, seed=seed, measured=measured):
            after = rollback_edit(RELEASE, act)
            for pair in iter_pairs(service, batches, RELEASE, after, random.Random(seed)):
                measured.append(pair)
                yield pair

        evidence = screen(stream(), limit) if lazy else check(list(stream()), limit)
        log.append(measured)
        if evidence.accepted:
            decision = act
            break
    elapsed = time.perf_counter_ns() - start
    return {"ns": elapsed, "action": decision, "pairs": [[asdict(q) for q in t] for t in log]}


def totals(rows):
    def count(key):
        return sum(len(x) for r in rows for x in r[key]["pairs"])

    full = np.asarray([r["full"]["ns"] for r in rows])
    lazy = np.asarray([r["lazy"]["ns"] for r in rows])
    result = {
        "n": len(rows),
        "full_pairs": count("full"),
        "lazy_pairs": count("lazy"),
        "different_actions": sum(r["full"]["action"] != r["lazy"]["action"] for r in rows),
        "full_eligible": sum(r["full"]["action"] is not None for r in rows),
        "lazy_eligible": sum(r["lazy"]["action"] is not None for r in rows),
        "full_total_s": full.sum().item() / 1e9,
        "lazy_total_s": lazy.sum().item() / 1e9,
        "ms_full_median": np.median(full).item() / 1e6,
        "ms_lazy_median": np.median(lazy).item() / 1e6,
        "ms_full_p95": np.quantile(full, 0.95).item() / 1e6,
        "ms_lazy_p95": np.quantile(lazy, 0.95).item() / 1e6,
        "faster_fraction": float((lazy < full).mean()),
        "wall_saved": 1 - float(lazy.sum() / full.sum()),
    }
    for first in ("full", "lazy"):
        ix = np.asarray([r["first"] == first for r in rows])
        if ix.any():
            result[first + "_first_saved"] = 1 - float(lazy[ix].sum() / full[ix].sum())
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=ROOT / "results")
    cli.add_argument("--out", type=Path, default=Path("runs/pruning"))
    cli.add_argument("--seed", type=int, default=81731)
    args = cli.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    rng = random.Random(args.seed)
    jobs = [
        r
        for i in (1, 2)
        for r in lines(args.results / f"replay-{i}", "traces.jsonl")
        if r["probes"]
    ]
    rng.shuffle(jobs)
    results = []
    service = ExportService()
    try:
        with gzip.open(out / "timed.jsonl.gz", "wt", encoding="utf8") as f:
            for ix, r in enumerate(jobs):
                sc = KNOWN[r["scenario"]]
                size = random.Random(r["seed"]).choice((0.35, 0.65, 1.0, 1.25))
                start = r["alarm"] - r["change"] + 1
                seeds = [rng.getrandbits(32) for _ in range(GATE.samples)]
                requests = [
                    request(sc, s, size, start + j, "probe", j) for j, s in enumerate(seeds)
                ]
                actions = [p["action"] for p in r["probes"]]
                order_keys = [rng.getrandbits(64) for _ in actions]
                order = ["full", "lazy"]
                rng.shuffle(order)
                info = {
                    "scenario": r["scenario"],
                    "episode": r["seed"],
                    "first": order[0],
                    "inputs": seeds,
                    "limit_ns": r["limit_ns"],
                    "candidates": actions,
                    "coins": order_keys,
                }
                for mode in order:
                    info[mode] = timed(
                        service, requests, actions, order_keys, r["limit_ns"], mode == "lazy"
                    )
                results.append(info)
                f.write(json.dumps(info) + "\n")
                if ix % 100 == 0:
                    print(ix + 1, len(jobs))
    finally:
        service.close()
    stats = {"seed": args.seed, **totals(results)}
    (out / "timed.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(stats)


if __name__ == "__main__":
    main()
