"""Run the untimed two-collector comparison on real rustc-perf invocations.

Use 'freeze' immediately after replay.py. Reuse the transfer scratch
directory for 'check' only after finishing all other tasks in it.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
from pathlib import Path

from assets import TARGET, sha256
from measure import details, install
from measure_keys import library
from rerun import stamp
from runner import (
    SUITE_DIGEST,
    VERSION_CONTROLS,
    capture,
    digest,
    env_for,
    fresh,
    measure,
)
from snapshots import save
from trees import verify_lab

from fusion_cases import parse
from fusion_results import matrix
from records import ROOT, check
from transfer_inputs import BASE, CARGO, LLVM, extension, selected
from transfer_results import read

PACK = "checked.tar.zst"


def freeze(source, probes, store):
    """Archive the installation used for the 16 untimed checks, verifying all binaries."""
    verify_lab(source)
    prior = read(probes / "checked.json")
    matrix(prior)
    path = store / PACK
    check(not path.exists() and not (store / "record.json").exists(), "snapshot exists")
    with fresh(source / "checker-snapshot") as temp:
        install(source / "source/build" / TARGET / "stage1", temp)
        check(details(temp) == prior["binaries"], "not the instrumented compiler")
        subprocess.run(["tar", "--zstd", "-cf", path, "-C", temp, "bin", "lib"], check=True)
    record = dict(binaries=prior["binaries"], sealed=stamp(), pack=sha256(path))
    save(store / "record.json", record)
    print("Checked installation", record, flush=True)


def final_call(argv, project, env, work):
    log = work / "walk.log"
    check(not log.exists() and "KS_COMPARE_SYMBOLS" not in env, "assertions before final call")
    start = stamp()
    proc = subprocess.run(
        argv,
        cwd=project,
        env=dict(env, KS_COMPARE_SYMBOLS=str(log)),
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=900,
    )
    return dict(
        started=start,
        finished=stamp(),
        status=proc.returncode,
        stderr=hashlib.sha256(proc.stderr).hexdigest(),
        records=[parse(line) for line in log.read_text().splitlines()] if log.exists() else [],
    )


def check_task(lab, root, task):
    env = env_for(lab, root)
    env.update(VERSION_CONTROLS, LD_LIBRARY_PATH=library(lab), CARGO_NET_OFFLINE="true")
    with fresh(root / "project-slot") as temporary:
        try:
            args, leaf = capture(lab, root, task, env, versioned=True, use_cargo_options=True)
            check(all(leaf["env"].get(k) == v for k, v in VERSION_CONTROLS.items()), "setup")
            request = dict(
                cargo_args=args,
                tool=leaf["tool"],
                controls=VERSION_CONTROLS,
                argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
            )
            result = measure(lab, root, task, leaf, 1, accumulated=True, inspect_final=final_call)
            return dict(phase="final", **request, **result)
        finally:
            for name in ("project", "leaf.json"):
                src = root / name
                if src.exists():
                    src.rename(temporary / name)


def inspect(lab, probes, store, output):
    check((lab / ".probe").read_text() == SUITE_DIGEST, "scratch directory")
    cpus = sorted(os.sched_getaffinity(0))
    check(len(cpus) == 1, "pin to a single CPU")
    tasks = selected() | extension()
    sources = {r["benchmark"] for r in tasks.values()}
    inputs = read(BASE / "inputs.json")
    check(inputs == {k: digest(lab / "benchmarks" / k) for k in sources}, "workload bytes")
    check(
        sha256(lab / "rustc") == sha256(ROOT / "replication/capture.py") == sha256(lab / "rustdoc"),
        "capture shim",
    )
    check(sha256(lab / "cargo-bin/bin/cargo") == CARGO, "Cargo")
    prior = read(probes / "checked.json")
    matrix(prior)
    marker = read(store / "record.json")
    package = store / PACK
    check(
        marker["pack"] == sha256(package) and marker["binaries"] == prior["binaries"], "wrong package"
    )
    output.mkdir(exist_ok=True, parents=True)
    with fresh(lab / "active") as root:
        sysroot = root / "sysroot"
        sysroot.mkdir()
        subprocess.run(["tar", "--zstd", "-xf", package, "-C", sysroot], check=True)
        check(details(sysroot) == marker["binaries"], "wrong unpacked compiler")
        for cell, task in sorted(tasks.items()):
            target = output / f"{cell}.json"
            fixed = dict(
                cell=cell,
                source=inputs[task["benchmark"]],
                cpu=cpus,
                cargo=CARGO,
                llvm=LLVM,
                **marker,
            )
            if target.exists():
                old = read(target)
                check(all(old[k] == v for k, v in fixed.items()), "changed task")
                continue
            try:
                result = check_task(lab, root, task)
            except (ValueError, subprocess.TimeoutExpired, OSError) as exc:
                print(stamp(), "interrupted or failed", cell, exc, flush=True)
                result = dict(phase="incomplete", failure=type(exc).__name__)
            save(target, dict(**fixed, **result))
            print(
                stamp(),
                cell,
                result.get("status", result["phase"]),
                len(result.get("records", [])),
                flush=True,
            )
        check(details(sysroot) == marker["binaries"], "compiler changed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "check"))
    for name in ("lab", "probes", "store"):
        p.add_argument(name, type=Path)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    args = [p.resolve() for p in (a.lab, a.probes, a.store)]
    if a.mode == "check":
        check(a.output is not None, "supply --output")
        args.append(a.output.resolve())
    check(
        all(
            not d.is_relative_to(ROOT)
            and not any(d.is_relative_to(q) for j, q in enumerate(args) if i != j)
            for i, d in enumerate(args)
        ),
        "separate locations outside repository",
    )
    if a.mode == "freeze":
        args[2].mkdir(exist_ok=True, parents=True)
        freeze(*args)
    else:
        inspect(*args)
