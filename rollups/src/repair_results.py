"""Validate path-span edits and score per-input and differential checks, offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

from decisions import cost
from factorial_results import LOCK as TREES
from factorial_results import diagnostic_witnesses
from records import ROOT, check
from score import write

BASE = ROOT / "repair"
BUILDS = ("whole", "removed", "inline", "ordered", "peek", "both")
BENCHMARKS = {
    "hello_debug": "helloworld",
    "hello_opt": "helloworld",
    "unused": "unused-warnings",
    "derive_doc": "derive",
}
SPEC = json.loads((BASE / "manifest.json").read_bytes())
LINT = BASE / "liveness"
EXTRA = json.loads((LINT / "inputs.json").read_bytes())


def hashed(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(label, r, reference):
    info = r["build"]
    base = {"removed": "A-110", "both": "R-111", "joint": "R-111"}.get(label, "A-111")
    check(label == r["label"] and info["base"] == TREES[base], "incorrect baseline")
    follow = label in EXTRA["builds"]
    expected = (EXTRA if follow else SPEC)["builds"][label]
    check(all(info[k] == v for k, v in expected.items()), "compiler tree")
    if follow:
        check(info["previous_tree"] == SPEC["builds"][info["previous"]]["tree"], "source context")
        check(hashed(LINT / "split.patch") == EXTRA["patch"], "scan patch digest")
        if label == "joint":
            check(hashed(BASE / "peek.patch") == SPEC["builds"]["both"]["patch"], "lookahead patch")
    elif label in ("inline", "ordered", "peek", "both"):
        tag = "peek" if label == "both" else label
        check(hashed(BASE / (tag + ".patch")) == info["patch"], "patch digest")
    else:
        check(info["tree"] == TREES[base], "unmodified variant")
    check(
        all(r[k] == reference[k] for k in ("compiler", "valgrind", "emitted"))
        and all(r["ui"][k]["sha256"] == reference["ui"][k]["sha256"] for k in "BCD")
        and [x["depth"] for x in r["emitted"]] == [1, 4, 8]
        and all(
            x["sha256"] == hashlib.sha256((40237).to_bytes(4, "little") * 4096).hexdigest()
            for x in r["emitted"]
        ),
        "toolchain or output differs",
    )
    check(info["started"] <= info["ended"] <= r["started"] <= r["ended"], "build and test order")
    check(all(re.fullmatch("[a-f0-9]{64}", v) for v in r["binaries"].values()), "binaries")
    tests = r["diagnostics"]
    check(
        [(x["name"], x["sha256"]) for x in tests] == [(x["name"], x["sha256"]) for x in SPEC["ui"]],
        "diagnostic probes",
    )
    check(len(tests) == len(reference["diagnostics"]) == 101, "differential suite")
    changed = []
    for x, y in zip(tests, reference["diagnostics"], strict=True):
        changed.append(
            dict(
                version=label,
                name=x["name"],
                status=x["status"],
                whole_status=y["status"],
                crash=x["crash"],
                same_status=int(x["status"] == y["status"]),
                same_stdout=int(x["stdout"] == y["stdout"]),
                same_stderr=int(x["stderr"] == y["stderr"]),
                different=int(any(x[k] != y[k] for k in ("status", "stdout", "stderr"))),
            )
        )
    direct = info.get("differential", {})
    if label == "ordered":
        check(
            direct["driver"] == SPEC["driver"] == hashed(BASE / "differential.rs"),
            "differential driver version",
        )
        if direct["status"] == 0:
            check(
                direct["counts"] == {"boundary": 47524, "marked": 380192, "generated": 400000},
                "direct checks",
            )
    else:
        check(not direct, "unexpected direct check")
    return dict(
        version=label,
        tree=info["tree"],
        driver_bytes=r["size"],
        **diagnostic_witnesses(r["ui"]),
        probes=len(changed),
        status_0=sum(x["status"] == 0 for x in changed),
        crash=sum(x["crash"] for x in changed),
        changed=sum(x["different"] for x in changed),
        direct_status=direct.get("status"),
        direct_pairs=sum(direct.get("counts", {}).values()) if direct else None,
    ), changed


def read_runs(label, r, seen, *, probes_only=False):
    workloads = [*BENCHMARKS, "path1", "path4", "path8"]
    if label not in EXTRA["builds"] and not probes_only:
        workloads += sorted(k for k, v in SPEC["inputs"].items() if v["kind"] == "file")
    order = [(k, i) for i in (1, 2, 3) for k in workloads]
    random.Random("165047:" + label).shuffle(order)
    check([(q["input"], q["repeat"]) for q in r["runs"]] == order, "workload order")
    groups = defaultdict(list)
    rows = []
    for n, q in enumerate(r["runs"], 1):
        k = q["input"]
        source = SPEC["inputs"][BENCHMARKS.get(k, k)]
        args = q["argv"]
        check(
            q["position"] == n and r["started"] <= q["started"] <= q["ended"] <= r["ended"],
            "profile order",
        )
        check(source["sha256"] == q["sha256"], "source file")
        check(seen.setdefault(k, (q["tool"], args)) == (q["tool"], args), "changed arguments")
        check(
            "-Zthreads=1" in args
            and ("-Zparse-crate-root-only" in args) == (k not in BENCHMARKS)
            and ("--emit=obj" in args) == k.startswith("hello")
            and q["tool"] == ("rustdoc" if k == "derive_doc" else "rustc"),
            "program/mode",
        )
        check(
            q["instructions"] > 0 and 0 <= sum(q["functions"].values()) <= q["instructions"], "counts"
        )
        rows.append(
            dict(
                version=label,
                input=k,
                kind=source["kind"],
                run=n,
                repeat=q["repeat"],
                status=q["status"],
                instructions=q["instructions"],
                **q["functions"],
            )
        )
        if q["status"] == 0:
            groups[k].append(q)
    return {k: cost(groups[k]) if len(groups[k]) == 3 else None for k in workloads}, rows


def difference(x, w):
    if not x or not w:
        return dict(
            delta_pct=None,
            low_pct=None,
            high_pct=None,
            lower=None,
            higher=None,
            separated_lower=None,
            separated_higher=None,
            over20=None,
        )
    return dict(
        delta_pct=100 * (x.mid - w.mid) / w.mid,
        low_pct=0.0 if x is w else 100 * (x.low - w.high) / w.high,
        high_pct=0.0 if x is w else 100 * (x.high - w.low) / w.low,
        lower=int(x.mid < w.mid),
        higher=int(x.mid > w.mid),
        separated_lower=int(x.high < w.low),
        separated_higher=int(x.low > w.high),
        over20=int(10000 * (x.mid - w.mid) > 20 * w.mid),
    )


def contrasts(points):
    for label in BUILDS:
        for k, val in points[label].items():
            raw = SPEC["inputs"][BENCHMARKS.get(k, k)]
            w = points["whole"][k]
            yield dict(
                version=label,
                input=k,
                kind=raw["kind"],
                file=raw["path"],
                separators=raw.get("separators"),
                bytes=raw.get("bytes"),
                low=val.low if val else None,
                mid=val.mid if val else None,
                high=val.high if val else None,
                whole=w.mid if w else None,
                **difference(val, w),
            )


def totals(pairs):
    for label in BUILDS:
        for name, kind in [
            ("generated", "generated"),
            ("files", "file"),
            ("suite", "suite"),
            ("all", None),
        ]:
            eligible = [r for r in pairs if r["version"] == label and (not kind or r["kind"] == kind)]
            usable = [r for r in eligible if r["delta_pct"] is not None]
            fields = ("lower", "higher", "separated_lower", "separated_higher", "over20")
            row = dict(
                version=label,
                scope=name,
                n=len(usable),
                eligible=len(eligible),
                **{k: sum(r[k] for r in usable) for k in fields},
            )
            values = [q["delta_pct"] for q in usable]
            for k, agg in [("min", min), ("median", median), ("max", max)]:
                row[k + "_pct"] = agg(values) if values else None
            yield row


def path_symbols(rows):
    """Separate the method's out-of-line instructions from whole-process costs."""
    for depth in (1, 4, 8):
        k = f"path{depth}"
        for version in BUILDS:
            triplet = [r for r in rows if r["input"] == k and r["version"] == version]
            check(len(triplet) == 3 and {r["repeat"] for r in triplet} == {1, 2, 3}, "path repeats")
            check(all(0 <= r["to"] <= r["instructions"] for r in triplet), "span cost")
            ok = [r for r in triplet if r["status"] == 0]
            eligible = len(ok) == 3
            yield dict(
                version=version,
                input=k,
                successes=len(ok),
                process=median(r["instructions"] for r in ok) if eligible else None,
                low=min(r["to"] for r in ok) if eligible else None,
                symbol=median(r["to"] for r in ok) if eligible else None,
                high=max(r["to"] for r in ok) if eligible else None,
            )


def analyze(folder):
    check(hashed(ROOT / "factorial/boot.toml.in") == SPEC["bootstrap"], "changed build options")
    data = {k: json.loads((folder / (k + ".json")).read_bytes()) for k in BUILDS}
    behavior, profiles, diag = [], [], []
    points, seen = {}, {}
    for name, r in data.items():
        checks, matches = review(name, r, data["whole"])
        behavior.append(checks)
        diag.extend(matches)
        points[name], runs = read_runs(name, r, seen)
        profiles.extend(runs)
    pairs = list(contrasts(points))
    return dict(
        behavior=behavior,
        runs=profiles,
        diagnostics=diag,
        contrasts=pairs,
        summary=list(totals(pairs)),
        symbols_by_depth=list(path_symbols(profiles)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--output", type=Path, default=BASE / "results")
    a = p.parse_args()
    result = analyze(a.observed)
    for file, table in result.items():
        write(a.output / (file + ".csv"), table)
    for row in result["behavior"]:
        print(
            row["version"],
            row["changed"],
            "changed,",
            row["path"],
            "path,",
            row["direct_pairs"],
            "direct pairs",
        )
    for row in result["summary"]:
        if row["scope"] == "files":
            print(row)
