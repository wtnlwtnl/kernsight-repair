"""Compare the measured Fuse binary and Joint in Rust's pinned compiletest harness."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from records import ROOT, check
from runtime_pass import positive_batches
from score import write
from ui_results import (
    BASE,
    EDITION,
    HERE,
    LIBRARY,
    STATES,
    batches,
    command,
    evaluate,
    panic_files,
    panic_options,
    read,
)

FOLDER = ROOT / "repair/fusion"


def menu(spec):
    for label, files in batches(spec["files"]):
        yield "compile", label, files
    for key, files in positive_batches().items():
        yield "positive", key, files
    yield "panic", "panic", list(panic_files())
    yield "edition", "edition", list(EDITION)


def outcomes(record, batch, names, binary, options, driver):
    check(record["batch"] == batch and record["label"] == binary["label"], "batch or label")
    check(record["options"] == options and record["library"] == LIBRARY, "compiletest arguments")
    check(all(record[k] == binary[k] for k in ("binaries", "pack")), "compiled version")
    check(all(record[k] == driver[k] for k in ("helper", "harness", "inputs")), "harness changed")
    results = evaluate(names, record["events"], record["status"])
    failures = {
        r["name"]: r["output_sha256"] for r in record["events"][1:-1] if r["event"] == "failed"
    }
    return results, failures


def pair(old, new, labels=("joint", "fuse")):
    a, f = old
    b, g = new
    check(a.keys() == b.keys(), "unpaired test revisions")
    for case in sorted(a):
        yield dict(
            test=case,
            **{labels[0]: a[case], labels[1]: b[case]},
            changed=int(a[case] != b[case]),
            added_failure=int(a[case] != "failed" and b[case] == "failed"),
            failure_digest=("same" if f[case] == g[case] else "different")
            if case in f and case in g
            else "",
        )


def compare(folder, builds):
    before = read(ROOT / "repair/transfer/builds/joint.json")
    after = read(builds / "fuse.json")
    check((before["label"], after["label"]) == ("joint", "fuse"), "paired builds")
    check(after["tree"] == read(FOLDER / "inputs.json")["builds"]["fuse"]["tree"], "wrong edit")
    check(after["binaries"] != before["binaries"], "identical binaries")
    return compare_pair(before, after, folder)


def compare_pair(before, after, folder, previous_folder=None):
    spec = read(HERE)
    labels = (before["label"], after["label"])
    check(labels in (("joint", "fuse"), ("fuse", "inline")), "unsupported pair")
    check((labels[0] == "joint") == (previous_folder is None), "harness source")
    common = read(BASE / "linked/joint-focused-0.json.gz")
    matched = []
    expected = set()
    counts = Counter()
    for mode, batch, names in menu(spec):
        options = command(spec) if mode == "compile" else panic_options(spec)
        stem = "run_pass" if mode == "positive" else "linked"
        source = previous_folder or BASE / stem
        previous = read(source / f"{labels[0]}-{batch}.json.gz")
        path = folder / f"{labels[1]}-{batch}.json.gz"
        expected.add(path.name)
        a = outcomes(previous, batch, names, before, options, common)
        b = outcomes(read(path), batch, names, after, options, common)
        for r in pair(a, b, labels):
            matched.append(dict(mode=mode, batch=batch, **r))
            counts[mode, r["test"]] += 1
    check(expected == {f.name for f in folder.glob("*.json.gz")}, "unexpected cases")
    check(
        all(n == 1 and ("compile", k) in counts for (m, k), n in counts.items()), "revision overlap"
    )
    return matched


def summarize(rows, labels=("joint", "fuse")):
    for mode in ("compile", "positive", "panic", "edition"):
        subset = [r for r in rows if r["mode"] == mode]
        check(subset, "empty comparison")
        yield dict(
            mode=mode,
            revisions=len(subset),
            files=len({r["test"].split("#")[0] for r in subset}),
            **{f"{v}_{s}": sum(r[v] == s for r in subset) for v in labels for s in STATES},
            changed=sum(r["changed"] for r in subset),
            added_failures=sum(r["added_failure"] for r in subset),
            same_output=sum(r["failure_digest"] == "same" for r in subset),
            different_output=sum(r["failure_digest"] == "different" for r in subset),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cases", type=Path, default=FOLDER / "ui")
    p.add_argument("--builds", type=Path, default=FOLDER / "builds")
    p.add_argument("--output", type=Path, default=FOLDER / "results")
    q = p.parse_args()
    records = compare(q.cases, q.builds)
    result = list(summarize(records))
    write(q.output / "fusion_ui.csv", records)
    write(q.output / "fusion_ui_summary.csv", result)
    for row in result:
        print(row)
