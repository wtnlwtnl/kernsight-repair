"""Measure both choices, P and W, in a separate controlled CI experiment."""

from __future__ import annotations

import argparse
import json
import os
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, unpack
from prefetch import locked
from rerun import stamp
from runner import (
    VERSION_CONTROLS,
    call,
    capture,
    digest,
    env_for,
    fresh,
    measure,
    resource,
    setup,
    toolchain,
)

from confirmation_inputs import HERE, LEGACY, ORDER
from records import ROOT, check, rows
from transport import verified

LEGACY_URL = (
    "https://codeload.github.com/rust-lang/rustc-perf/tar.gz/e2e8e73dc65fc806e01e9aecba6dff19442b6832"
)
LEGACY_SHA = "a420e7255fea5808a5d503deaaef54cd18d906eb6b524577c8b4910b9b2f2d16"


def menu():
    return list(rows(HERE / "menu.csv"))


def prepare(lab, record, prefetch):
    names = {r["benchmark"] for r in menu()} - {LEGACY}
    sources = setup(lab, names=names)
    archive = resource(lab / "legacy.tgz", LEGACY_URL, LEGACY_SHA)
    path = lab / "benchmarks" / LEGACY
    if not path.is_dir():

        def want(p):
            if len(p) > 4 and p[1:4] == ("collector", "compile-benchmarks", LEGACY):
                return Path(*p[3:])

        unpack(archive, lab / "benchmarks", want)
    sources[LEGACY] = digest(path)
    check(all((lab / "benchmarks" / n / "Cargo.lock").is_file() for n in sources), "missing lockfile")
    original = HERE / "inputs.json"
    if record and not original.exists():
        original.write_text(json.dumps(sources, sort_keys=True, indent=2) + "\n")
    check(json.loads(original.read_bytes()) == sources, "source digest")
    check(
        all(
            sources.get(k, v) == v
            for k, v in json.loads((ROOT / "replication/inputs.json").read_bytes()).items()
        ),
        "input mismatch across studies",
    )
    if prefetch:
        locked(lab, prefetch, sources)
    return sources


def shim(lab, workers):
    driver = (ROOT / "replication/capture.py").read_text()
    if workers == 4:
        check(driver.count('"-Zthreads=1", ') == 1, "legacy capture edit")
        driver = driver.replace('"-Zthreads=1", ', "")
    for name in ("rustc", "rustdoc"):
        (lab / name).write_text(driver)
        (lab / name).chmod(0o700)


def write(path, obj):
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(obj, sort_keys=True, indent=2) + "\n")
    partial.replace(path)


def run_key(lab, root, info, row, output, inputs):
    name = str(info["event"]) + "-" + info["role"] + "-" + row["cell"]
    dest = output / (name + ".json")
    progress = output / (name + ".progress")
    env = env_for(lab, root)
    env.update(VERSION_CONTROLS, CARGO_NET_OFFLINE="true")
    args, leaf = capture(lab, root, row, env)
    workers = int(row["local_workers"])
    check(
        [v for v in leaf["args"] if v.startswith("-Zthreads=")] == ["-Zthreads=" + str(workers)],
        "worker count",
    )
    check(
        digest(lab / "benchmarks" / row["benchmark"]) == inputs[row["benchmark"]],
        "benchmark modified",
    )
    rec = dict(
        **info,
        cell=int(row["cell"]),
        input=row["benchmark"],
        source=inputs[row["benchmark"]],
        cargo_args=args,
        tool=leaf["tool"],
        argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
        controls=VERSION_CONTROLS,
        accumulated=True,
    )
    runs = []
    if progress.exists():
        existing = json.loads(progress.read_bytes())
        runs = existing.pop("runs")
        check(
            existing == rec and [x["repeat"] for x in runs] == list(range(1, len(runs) + 1)),
            "partial record changed",
        )
    rec["runs"] = runs
    for rep in range(1 + len(runs), 4):
        x = measure(lab, root, row, leaf, rep, accumulated=True, timeout=10800)
        rec["runs"].append(x)
        write(progress, rec)
        print(stamp(), name, rep, x["instructions"], flush=True)
    verified(rec, row, info["role"], info["position"], inputs, True)
    progress.replace(dest)
    with TemporaryDirectory(dir=root) as old:
        for entry in ("project", "leaf.json"):
            (root / entry).rename(Path(old) / entry)


def run_role(lab, output, group, inputs, role, pos, record, *, archive_dir=HERE / "observations"):
    n = int(group[0]["event"])
    sha = group[0]["sha_" + role]
    expected = None
    pending = []
    for row in group:
        name = f"{n}-{role}-{row['cell']}.json"
        check(row["sha_" + role] == sha, "different source")
        if not record:
            expected = json.loads((archive_dir / name).read_bytes())["archives"]
        if (output / name).is_file():
            old = json.loads((output / name).read_bytes())
            verified(old, row, role, pos, inputs, True)
            check(expected is None or old["archives"] == expected, "different archives")
            expected = old["archives"]
        else:
            pending.append(row)
    if not pending:
        return
    print(stamp(), "staging", n, role, sha, flush=True)
    shim(lab, int(group[0]["local_workers"]))
    with fresh(lab / "task") as root:
        archives = toolchain(root, sha, expected)
        if expected is not None:
            check(archives == expected, "archive changed")
        env = env_for(lab, root)
        compiler = call([root / "sysroot/bin/rustc", "-vV"], root, env).stdout
        check("commit-hash: " + sha in compiler and TARGET in compiler, "compiler identity")
        info = dict(
            event=n,
            role=role,
            position=pos,
            sha=sha,
            archives=archives,
            compiler=compiler,
            cargo=call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip(),
            valgrind=call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
            cpu=sorted(os.sched_getaffinity(0)),
        )
        for row in pending:
            run_key(lab, root, info, row, output, inputs)


def main(a):
    lab = a.lab.resolve()
    check(len(os.sched_getaffinity(0)) == 1, "pin to one available CPU")
    check(a.output.resolve() != (HERE / "observations").resolve(), "use a separate output")
    inputs = prepare(lab, a.record, a.prefetch and a.prefetch.resolve())
    if a.prepare_only:
        return
    a.output.mkdir(parents=True, exist_ok=True)
    errors = []
    for n in ORDER:
        if a.events and n not in a.events:
            continue
        group = [r for r in menu() if int(r["event"]) == n]
        roles = list("pwrs")
        random.Random(f"167563-{n}").shuffle(roles)
        for pos, role in enumerate(roles, 1):
            try:
                run_role(lab, a.output, group, inputs, role, pos, a.record)
            except Exception as err:
                errors.append((n, role))
                print(stamp(), "failure", n, role, str(err)[-1250:], flush=True)
                if a.strict:
                    raise
                break
    check(not errors, f"incomplete events {errors}")
    print(stamp(), "done", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--events", type=int, nargs="+", choices=ORDER)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument(
        "--prefetch", type=Path, help="path to a compiler for locked dependency preparation"
    )
    main(parser.parse_args())
