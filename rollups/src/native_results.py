"""Audit and summarize the balanced, uninstrumented checks on #165760."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from itertools import permutations
from pathlib import Path
from statistics import median, quantiles

from records import ROOT, check
from repair_results import BENCHMARKS, SPEC
from score import write
from transfer_inputs import LLVM

HOME = ROOT / "repair/native"
NAMES = {"p": "parent", "w": "whole", "j": "joint", "x": "whole"}
INPUTS = (*BENCHMARKS, "path8", "path1", "path4")
COMPARISONS = ("jw", "wp", "jp", "xw")
SEED = "165760-native-01"
SECOND_SEED = "165760-native-02"
SECOND_NAMES = {"f": "fuse", "w": "whole", "j": "joint", "x": "whole"}
SECOND_PAIRS = ("fj", "fw", "jw", "xw")
GROUPS = 4
SIZE = 24


def load(path):
    return json.loads(
        gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    )


def ranked(values, key, seed=SEED):
    def rank(v):
        return hashlib.sha256(f"{seed}/{key}/{v}".encode()).digest()

    return sorted(values, key=rank)


def block(number, *, warmup=False, followup=False):
    """Each task sees every order once per consecutive group of 24."""
    seed = SECOND_SEED if followup else SEED
    tag = "warm" if warmup else "main"
    group, k = divmod(number, SIZE)
    orders = ["".join(p) for p in permutations(SECOND_NAMES if followup else NAMES)]
    result = []
    for task in ranked(INPUTS, f"task/{tag}/{number}", seed):
        selected = ranked(orders, f"role/{task}/{tag}/{group}", seed)[k]
        result.extend((task, x) for x in selected)
    return result


def specification(previous, builds, fusion_builds=None):
    check(previous["label"] == "whole", "source of commands")
    modes = {}
    for task in INPUTS:
        samples = [x for x in previous["runs"] if x["input"] == task]
        check(len(samples) == 3 and all(x["status"] == 0 for x in samples), "reference runs")
        row = samples[0]
        check(
            all(all(y[k] == row[k] for k in ("sha256", "tool", "argv")) for y in samples),
            "mixed reference",
        )
        name = BENCHMARKS.get(task, task)
        check(row["sha256"] == SPEC["inputs"][name]["sha256"], "source digest")
        args = list(row["argv"])
        if task.startswith("hello"):
            args[args.index("--emit=obj")] = "--emit=link"
        check(args[-1] == name + ".rs" and "-Zthreads=1" in args, "measurement settings")
        modes[task] = dict(tool=row["tool"], argv=args, sha256=row["sha256"])
    packs = {}
    roles = SECOND_NAMES if fusion_builds is not None else NAMES
    for name in sorted(set(roles.values())):
        folder = fusion_builds if name == "fuse" else builds
        build = load(folder / (name + ".json"))
        check(build["label"] == name, "foreign package")
        packs[name] = {k: build[k] for k in ("tree", "binaries", "pack")}
    return dict(
        commands=modes,
        builds=packs,
        roles=roles,
        library=LLVM,
        seed=SECOND_SEED if fusion_builds is not None else SEED,
        groups=GROUPS,
        size=SIZE,
        clocks=["perf_counter_ns", "RUSAGE_CHILDREN"],
    )


def verify_block(row, n, warmup=False, *, followup=False):
    check(row["number"] == n, "incorrect block number")
    sequence = [(item["task"], item["role"]) for item in row["runs"]]
    check(sequence == block(n, warmup=warmup, followup=followup), "incorrect role or task order")
    for r in row["runs"]:
        check(type(r["status"]) is int and type(r["output"]) is bool, "bad status")
        check(
            all(type(r[k]) is int and r[k] >= 0 for k in ("elapsed_ns", "user_us", "system_us")),
            "bad timer",
        )
        check(r["elapsed_ns"] > 0 and r["user_us"] + r["system_us"] > 0, "empty measurement")
        check((r["status"] == 0 and r["output"]) == (r["failure"] is None), "failure visibility")


def verify(data, spec, complete=True):
    check(data["spec"] == spec and len(data["cpu"]) == 1, "changed protocol")
    followup = spec.get("seed") == SECOND_SEED
    sessions = data["sessions"]
    blocks = data["blocks"]
    check(
        len(blocks) <= SIZE * GROUPS and (not complete or len(blocks) == SIZE * GROUPS),
        "incomplete balanced design",
    )
    check(sessions and sessions[0]["initial_block"] == 0, "missing warmup")
    starts = [x["initial_block"] for x in sessions]
    check(starts == sorted(starts) and starts[-1] <= len(blocks), "restart sequence")
    for s in sessions:
        check(len(s["warmup"]) == 2 and bool(s["load"]), "warm-ups or load record")
        for i, b in enumerate(s["warmup"]):
            verify_block(b, i, True, followup=followup)
    for i, b in enumerate(blocks):
        check(b["session"] == max(j for j, n in enumerate(starts) if n <= i), "wrong session")
        verify_block(b, i, followup=followup)


def valid(r):
    return r["status"] == 0 and r["output"]


def elapsed(r, metric):
    if not valid(r):
        return None
    return r["elapsed_ns"] / 1e6 if metric == "elapsed" else (r["user_us"] + r["system_us"]) / 1000


def med(values):
    return median(values) if values else ""


def differences(pairs):
    shifts = [100 * (a / b - 1) for a, b in pairs if a is not None and b is not None]
    q = quantiles(shifts, method="inclusive") if len(shifts) >= 2 else [""] * 3
    return dict(
        pairs=len(shifts),
        missing=len(pairs) - len(shifts),
        faster=sum(x < 0 for x in shifts),
        q25=q[0],
        median_pct=med(shifts),
        q75=q[2],
    )


def analyze(data):
    followup = data["spec"].get("seed") == SECOND_SEED
    names = SECOND_NAMES if followup else NAMES
    contrasts = SECOND_PAIRS if followup else COMPARISONS
    roles, groups, paired, failures = [], [], [], []
    main = data["blocks"]
    warm = [s["warmup"] for s in data["sessions"]]
    observed = {}
    for phase, series in [("main", main), *[(f"warm{s}", v) for s, v in enumerate(warm)]]:
        for i, b in enumerate(series):
            for row in b["runs"]:
                observed[phase, i, row["task"], row["role"]] = row
                if not valid(row):
                    failures.append(dict(phase=phase, block=i, **row))
    for k in INPUTS:
        for metric in ("elapsed", "cpu"):
            common = dict(task=k, metric=metric)

            def duration(i, r, phase="main", k=k, metric=metric):
                return elapsed(observed[phase, i, k, r], metric)

            values = {}
            for r in names:
                values[r] = [duration(i, r) for i in range(len(main))]
                good = [v for v in values[r] if v is not None]
                firsts = [
                    [duration(i, r, "warm" + str(s)) for s in range(len(warm))] for i in range(2)
                ]
                warm_medians = [med([v for v in ws if v is not None]) for ws in firsts]
                roles.append(
                    dict(
                        **common,
                        role=r,
                        n=len(good),
                        median_ms=med(good),
                        warmup1_ms=warm_medians[0],
                        warmup2_ms=warm_medians[1],
                    )
                )
            for xy in contrasts:
                a, b = xy
                pairs = list(zip(values[a], values[b], strict=True))
                portions = []
                for group in range(GROUPS):
                    chunk = differences(pairs[group * SIZE : (group + 1) * SIZE])
                    groups.append(dict(**common, contrast=xy, group=group + 1, **chunk))
                    portions.append(chunk["median_pct"])
                complete = all(v != "" for v in portions) and all(
                    a is not None and b is not None for a, b in pairs
                )
                lo, hi = (min(portions), max(portions)) if complete else ("", "")
                paired.append(
                    dict(
                        **common,
                        contrast=xy,
                        **differences(pairs),
                        minimum_group=lo,
                        maximum_group=hi,
                        consistent_sign=int(complete and (lo > 0 or hi < 0)),
                    )
                )
    summary = dict(
        sessions=len(warm),
        warmup=len(warm) * 2 * len(block(0, followup=followup)),
        blocks=len(main),
        timed=len(main) * len(block(0, followup=followup)),
        failures=len(failures),
    )
    return dict(roles=roles, groups=groups, paired=paired, summary=[summary])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path)
    p.add_argument("--followup", action="store_true", help="score the separate Fuse campaign")
    p.add_argument("--fusion-builds", type=Path, default=ROOT / "repair/fusion/builds")
    p.add_argument("--original", type=Path, default=ROOT / "repair/observations")
    p.add_argument("--builds", type=Path, default=ROOT / "repair/transfer/builds")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    folder = HOME / "followup" if a.followup else HOME
    spec = specification(
        load(a.original / "whole.json"), a.builds, a.fusion_builds if a.followup else None
    )
    record = load(a.observed or folder / "observations.json.gz")
    verify(record, spec)
    results = analyze(record)
    for which, records in results.items():
        write((a.output or folder / "results") / (which + ".csv"), records)
    print(results["summary"][0])
    for row in results["paired"]:
        if row["contrast"] == ("fj" if a.followup else "jw"):
            print(
                *(row[k] for k in ("task", "metric", "median_pct", "minimum_group", "maximum_group"))
            )
