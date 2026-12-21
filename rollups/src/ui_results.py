"""Verify and pair Rust compiletest event streams stripped of timings and machine paths."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from records import ROOT, check
from score import write

BASE = ROOT / "repair/ui"
HERE = BASE / "inputs.json"
LABELS = ("whole", "joint")
DIRECTORIES = ("lint/dead-code", "parser", "imports", "resolve", "macros")
FILES = (
    "attributes/show_spans_macros.rs",
    "proc-macro/mixed-site-span.rs",
    "feature-gates/feature-gate-move-trait.rs",
)
EXCLUDED = "parser/survive-peano-lesson-queue.rs"
IGNORED_DIR = "imports/issue-26873-multifile/"
LIBRARY = "9bb0a26d73c1a7cb573f797dfa0dab2cda5684aa2f703496966246338801d32a"
BATCH = 60
STATES = ("ok", "failed", "ignored")
PREFIX = "[ui] tests/ui/"


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def batches(files):
    for group in ("focused", *DIRECTORIES):
        names = [
            x for x in files if (x in FILES if group == "focused" else x.startswith(group + "/"))
        ]
        for i in range(0, len(names), BATCH):
            yield group.replace("/", "-") + "-" + str(i // BATCH), names[i : i + BATCH]


def stream(source):
    """Parse the official JSON messages. Store failure hashes, never the host's raw diagnostics."""
    rows = []
    lines = source.rstrip("\r\n").split("\n")
    trailer = lines and lines[-1].startswith("Some tests failed in compiletest suite=")
    if trailer:
        lines.pop()
    for s in lines:
        item = json.loads(s)
        name = item.get("name")
        if item["type"] == "test":
            check(name.startswith(PREFIX), "unexpected test path")
            rec = dict(name=name[len(PREFIX) :], event=item["event"])
            if item["event"] == "failed":
                raw = str((item.get("stdout"), item.get("message")))
                rec["output_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
        else:
            check(item["type"] == "suite", "unexpected event")
            rec = {
                k: v
                for k, v in item.items()
                if k in {"event", "test_count", "passed", "failed", "ignored", "filtered_out"}
            }
        rows.append(rec)
    check(not trailer or rows and rows[-1]["event"] == "failed", "unexpected failure trailer")
    return rows


def evaluate(files, events, code):
    start, end = events[0], events[-1]
    check(start["event"] == "started" and end["event"] in ("ok", "failed"), "missing endpoints")
    started = set()
    result = {}
    for row in events[1:-1]:
        k, op = row["name"], row["event"]
        if op == "started":
            check(k not in started and k not in result, "duplicate test")
            started.add(k)
        elif op == "timeout":
            check(k in started, "timeout on inactive test")
        else:
            check(k in started and op in STATES, "unpaired status")
            if op == "failed":
                check(
                    bool(re.fullmatch("[0-9a-f]{64}", row.get("output_sha256", ""))), "failure digest"
                )
            else:
                check("output_sha256" not in row, "digest on a passing or ignored case")
            started.remove(k)
            result[k] = op
    check(not started and len(result) == start["test_count"], "unfinished test")
    # The harness does not register any test under compiletest-ignore-dir.
    listed = {x for x in files if not x.startswith(IGNORED_DIR)}
    check({k.split("#", 1)[0] for k in result} == listed, "source roster")
    counts = Counter(result.values())
    for key in STATES:
        check(counts[key] == end["passed" if key == "ok" else key], "status count")
    good = not counts["failed"]
    check(good == (code == 0) == (end["event"] == "ok"), "suite returned wrong status")
    return result


def command(spec):
    TARGET = "x86_64-unknown-linux-gnu"
    args = [
        "--compile-lib-path={sysroot}/lib",
        "--run-lib-path={sysroot}/lib/rustlib/" + TARGET + "/lib",
        "--rustc-path={sysroot}/bin/rustc",
        "--rustdoc-path={sysroot}/bin/rustdoc",
        "--python=/usr/bin/python3",
        "--src-root={source}",
        "--src-test-suite-root={source}/tests/ui",
        "--build-root={work}",
        "--build-test-suite-root={work}/test/ui",
        "--sysroot-base={sysroot}",
        "--stage=1",
        "--stage-id=stage1-" + TARGET,
        "--mode=ui",
        "--suite=ui",
        "--cc=cc",
        "--cxx=c++",
        "--cflags=",
        "--cxxflags=",
        "--ar=ar",
        "--llvm-components=" + spec["components"],
        "--llvm-version=" + spec["llvm"],
        "--llvm-filecheck={llvm}/FileCheck",
        "--llvm-bin-dir={llvm}",
        "--channel=nightly",
        "--nightly-branch=main",
        "--git-merge-commit-email=unused",
        "--minicore-path={source}/tests/auxiliary/minicore.rs",
        "--jobs=1",
        "--host=" + TARGET,
        "--target=" + TARGET,
        "--cargo-path={stage0}/cargo",
        "--stage0-rustc-path={stage0}/rustc",
        "--run=never",
        "--force-rerun",
        "--exact",
    ]
    for side in ("host", "target"):
        args += [
            "--" + side + "-rustcflags=" + flag
            for flag in ("-Crpath", "-Cdebuginfo=0", "-Lnative={root}/native")
        ]
    return args


EDITION = {
    "macros/unreachable-arg.rs": "de5d7bd33e5e1d5f42314fa6a871018ec03712818734fc39e4eae19042e5f8b5",
    "macros/unreachable-format-args.rs": "7cc937bea7845a6cb2542c36a155f6432e9664f2724f7a851474c297d02fa8ca",
}


def panic_files():
    path = HERE.with_name("panics.json")
    check(
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "b3e3dee4ca05175cf55a9bfa9842f5d09f87bbdd9d4cabdf28d1579d40c0a86f",
        "expected runtime test list",
    )
    files = read(path)
    check(len(files) == 20 and files.keys() <= set(read(HERE)["files"]), "runtime subset")
    return files


def panic_options(spec):
    return ["--run=auto" if arg == "--run=never" else arg for arg in command(spec)]


def runtime(folder, builds, records, batch="panic"):
    check(batch in ("edition", "panic"), "unknown execution control")
    names = list(EDITION if batch == "edition" else panic_files())
    spec = read(HERE)
    trials = {case_name(r): r for r in records if r["file"] in names}
    values = {}
    for label in LABELS:
        run = read(folder / f"{label}-{batch}.json.gz")
        build = read(builds / f"{label}.json")
        paired = read(folder / f"{label}-focused-0.json.gz")
        check(
            run["batch"] == batch
            and run["label"] == label
            and run["pack"] == build["pack"]
            and run["binaries"] == build["binaries"]
            and run["options"] == panic_options(spec)
            and run.get("library") == paired.get("library")
            and all(run[f] == paired[f] for f in ("harness", "helper", "inputs")),
            "runtime settings",
        )
        values[label] = evaluate(names, run["events"], run["status"])
        check(values[label].keys() == trials.keys(), "unpaired runtime cases")
    return [
        dict(
            test=k,
            whole=row["whole"],
            joint=row["joint"],
            run_whole=values["whole"][k],
            run_joint=values["joint"][k],
        )
        for k, row in trials.items()
    ]


def failure_comparison(failures, key):
    """Only compare output for cases that failed under both compilers."""
    a, b = (failures.get((label, key)) for label in LABELS)
    if a and b:
        return "same" if a == b else "different"
    return ""


def pair(folder, builds, linked=False):
    source = read(HERE)
    menu = list(batches(source["files"]))
    check(sorted(x for _, names in menu for x in names) == sorted(source["files"]), "menu")
    expected = {f"{label}-{k}.json.gz" for label in LABELS for k, _ in menu}
    expected.update(f"{label}-{kind}.json.gz" for label in LABELS for kind in ("panic", "edition"))
    check({p.name for p in folder.glob("*.json.gz")} == expected, "incomplete case set")
    seen = {}
    tools = set()
    failures = {}
    for label in LABELS:
        build = read(builds / f"{label}.json")
        check(build["label"] == label, "compiler label")
        complete = {}
        for k, files in menu:
            item = read(folder / f"{label}-{k}.json.gz")
            check(item["batch"] == k and item["label"] == label, "foreign run")
            check(
                item["pack"] == build["pack"] and item["binaries"] == build["binaries"],
                "binary drift",
            )
            check(item["inputs"] == hashlib.sha256(HERE.read_bytes()).hexdigest(), "input drift")
            check(item["options"] == command(source), "changed UI invocation")
            check(item.get("library") == (LIBRARY if linked else None), "source link mismatch")
            tools.add((item["harness"], item["helper"], tuple(item["options"])))
            data = evaluate(files, item["events"], item["status"])
            check(not (set(complete) & set(data)), "duplicated name")
            complete.update(data)
            for row in item["events"][1:-1]:
                if row["event"] == "failed":
                    failures[label, row["name"]] = row["output_sha256"]
        seen[label] = complete
    check(len(tools) == 1, "different tools or options")
    check(seen["whole"].keys() == seen["joint"].keys(), "unmatched revisions")
    for k, v in sorted(seen["whole"].items()):
        name, _, rev = k.partition("#")
        group = next((g for g in DIRECTORIES if name.startswith(g + "/")), "focused")
        other = seen["joint"][k]
        yield dict(
            group=group,
            file=name,
            revision=rev,
            whole=v,
            joint=other,
            failure_output=failure_comparison(failures, k),
            new_failure=int(v != "failed" and other == "failed"),
            change=int(v != other),
        )


def case_name(r):
    return r["file"] + ("#" + r["revision"] if r["revision"] else "")


def cross_check(plain, linked, extra, enabled):
    """Pair all four conditions without choosing a favorable outcome for a revision."""
    tests = {r["test"]: r for r in extra}
    matched = {r["test"]: r for r in enabled}
    check(
        len(extra) == len(tests) == len(enabled) and matched.keys() == tests.keys(),
        "different execution controls",
    )
    counts = Counter()
    seen = set()
    for a, b in zip(plain, linked, strict=True):
        key = case_name(a)
        check(case_name(b) == key and key not in seen, "revision pairing")
        seen.add(key)
        for label in LABELS:
            before = after = "not_run"
            if key in tests:
                check(
                    a[label] == tests[key][label] and b[label] == matched[key][label],
                    "execution control not paired with the initial pass",
                )
                before = tests[key]["run_" + label]
                after = matched[key]["run_" + label]
            counts[label, a[label], b[label], before, after] += 1
    check(tests.keys() <= seen, "unknown execution control")
    return [
        dict(label=name, no_link=x, linked=y, no_link_auto=p, linked_auto=q, cases=n)
        for (name, x, y, p, q), n in sorted(counts.items())
    ]


def summarize(records):
    for group in ("all", "focused", *DIRECTORIES):
        subset = [r for r in records if group == "all" or r["group"] == group]
        check(subset, "empty group")
        yield dict(
            group=group,
            files=len({r["file"] for r in subset}),
            cases=len(subset),
            **{
                f"{label}_{s}": sum(r[label] == s for r in subset) for label in LABELS for s in STATES
            },
            new_failures=sum(r["new_failure"] for r in subset),
            transitions=sum(r["change"] for r in subset),
            same_failure_text=sum(r["failure_output"] == "same" for r in subset),
            different_failure_text=sum(r["failure_output"] == "different" for r in subset),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--builds", type=Path, default=ROOT / "repair/transfer/builds")
    p.add_argument("--linked", type=Path, default=BASE / "linked")
    p.add_argument("--output", type=Path, default=BASE / "results")
    args = p.parse_args()
    records = list(pair(args.observed, args.builds))
    summary = list(summarize(records))
    extra = runtime(args.observed, args.builds, records)
    write(args.output / "runtime.csv", extra)
    edition = runtime(args.observed, args.builds, records, "edition")
    write(args.output / "editions.csv", edition)
    print(
        "Runtime controls",
        {k: dict(Counter(r[k] for r in extra)) for k in ("whole", "joint", "run_whole", "run_joint")},
    )
    write(args.output / "cases_by_revision.csv", records)
    write(args.output / "summary.csv", summary)
    print(summary[0])
    linked = list(pair(args.linked, args.builds, linked=True))
    linked_extra = runtime(args.linked, args.builds, linked)
    visible = list(summarize(linked))
    plain = read(args.observed / "whole-focused-0.json.gz")
    control = read(args.linked / "whole-focused-0.json.gz")
    check(
        all(control[k] == plain[k] for k in ("inputs", "helper", "harness", "options")),
        "changed test harness",
    )
    transitions = []
    for a, b in zip(records, linked, strict=True):
        check(all(a[k] == b[k] for k in ("group", "file", "revision")), "different case menus")
        for label in LABELS:
            if a[label] != b[label]:
                transitions.append(
                    dict(
                        label=label,
                        file=a["file"],
                        revision=a["revision"],
                        original=a[label],
                        linked=b[label],
                    )
                )
    edition_linked = runtime(args.linked, args.builds, linked, "edition")
    write(
        args.output / "conditions.csv",
        cross_check(records, linked, extra + edition, linked_extra + edition_linked),
    )
    write(args.output / "editions_linked.csv", edition_linked)
    for x in [edition, edition_linked]:
        check(
            {r["test"] for r in x}
            == {n + "#edition_" + e for e in ("2015", "2021") for n in EDITION},
            "edition revisions",
        )
        print(
            "Edition controls",
            {k: dict(Counter(r[k] for r in x)) for k in ("whole", "joint", "run_whole", "run_joint")},
        )
    write(args.output / "runtime_linked.csv", linked_extra)
    write(args.output / "cases_linked.csv", linked)
    write(args.output / "summary_linked.csv", visible)
    counts = Counter((row["label"], row["original"], row["linked"]) for row in transitions)
    # Keep the table schema usable even if every case retains its status.
    write(
        args.output / "path_changes.csv",
        [
            dict(label=label, original=a, linked=b, cases=counts[label, a, b])
            for label in LABELS
            for a in STATES
            for b in STATES
            if a != b
        ],
    )
    print("Linked", visible[0])
    print(
        "Linked runtime controls",
        {
            k: dict(Counter(r[k] for r in linked_extra))
            for k in ("whole", "joint", "run_whole", "run_joint")
        },
    )
    print("Path changes", dict(counts))
