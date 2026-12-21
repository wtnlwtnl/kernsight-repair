"""Cross-check the no-link diagnostic against the original compiler and input manifests."""

from __future__ import annotations

import argparse
import json
import math
import random
from itertools import product
from pathlib import Path
from statistics import median

from local import ABI, variants
from records import ARCHIVE, ROOT, check
from score import write

MODES = {"obj": ["--emit=obj"], "stop": ["--emit=link", "-Zno-link"], "link": ["--emit=link"]}
NAMES = ("hello", "exports")
PROVIDER = "fn_abi_of_instance_raw"


def expected_args(name, mode):
    return [
        "-Zthreads=1",
        "-Zunstable-options",
        "-Ccodegen-units=1",
        "-Copt-level=3",
        "-Clinker-features=-lld",
        "--crate-name",
        name,
        "--edition=2021",
        "--crate-type=" + ("bin" if name == "hello" else "cdylib"),
        name + ".rs",
        *MODES[mode],
    ]


def summarize(record, original, label, sha):
    check(record["sha"] == sha and record["label"] == label, "output variant")
    for key in ("sha", "label", "compiler", "archives", "valgrind", "inputs"):
        check(record[key] == original[key], f"original {key}")
    check(len(record["cores"]) == 1, "unbounded CPU affinity")
    order = list(product(NAMES, MODES, range(4)))
    random.Random("output:" + label).shuffle(order)
    grouped = {(n, m): {} for n, m in product(NAMES, MODES)}
    for index, (task, r) in enumerate(zip(order, record["runs"], strict=True), 1):
        name, mode, rep = task
        check((r["input"], r["mode"], r["repeat"]) == task, "order or coverage")
        check(index == r["position"] and r["started"] <= r["ended"], "run position")
        check(r["args"] == expected_args(name, mode), "unexpected compiler arguments")
        target = {
            "obj": name + ".o",
            "stop": name + ".rlink",
            "link": "hello" if name == "hello" else "libexports.so",
        }[mode]
        check(not r["status"] and r["output"] == target and r["bytes"] > 0, "failed output")
        if rep:
            check(type(r["instructions"]) is int and r["instructions"] > 0, "bad count")
        else:
            check(
                len(r["unreadable"]) <= 2
                and set(r["unreadable"]) <= {"missing stream", "short frame", "bad frame"},
                "invalid trace retries",
            )
            check(sum(r["counts"].values()) == r["events"] > 0, "provider counts")
            check(all(v > 0 for v in r["counts"].values()), "negative events")
        grouped[name, mode][rep] = r
    for (name, mode), d in grouped.items():
        values = sorted(d[j]["instructions"] for j in (1, 2, 3))
        prior = original["profiles"][name]
        earlier = [v["instructions"] for v in original["runs"] if v["input"] == name]
        check(len(earlier) == 3, "old run count")
        yield dict(
            variant=label,
            input=name,
            mode=mode,
            low=values[0],
            mid=values[1],
            high=values[2],
            unreadable=len(d[0]["unreadable"]),
            events=d[0]["events"],
            providers=d[0]["counts"].get(PROVIDER, 0),
            prior_link_mid=median(earlier),
            prior_link_providers=prior["counts"].get(PROVIDER, 0),
        )


def contrast(first, last):
    return dict(
        ir0=first["mid"],
        ir1=last["mid"],
        delta_pct=100 * (last["mid"] / first["mid"] - 1),
        lowest_pct=100 * (last["low"] / first["high"] - 1),
        highest_pct=100 * (last["high"] / first["low"] - 1),
        providers0=first["providers"],
        providers1=last["providers"],
        query_delta=last["providers"] - first["providers"],
    )


def contrasts(measurements):
    states = {(r["variant"], r["input"], r["mode"]): r for r in measurements}
    for label, v, w in ABI:
        for name in NAMES:
            for mode in MODES:
                if not all((n, name, mode) in states for n in (v, w)):
                    continue
                yield dict(
                    transition=label,
                    start=v,
                    end=w,
                    input=name,
                    mode=mode,
                    **contrast(states[v, name, mode], states[w, name, mode]),
                )


def log_delta(a, b):
    """Differences of log changes in natural log percentage units and conservative ranges."""
    x = math.log(a["ir1"] / a["ir0"]) - math.log(b["ir1"] / b["ir0"])
    lo = math.log1p(a["lowest_pct"] / 100) - math.log1p(b["highest_pct"] / 100)
    hi = math.log1p(a["highest_pct"] / 100) - math.log1p(b["lowest_pct"] / 100)
    return dict(
        log_change=100 * x, low=100 * lo, high=100 * hi, queries=a["query_delta"] - b["query_delta"]
    )


def diffs(pairs):
    lookup = {(r["transition"], r["input"], r["mode"]): r for r in pairs}
    for r in pairs:
        if r["mode"] != "stop":
            continue
        key = r["transition"], r["input"]
        for a, b in [("stop", "obj"), ("link", "stop"), ("link", "obj")]:
            yield dict(
                transition=key[0],
                input=key[1],
                left=a,
                right=b,
                **log_delta(lookup[key + (a,)], lookup[key + (b,)]),
            )


def collect(observed, partial=False):
    table = []
    for label, sha in variants(ARCHIVE)["abi"].items():
        path = observed / (label + ".json")
        if partial and not path.exists():
            continue
        ref = json.loads((ROOT / "abi/observations" / path.name).read_bytes())
        table.extend(summarize(json.loads(path.read_bytes()), ref, label, sha))
    links = list(contrasts(table))
    return {"output_counts": table, "output_pairs": links, "output_differences": list(diffs(links))}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=ROOT / "abi/output")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    p.add_argument("--partial", action="store_true")
    args = p.parse_args()
    if args.partial and args.output.resolve() == (ROOT / "results").resolve():
        p.error("Keep partial results separate")
    for tag, items in collect(args.observed, args.partial).items():
        if items:
            write(args.output / (tag + ".csv"), items)
        print(tag, len(items))
