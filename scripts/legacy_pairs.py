"""Paired randomized checks for the three AMTrace kernels using the production CLI settings."""

from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.util
import json
import os
import random
import time
from pathlib import Path
from statistics import median
from unittest.mock import patch

import legacy_speed as speed

SEED = 36299478
N = 16
PER_GROUP = 192
KERNELS = ("pyrca", "grid", "lagged")


def schedule(phase, records):
    if records <= N * PER_GROUP or phase not in KERNELS:
        raise ValueError("Insufficient records or unknown kernel")
    rows = list(range(records))
    random.Random(f"{SEED}:{phase}:rows").shuffle(rows)
    rng = random.Random(f"{SEED}:{phase}:order")
    return rows[-1], [
        (rows[i * PER_GROUP : (i + 1) * PER_GROUP], bool(rng.getrandbits(1))) for i in range(N)
    ]


def load_module(source, cmd):
    path = speed.MODELS / source
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    original = argparse.ArgumentParser.parse_args

    # Capture the exact production defaults before main creates its output directory.
    class Parsed(Exception):
        pass

    def capture(parser):
        raise Parsed(original(parser, cmd[2:]))

    with patch.object(argparse.ArgumentParser, "parse_args", capture):
        try:
            module.main()
        except Parsed as result:
            return module, result.args[0]
    raise ValueError("Missing CLI settings")


def event_inputs(plan, which):
    import pandas as pd

    first = which == "pyrca"
    phase, source = (0, 0) if first else (3, 2)
    mod, args = load_module(speed.SOURCES[source], plan[speed.PHASES[phase]])
    if first:
        mod._set_amtrace_paths(args)
        if args.candidate_policy != "root_plus_deviation" or args.use_domain_graph:
            raise ValueError("Expected the production candidate policy and no domain graph")
        data = mod._select_events(args)
        edges = pd.DataFrame(columns=["event_id", "src_metric", "dst_metric", "edge_confidence_v2"])
    else:
        data = mod._load_selected_events(args)
    available = set(mod._available_feature_columns(mod._metrics_header()))
    events = list(data.itertuples(index=False))
    if first:
        cols = sorted(available & mod.ROOT_CAUSE_METRIC_SET)
    else:
        cols = sorted({m for row in events for m in mod._candidate_metrics(row, available, args)})

    samples = mod._read_metrics_subset(data, cols, args.normal_before_seconds, args.chunksize)
    if first:
        nodes = {str(k): g for k, g in samples.groupby("node_id", sort=False)}
        empty = samples.iloc[:0]
    else:
        nodes = mod._build_node_metric_index(samples)
    index = {key: mod.ordered_times(group) for key, group in nodes.items()}

    def kernel(indices, reference):
        results = []
        for i in indices:
            row = events[i]
            node = str(row.node_id)
            times = None if reference else index.get(node)
            if first:
                record = mod._rank_metrics_for_event(
                    row,
                    nodes.get(node, empty),
                    edges,
                    available,
                    args,
                    times=times,
                    reference=reference,
                )
            else:
                record = mod._rank_event(
                    row, nodes, available, args, times=times, reference=reference
                )
            results.append(record)
        return results

    return len(events), kernel


def grid_inputs(plan):
    mod, args = load_module(speed.SOURCES[1], plan[speed.PHASES[2]])
    if args.grid_step != 0.1 or args.top_k != 5:
        raise ValueError("Unexpected production grid")
    records = mod._prepare_records(mod._read_input(args.val_input))

    def kernel(indices, reference):
        return mod._tune_weights(
            [records[i] for i in indices], args.grid_step, args.top_k, reference=reference
        )

    return len(records), kernel


def digest(record):
    # Raw numeric JSON payloads must match, including the iteration order.
    blob = json.dumps(record, separators=(",", ":"), default=lambda v: v.item()).encode()
    return hashlib.sha256(blob).hexdigest()


def measure_once(kernel, indices, reference):
    gc.collect()
    wall = time.perf_counter_ns()
    cpu = time.process_time_ns()
    values = kernel(indices, reference)
    cpu = time.process_time_ns() - cpu
    wall = time.perf_counter_ns() - wall
    return {"cpu_ns": cpu, "wall_ns": wall, "output": digest(values)}


def block(kernel, group, reference_first):
    row = {}
    for reference in (reference_first, not reference_first):
        row["reference" if reference else "current"] = measure_once(kernel, group, reference)
    if row["reference"]["output"] != row["current"]["output"]:
        raise ValueError("Paired outputs differ")
    return row


def measure(name):
    plan = speed.commands()
    count, fn = grid_inputs(plan) if name == "grid" else event_inputs(plan, name)
    extra, groups = schedule(name, count)
    warm = block(fn, [extra], True)
    table = []
    for i, (group, old_first) in enumerate(groups):
        row = block(fn, group, old_first)
        table.append({"index": i, "sample": digest(group), "reference_first": old_first, **row})
        print(
            name,
            i + 1,
            old_first,
            round(row["reference"]["cpu_ns"] / row["current"]["cpu_ns"], 2),
            flush=True,
        )
    return {"records": count, "warm": warm, "pairs": table}


def summary(name, log):
    _, groups = schedule(name, log["records"])
    by_order = {True: [], False: []}
    wall = []
    for i, ((group, old_first), row) in enumerate(zip(groups, log["pairs"], strict=True)):
        if (
            row["index"] != i
            or row["sample"] != digest(group)
            or row["reference_first"] != old_first
        ):
            raise ValueError("Selection changed")
        a, b = row["reference"], row["current"]
        if (
            min(a["cpu_ns"], b["cpu_ns"], a["wall_ns"], b["wall_ns"]) <= 0
            or a["output"] != b["output"]
        ):
            raise ValueError("Timing or digest failed")
        by_order[old_first].append(a["cpu_ns"] / b["cpu_ns"])
        wall.append(a["wall_ns"] / b["wall_ns"])
    cpu = sorted(by_order[True] + by_order[False])
    return {
        "groups": len(cpu),
        "per_group": PER_GROUP,
        "faster": sum(r > 1 for r in cpu),
        "cpu_ratio": median(cpu),
        "fourth": cpu[3],
        "thirteenth": cpu[12],
        "wall_ratio": median(wall),
        "order": {
            ("reference_first" if k else "current_first"): {
                "n": len(v),
                "ratio": median(v) if v else None,
            }
            for k, v in by_order.items()
        },
    }


def run(out, verify):
    if not verify:
        if len(os.sched_getaffinity(0)) != 1:
            raise ValueError("Pin to one available CPU for paired timings")
        os.chdir(speed.RUNTIME)
        out.mkdir(parents=True, exist_ok=True)
    result = {}
    for name in KERNELS:
        src = out / f"{name}.json"
        if verify:
            log = json.loads(src.read_text())
        else:
            log = measure(name)
            with src.open("x") as f:
                json.dump(log, f, indent=2, allow_nan=False)
                f.write("\n")
        result[name] = summary(name, log)
    if verify:
        if result != json.loads((out / "study.json").read_text()):
            raise ValueError("Timing comparison changed")
    else:
        with (out / "study.json").open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    print(result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=speed.DEFAULT)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.out.resolve(), args.verify)
