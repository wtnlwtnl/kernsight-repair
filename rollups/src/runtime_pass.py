"""Check both snapshots on explicitly declared run-pass inputs, paired to linked no-run cases."""

from __future__ import annotations

import argparse
import hashlib
import re
from collections import Counter
from pathlib import Path

from records import ROOT, check
from score import write
from ui_results import (
    BASE,
    EDITION,
    HERE,
    IGNORED_DIR,
    LABELS,
    LIBRARY,
    batches,
    case_name,
    evaluate,
    failure_comparison,
    pair,
    panic_files,
    panic_options,
    read,
    runtime,
)

PINS = BASE / "run_pass.json"
SEALED = "c28ed6e3a96b20a2a5ae4bc3b702f8795c913b2db99860d3e6cd7cf52b77916e"


def pinned_files():
    check(hashlib.sha256(PINS.read_bytes()).hexdigest() == SEALED, "run-pass roster changed")
    items = read(PINS)
    check(len(items) == 209 and set(items) <= set(read(HERE)["files"]), "wrong input files")
    check(all(re.fullmatch("[a-f0-9]{64}", h) for h in items.values()), "invalid case hash")
    check(not ((set(EDITION) | set(panic_files())) & set(items)), "run-fail overlap")
    return items


def has_directive(content):
    return any(line.strip() == b"//@ run-pass" for line in content.splitlines())


def verify_sources(directory):
    observed = {}
    for name in read(HERE)["files"]:
        data = (directory / name).read_bytes()
        if has_directive(data):
            observed[name] = hashlib.sha256(data).hexdigest()
    check(observed == pinned_files(), "changed success test code or missing directive")


def positive_batches():
    items = pinned_files()
    roster = {"run-pass-" + key: files for key, files in batches(sorted(items))}
    check(
        sorted(n for group in roster.values() for n in group) == sorted(items),
        "incomplete runtime batches",
    )
    return roster


def discovered_inputs():
    """The upstream directory marker suppresses discovery, before revision expansion."""
    return {name for name in pinned_files() if not name.startswith(IGNORED_DIR)}


def outcomes(folder, linked, builds):
    # The previous paired analysis checks the driver, link and original snapshots.
    original = list(pair(linked, builds, linked=True))
    names = discovered_inputs()
    trials = {case_name(row): row for row in original if row["file"] in names}
    check({r["file"] for r in trials.values()} == set(names), "unpaired files")
    roster = positive_batches()
    expected = {f"{title}-{batch}.json.gz" for title in LABELS for batch in roster}
    check({p.name for p in folder.glob("*.json.gz")} == expected, "incomplete run-pass series")
    options = panic_options(read(HERE))
    outcomes = {}
    failures = {}
    for label in LABELS:
        reference = read(linked / f"{label}-focused-0.json.gz")
        results = {}
        for batch, files in roster.items():
            item = read(folder / f"{label}-{batch}.json.gz")
            check(item["batch"] == batch and item["label"] == label, "incorrect run group")
            check(
                item["options"] == options and item["library"] == LIBRARY,
                "run-pass options or library differ",
            )
            check(
                all(
                    item[k] == reference[k]
                    for k in ("pack", "binaries", "harness", "helper", "inputs")
                ),
                "unmatched compiler or harness",
            )
            tested = evaluate(files, item["events"], item["status"])
            check(not set(tested) & set(results), "duplicated case")
            results.update(tested)
            for row in item["events"][1:-1]:
                if row["event"] == "failed":
                    failures[label, row["name"]] = row["output_sha256"]
        check(results.keys() == trials.keys(), "different revisions")
        outcomes[label] = results
    for key, previous in trials.items():
        yield dict(
            test=key,
            group=previous["group"],
            whole=previous["whole"],
            joint=previous["joint"],
            run_whole=outcomes["whole"][key],
            run_joint=outcomes["joint"][key],
            failure_output=failure_comparison(failures, key),
        )


def status(records):
    groups = Counter(
        (r["group"], r["whole"], r["joint"], r["run_whole"], r["run_joint"]) for r in records
    )
    for (group, a, b, c, d), n in sorted(groups.items()):
        yield dict(group=group, whole=a, joint=b, run_whole=c, run_joint=d, cases=n)


def selection(original, fail_controls, pass_controls):
    """Count distinct test revisions in each linked follow-up, without double counting."""
    initial = {case_name(r): r for r in original}
    check(len(initial) == len(original), "duplicate linked revision")
    seen = set()
    for name, records in (("fail", fail_controls), ("pass", pass_controls)):
        for row in records:
            key = row["test"]
            check(key in initial and key not in seen, "unpaired or repeated revision")
            check(all(row[k] == initial[key][k] for k in LABELS), "unmatched no-run results")
            seen.add(key)
        yield dict(
            selection=name,
            revisions=len(records),
            failed_both_no_run=sum(r["whole"] == r["joint"] == "failed" for r in records),
            passed_both_auto=sum(r["run_whole"] == r["run_joint"] == "ok" for r in records),
            different_status=sum(r["run_whole"] != r["run_joint"] for r in records),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "run_pass")
    p.add_argument("--builds", type=Path, default=ROOT / "repair/transfer/builds")
    p.add_argument("--linked", type=Path, default=BASE / "linked")
    p.add_argument("--output", type=Path, default=BASE / "results")
    args = p.parse_args()
    records = list(outcomes(args.observed, args.linked, args.builds))
    write(args.output / "run_pass.csv", records)
    write(args.output / "run_pass_summary.csv", list(status(records)))
    linked = list(pair(args.linked, args.builds, linked=True))
    failures = runtime(args.linked, args.builds, linked)
    failures += runtime(args.linked, args.builds, linked, "edition")
    write(args.output / "runtime_selection.csv", list(selection(linked, failures, records)))
    print(
        "Run-pass directives",
        len(pinned_files()),
        "discovered files",
        len(discovered_inputs()),
        "revisions",
        len(records),
        {
            k: dict(Counter(r[k] for r in records))
            for k in ("whole", "joint", "run_whole", "run_joint")
        },
    )
