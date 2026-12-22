"""Profile one consumer against nine prebuilt libraries on a fixed later version of Rust."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from assets import sha256
from measure import system, workspace
from rerun import stamp
from snapshots import save
from versions import all_files, compile_versions, identify, prepare

from fusion_cases import parse
from records import ROOT, check
from scaling_inputs import (
    ANSWER,
    BINARY,
    LABELS,
    LIBRARY,
    LOCK,
    VGCMD,
    consumer,
    library,
    sequence,
    sha,
)


def invoke(command, root, env):
    return subprocess.run(
        command, cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=900
    )


def tool(root, lab, version):
    dest = root / "compiler"
    shutil.copytree(lab / ("version-" + version), dest, copy_function=os.link)
    return dest / "bin/rustc"


def prep_dependency(root, lab, env, cell):
    data = library(cell["family"], cell["amount"])
    (root / "payload.rs").write_bytes(data)
    r = invoke([tool(root, lab, "base"), *LIBRARY], root, env)
    check(r.returncode == 0 and not r.stderr and not r.stdout, "library failed")
    artifact = root / "libpayload.rlib"
    check(artifact.stat().st_size > 0, "library not produced")
    return artifact


def trial(lab, artifact, folder, version, mode):
    command = consumer(mode)
    with workspace(folder / "work") as root:
        compiler = tool(root, lab, version)
        (root / "main.rs").write_bytes(BINARY)
        os.link(artifact, root / "libpayload.rlib")
        env = system(lab)
        checked = version == "checked"
        log = root / "reported"
        prefix = []
        if checked:
            env["KS_COMPARE_SYMBOLS"] = str(log)
        else:
            prefix = [lab / "vg/usr/bin/valgrind", *VGCMD]
        check((not prefix) == checked, "wrong compiler mode")
        start = stamp()
        r = invoke([*prefix, compiler, *command], root, env)
        record = dict(
            version=version,
            started=start,
            ended=stamp(),
            status=r.returncode,
            stdout=sha(r.stdout),
            stderr=sha(r.stderr),
        )
        if r.returncode:
            print(stamp(), version, mode, "exit", r.returncode, r.stderr[-500:], flush=True)
            return record
        if checked:
            record["rows"] = (
                [parse(line) for line in log.read_text().splitlines()] if log.is_file() else []
            )
            check(not (root / "counter").exists(), "checker was profiled")
        else:
            check(not log.exists(), "logging while profiling")
            summary = [
                int(line.split()[1])
                for line in (root / "counter").read_text().splitlines()
                if line.startswith("summary: ")
            ]
            totals = [
                int(k.replace(b",", b"")) for k in re.findall(rb"I\s+refs:\s+([\d,]+)", r.stderr)
            ]
            check(len(summary) == 1 and summary == totals and summary[0] > 0, "profiler counters")
            record["instructions"] = summary[0]
        artifact_path = root / ("main" if mode == "link" else "main.o")
        record["bytes"] = artifact_path.stat().st_size
        record["product"] = sha256(artifact_path)
        if mode == "link":
            exe = invoke([artifact_path], root, system(lab))
            record["execution"] = dict(
                status=exe.returncode, stdout=sha(exe.stdout), stderr=sha(exe.stderr)
            )
            record["accepted"] = exe.returncode == 0 and exe.stdout == ANSWER and not exe.stderr
        return record


def batch(lab, output, cpu, slot, builds):
    os.sched_setaffinity(0, {cpu})
    env = system(lab)
    jobs = [(cell, mode, order) for cell, mode, order in sequence() if cell["slot"] == slot]
    for cell in [c for c, mode, _ in jobs if mode == "link"]:
        group = [(mode, order) for c, mode, order in jobs if c == cell]
        with workspace(lab / f"task-{slot}") as folder:
            with workspace(folder / "preparation") as root:
                artifact = None
                digest = None
                for mode, order in group:
                    path = output / ("obs-" + cell["id"] + "-" + mode + ".json")
                    header = dict(
                        cell=cell,
                        mode=mode,
                        builds=builds,
                        library=LIBRARY,
                        argv=consumer(mode),
                        collector=VGCMD,
                        cpu=cpu,
                        main=sha(BINARY),
                    )
                    if path.is_file():
                        before = json.loads(path.read_bytes())
                        check(
                            all(before[k] == v for k, v in header.items()),
                            "different prior invocation",
                        )
                        check(digest is None or digest == before["rlib"], "different dependency")
                        digest = before["rlib"]
                        continue
                    print(stamp(), cell["id"], mode, cpu, flush=True)
                    if artifact is None:
                        artifact = prep_dependency(root, lab, env, cell)
                        check(
                            digest is None or digest == sha256(artifact),
                            "changed dependency at resume",
                        )
                        digest = sha256(artifact)
                    sample = []
                    for version in ["checked", *order]:
                        try:
                            row = trial(lab, artifact, folder, version, mode)
                        except subprocess.TimeoutExpired as failure:
                            row = dict(
                                version=version,
                                status="timeout",
                                stderr=hashlib.sha256(failure.stderr or b"").hexdigest(),
                            )
                        sample.append(row)
                        print(
                            stamp(),
                            cell["id"],
                            mode,
                            version,
                            row.get("instructions", row["status"]),
                            flush=True,
                        )
                    check(sha256(artifact) == digest, "library drift")
                    save(path, dict(**header, rlib=digest, runs=sample))


def measure(lab, out, cpus):
    records = {
        label: json.loads((out / "builds" / (label + ".json")).read_bytes()) for label in LABELS
    }
    sigs = {label: record["binaries"] for label, record in records.items()}

    def check_installed():
        for label, record in records.items():
            check(record["files"] == all_files(lab / ("version-" + label)), "snapshot drift")

    check_installed()
    folder = out / "observations"
    folder.mkdir(exist_ok=True)
    partitions = list(sorted({c["slot"] for c, _, _ in sequence()}))

    def worker(i):
        for k in partitions[i :: len(cpus)]:
            batch(lab, folder, cpus[i], k, sigs)

    os.sched_setaffinity(0, set(cpus))
    with ThreadPoolExecutor(max_workers=len(cpus)) as pool:
        list(pool.map(worker, range(len(cpus))))
    check_installed()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--archives", type=Path)
    p.add_argument("--cpus", type=int, nargs="+", required=True)
    p.add_argument("--phase", choices=("audit", "build", "all"), default="all")
    a = p.parse_args()
    lab, out = a.lab.resolve(), a.output.resolve()
    check(
        not (out.is_relative_to(ROOT) or out.is_relative_to(lab) or lab.is_relative_to(out)),
        "separate external paths",
    )
    check(
        len(set(a.cpus)) == len(a.cpus) and set(a.cpus) <= os.sched_getaffinity(0),
        "select distinct available CPUs",
    )
    prepare(lab, a.archives)
    if a.phase == "audit":
        state, _ = identify(lab)
        check(state == json.loads(LOCK.read_bytes()), "changed trees or fixture")
    else:
        compile_versions(lab, out, a.cpus)
        if a.phase == "all":
            measure(lab, out, a.cpus)
    print(stamp(), "scaling phase complete", a.phase, flush=True)
