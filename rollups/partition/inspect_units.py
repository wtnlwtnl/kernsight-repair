"""Replay the serde_derive opt leaf on the CI builds of Rust #165244."""

from __future__ import annotations

import argparse
import gzip
import json
import os
from pathlib import Path

from assets import sha256
from prefetch import locked
from rerun import stamp
from runner import VERSION_CONTROLS, call, capture, digest, env_for, fresh, measure, setup, toolchain

from partition_results import (
    EVENT,
    MODES,
    PRINT,
    SOURCE,
    TASK,
    A,
    B,
    P,
    W,
    eligible,
    encoded,
    mono,
    original,
    phases,
    read,
    schedule,
    verify,
    versions,
)
from records import ROOT, check


def listed(root, leaf, mode):
    with fresh(root / "measurement") as work:
        (work / "out").mkdir()
        start = stamp()
        result = call(
            [root / "sysroot/bin/rustc", *leaf["args"], *MODES[mode], PRINT],
            root / "project",
            leaf["env"],
            limit=2700,
        )
        items = mono(result.stdout)
        _, status = eligible(items)
        print(stamp(), mode, status, flush=True)
        return dict(
            started=start,
            finished=stamp(),
            stdout=encoded(result.stdout),
            status=result.returncode,
            items=items,
        )


def save(rec, path):
    tmp = path.with_suffix(".writing")
    tmp.write_bytes(
        gzip.compress(json.dumps(rec, sort_keys=True, separators=(",", ":")).encode(), mtime=0)
    )
    tmp.replace(path)


def one(lab, folder, label, inputs, prefetch):
    path = folder / (label + ".json.gz")
    partial = folder / (label + ".partial.gz")
    if path.exists():
        verify(read(path), label)
        return False
    previous = read(partial) if partial.exists() else None
    if previous:
        verify(previous, label, False)
    known = original(label)
    print(stamp(), "stage", label, known["sha"], flush=True)
    with fresh(lab / "task") as root:
        sha = known["sha"]
        packages = toolchain(root, sha, known["archives"])
        env = env_for(lab, root)
        env.update(VERSION_CONTROLS)
        rustc = root / "sysroot/bin/rustc"
        cargo = lab / "cargo-bin/bin/cargo"
        if prefetch:
            locked(lab, rustc, inputs)
        compiler = call([rustc, "-vV"], root, env).stdout
        check(compiler == known["compiler"], "compiler mismatch")
        print(stamp(), "cargo", label, flush=True)
        args, leaf = capture(lab, root, TASK, env, versioned=True)
        rec = dict(
            event=EVENT,
            label=label,
            sha=sha,
            task=TASK,
            source=digest(lab / "benchmarks" / TASK["benchmark"]),
            archives=packages,
            compiler=compiler,
            cargo=call([cargo, "--version"], root, env).stdout.strip(),
            cargo_sha256=sha256(cargo),
            rustc=sha256(rustc),
            valgrind=call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
            cargo_args=args,
            argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
            tool=leaf["tool"],
            cpu=sorted(os.sched_getaffinity(0)),
            controls=VERSION_CONTROLS,
            options=MODES,
            print_flag=PRINT,
        )
        if previous:
            check(all(previous[k] == v for k, v in rec.items()), "interrupted setup differs")
            rec = previous
        else:
            rec.update(
                started=stamp(),
                runs=[],
                traces={mode: listed(root, leaf, mode) for mode in phases(label)},
            )
            rec.update(finished=stamp())
            verify(rec, label, False)
            save(rec, partial)
        if label in (P, B):
            for mode, rep in schedule()[len(rec["runs"]) :]:
                print(stamp(), "profile", label, mode, rep, flush=True)
                invocation = dict(leaf, args=leaf["args"] + MODES[mode])
                data = measure(lab, root, TASK, invocation, rep, timeout=10800)
                print(stamp(), "count", label, mode, rep, data["instructions"], flush=True)
                rec["runs"].append(dict(mode=mode, **data))
                rec["finished"] = stamp()
                verify(rec, label, False)
                save(rec, partial)
        verify(rec, label)
        partial.replace(path)
        print(stamp(), "complete", label, flush=True)
    return True


def run(lab, folder, which):
    check(not (lab.is_relative_to(ROOT) or folder.is_relative_to(ROOT)), "use external locations")
    check(not (lab.is_relative_to(folder) or folder.is_relative_to(lab)), "use separate directories")
    check(len(os.sched_getaffinity(0)) == 1, "use taskset -c with one CPU")
    folder.mkdir(parents=True, exist_ok=True)
    inputs = setup(lab, names={TASK["benchmark"]})
    check(inputs == {TASK["benchmark"]: SOURCE}, "unexpected source")
    prefetch = True
    for label in which:
        if one(lab, folder, label, inputs, prefetch):
            prefetch = False


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    labels = [A, W, *sorted(set(versions()) - {P, W, A, B}), P, B]
    p.add_argument("--versions", nargs="+", choices=labels, default=labels)
    a = p.parse_args()
    run(a.lab.resolve(), a.output.resolve(), a.versions)
