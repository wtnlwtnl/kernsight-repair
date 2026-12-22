"""Native timing for fixed, prebuilt #165760 compilers. See PLAN.md for the protocol."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import resource
import subprocess
import time
from pathlib import Path

from assets import sha256
from inputs import sources
from measure import details, workspace
from rerun import stamp
from snapshots import expected

from native_results import (
    GROUPS,
    LLVM,
    SECOND_SEED,
    SIZE,
    block,
    load,
    specification,
    verify,
    verify_block,
)
from records import ROOT, check


def save(path, d):
    part = path.with_suffix(".writing")
    part.write_bytes(
        gzip.compress(json.dumps(d, separators=(",", ":"), sort_keys=True).encode(), mtime=0)
    )
    part.replace(path)


def material(inputs, commands):
    content = {}
    generated = sources()
    for task, c in commands.items():
        name = c["argv"][-1]
        check(name == Path(name).name and name.endswith(".rs"), "input path")
        blob = generated[task] if task.startswith("path") else (inputs / name).read_bytes()
        check(hashlib.sha256(blob).hexdigest() == c["sha256"], "wrong benchmark")
        content[task] = blob
    return content


def verify_outcome(key, path):
    if key.startswith("path"):
        # rustc exits after parsing, before any output pass.
        return True
    filename = {
        "hello_opt": "helloworld",
        "hello_debug": "helloworld",
        "derive_doc": "doc/derive.json",
        "unused": "libissue_43572_unused_uses.rmeta",
    }[key]
    product = path / filename
    return product.is_file() and (key == "unused" or product.stat().st_size > 0)


def invoke(root, commands, content, env, task, role):
    c = commands[task]
    with workspace(root / "task") as path:
        active = root / "active"
        parked = root / role
        check(not active.exists() and parked.is_dir(), "package not parked")
        (path / c["argv"][-1]).write_bytes(content[task])
        parked.rename(active)
        try:
            args = [active / "bin" / c["tool"], *c["argv"]]
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.perf_counter_ns()
            proc = subprocess.run(
                args, cwd=path, env=env, capture_output=True, stdin=subprocess.DEVNULL
            )
            elapsed = time.perf_counter_ns() - start
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
        finally:
            active.rename(parked)
        ok = verify_outcome(task, path)
        digest = None
        if proc.returncode or not ok:
            digest = hashlib.sha256(proc.stdout + b"\0" + proc.stderr).hexdigest()
        return dict(
            task=task,
            role=role,
            status=proc.returncode,
            output=ok,
            failure=digest,
            elapsed_ns=elapsed,
            user_us=round(1e6 * (after.ru_utime - before.ru_utime)),
            system_us=round(1e6 * (after.ru_stime - before.ru_stime)),
        )


def run_block(root, spec, content, env, n, warmup=False):
    row = dict(number=n, started=stamp(), runs=[])
    followup = spec["seed"] == SECOND_SEED
    for task, role in block(n, warmup=warmup, followup=followup):
        row["runs"].append(invoke(root, spec["commands"], content, env, task, role))
    row["ended"] = stamp()
    verify_block(row, n, warmup, followup=followup)
    return row


def run(a):
    cpu = sorted(os.sched_getaffinity(0))
    check(len(cpu) == 1, "select one CPU for driver and children")
    check(
        not a.lab.is_relative_to(ROOT)
        and not a.destination.is_relative_to(ROOT)
        and not a.destination.is_relative_to(a.lab),
        "use separate scratch locations",
    )
    a.destination.parent.mkdir(parents=True, exist_ok=True)
    a.lab.mkdir(parents=True, exist_ok=True)
    check(not a.destination.exists(), "completed timings already present")
    spec = specification(load(a.original / "whole.json"), a.builds, a.fusion[0] if a.fusion else None)
    content = material(a.inputs, spec["commands"])
    library = a.llvm / "libLLVM.so.23.1-rust-1.102.0-nightly"
    check(
        sha256(library) == LLVM
        and (a.llvm / "libLLVM-23-rust-1.102.0-nightly.so").resolve() == library.resolve(),
        "wrong LLVM",
    )
    current = a.destination.with_suffix(".partial.gz")
    data = dict(spec=spec, cpu=cpu, sessions=[], blocks=[])
    if current.exists():
        data = load(current)
        check(cpu == data["cpu"], "changed CPU")
        verify(data, spec, False)
    with workspace(a.lab / "job") as root:
        for sub in ("home", "tmp"):
            (root / sub).mkdir()
        env = dict(
            PATH="/usr/bin:/bin",
            LD_LIBRARY_PATH=str(a.llvm),
            LC_ALL="C",
            TZ="UTC",
            TMPDIR=str(root / "tmp"),
            HOME=str(root / "home"),
        )
        for role, label in spec["roles"].items():
            info = spec["builds"][label]
            folder = a.fusion[1] if label == "fuse" else a.packages
            pack = folder / (label + ".tar.zst")
            check(info["tree"] == expected(label) and sha256(pack) == info["pack"], "build origin")
            where = root / role
            where.mkdir()
            subprocess.run(["tar", "--zstd", "-xf", pack, "-C", where], check=True)
            check(details(where) == info["binaries"], "package files")
        print(stamp(), "warm-up", flush=True)
        session = dict(
            started=stamp(),
            load=a.load,
            system=platform.system(),
            kernel=platform.release(),
            arch=platform.machine(),
            initial_block=len(data["blocks"]),
            clock_resolution_ns=round(1e9 * time.get_clock_info("perf_counter").resolution),
            warmup=[run_block(root, spec, content, env, i, True) for i in (0, 1)],
        )
        data["sessions"].append(session)
        save(current, data)
        for n in range(len(data["blocks"]), SIZE * GROUPS):
            row = run_block(root, spec, content, env, n)
            row["session"] = len(data["sessions"]) - 1
            data["blocks"].append(row)
            save(current, data)
            print(
                stamp(),
                "block",
                n + 1,
                "failures",
                sum(t["failure"] is not None for t in row["runs"]),
                flush=True,
            )
        for role, label in spec["roles"].items():
            check(details(root / role) == spec["builds"][label]["binaries"], "installation changed")
        check(sorted(os.sched_getaffinity(0)) == cpu, "CPU changed")
    verify(data, spec)
    current.replace(a.destination)
    print(stamp(), "complete", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("inputs", "llvm", "builds", "packages", "original", "lab", "destination"):
        p.add_argument(k, type=lambda s: Path(s).resolve())
    p.add_argument(
        "--load", required=True, choices=("no-other-study-job", "other-job-on-separate-cpu")
    )
    p.add_argument(
        "--fusion",
        type=lambda s: Path(s).resolve(),
        nargs=2,
        metavar=("BUILDS", "PACKAGES"),
        help="select the separate follow-up with the Fuse records and archive",
    )
    run(p.parse_args())
