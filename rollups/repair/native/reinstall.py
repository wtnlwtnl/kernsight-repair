"""Run a separate installation-order control using the original invocation driver."""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

from assets import sha256
from measure import details, workspace
from rerun import stamp
from run import invoke, material, save
from snapshots import expected

from install_results import INSTALL, design, schedule, verify, verify_set
from native_results import LLVM, SECOND_NAMES, load
from records import ROOT, check


def run_set(root, a, spec, content, i, session):
    order = INSTALL[i]
    record = dict(install=i, order=order, session=session, started=stamp())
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
    for role in order:
        label = SECOND_NAMES[role]
        info = spec["builds"][label]
        folder = a.fusion_packs if label == "fuse" else a.packages
        pack = folder / (label + ".tar.zst")
        check(info["tree"] == expected(label) and sha256(pack) == info["pack"], "build origin")
        path = root / role
        path.mkdir()
        subprocess.run(["tar", "--zstd", "-xf", pack, "-C", path], check=True)
        check(details(path) == info["binaries"], "package files")
    for phase, n in (("warmup", 2), ("blocks", 4)):
        record[phase] = []
        for b in range(n):
            block = dict(number=b, started=stamp(), runs=[])
            for task, role in schedule(i, b, warmup=phase == "warmup"):
                block["runs"].append(invoke(root, spec["commands"], content, env, task, role))
            block["ended"] = stamp()
            record[phase].append(block)
    record["binaries"] = {role: details(root / role) for role in order}
    record["ended"] = stamp()
    verify_set(record, i, spec)
    return record


def run(a):
    cpu = sorted(os.sched_getaffinity(0))
    check(len(cpu) == 1, "pin driver to one CPU")
    check(
        not a.lab.is_relative_to(ROOT)
        and not a.destination.is_relative_to(ROOT)
        and not a.destination.is_relative_to(a.lab),
        "separate scratch locations",
    )
    a.destination.parent.mkdir(exist_ok=True, parents=True)
    a.lab.mkdir(parents=True, exist_ok=True)
    check(not a.destination.exists(), "completed timings already present")
    spec = design(a.original, a.builds, a.fusion_builds)
    content = material(a.inputs, spec["commands"])
    library = a.llvm / "libLLVM.so.23.1-rust-1.102.0-nightly"
    check(
        sha256(library) == LLVM
        and (a.llvm / "libLLVM-23-rust-1.102.0-nightly.so").resolve() == library.resolve(),
        "wrong LLVM",
    )
    current = a.destination.with_suffix(".partial.gz")
    data = dict(spec=spec, cpu=cpu, sessions=[], sets=[])
    if current.exists():
        data = load(current)
        check(cpu == data["cpu"], "changed CPU")
        verify(data, spec, False)
    session = len(data["sessions"])
    data["sessions"].append(
        dict(started=stamp(), initial_install=len(data["sets"]), load="no-other-study-job")
    )
    save(current, data)
    for i in range(len(data["sets"]), len(INSTALL)):
        with workspace(a.lab / "job") as root:
            record = run_set(root, a, spec, content, i, session)
        check(sorted(os.sched_getaffinity(0)) == cpu, "CPU changed")
        data["sets"].append(record)
        save(current, data)
        failures = sum(
            t["failure"] is not None
            for phase in ("warmup", "blocks")
            for row in record[phase]
            for t in row["runs"]
        )
        print(stamp(), "installation", i + 1, "failures", failures, flush=True)
    verify(data, spec)
    current.replace(a.destination)
    print(stamp(), "complete", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in (
        "inputs",
        "llvm",
        "builds",
        "packages",
        "original",
        "lab",
        "destination",
        "fusion_builds",
        "fusion_packs",
    ):
        p.add_argument(k, type=lambda s: Path(s).resolve())
    run(p.parse_args())
