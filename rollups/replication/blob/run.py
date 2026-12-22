"""Measure the size intervention on archived compilers. Use only a dedicated scratch directory."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
from collections import Counter
from pathlib import Path

from rerun import stamp
from runner import VERSION_CONTROLS, call, capture, env_for, fresh, setup, toolchain

from blob_inputs import HERE, NAME, ROLES, SETTINGS, data, digest, hashes, original, schedule
from blob_profile import parse
from records import check


def profile(lab, root, leaf):
    with fresh(root / "measurement") as work:
        (work / "out").mkdir()
        trace = work / "record"
        log = work / "log"
        cmd = [
            lab / "vg/usr/bin/valgrind",
            "--tool=cachegrind",
            "--cache-sim=no",
            "--branch-sim=no",
            "--cachegrind-out-file=" + str(trace),
            "--log-file=" + str(log),
            root / "sysroot/bin/rustc",
            *leaf["args"],
        ]
        start = stamp()
        call(cmd, root / "project", leaf["env"])
        end = stamp()
        with trace.open(errors="replace") as source:
            counts = parse(source)
        match = re.search(r"I refs:\s+([\d,]+)", log.read_text())
        total = sum(counts.values())
        check(match and int(match[1].replace(",", "")) == total, "independent log total")
        check(any((work / "out").glob("*.rmeta")), "missing metadata")
        return dict(
            started=start, finished=end, instructions=total, trace=digest(trace.read_bytes())
        ), counts


def write(progress, info, results, symbols):
    doc = dict(
        info,
        runs=results,
        counts={name: [row[name] for row in symbols] for name in sorted(set().union(*symbols))},
    )
    tmp = progress.with_suffix(".tmp")
    tmp.write_bytes(
        gzip.compress(
            json.dumps(doc, ensure_ascii=True, separators=(",", ":")).encode(),
            compresslevel=4,
            mtime=0,
        )
    )
    tmp.replace(progress)


def measure(lab, out, role, hashes_):
    baseline = original(role)
    target = out / (role + ".json.gz")
    if target.is_file():
        return
    progress = out / (role + ".progress")
    row = dict(profile="check", scenario="full", benchmark=NAME)
    print(stamp(), role, "staging", flush=True)
    with fresh(lab / "task") as root:
        archives = toolchain(root, baseline["sha"], baseline["archives"])
        env = env_for(lab, root)
        env.update(VERSION_CONTROLS, CARGO_NET_OFFLINE="true")
        compiler = call([root / "sysroot/bin/rustc", "-vV"], root, env).stdout
        cargo = call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip()
        valgrind = call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip()
        cargo_args, leaf = capture(lab, root, row, env)
        identity = dict(
            compiler=compiler,
            archives=archives,
            valgrind=valgrind,
            cargo=cargo,
            controls=VERSION_CONTROLS,
            tool=leaf["tool"],
            cargo_args=cargo_args,
            argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
        )
        check(all(identity[k] == baseline[k] for k in identity), "change in command or versions")
        check(all(leaf["env"][k] == v for k, v in VERSION_CONTROLS.items()), "unstable versions")
        d = Path(leaf["env"]["OUT_DIR"])
        check(d.resolve().is_relative_to(root.resolve()) and d.resolve() == d, "script location")
        binary = d / "blob-binary"
        text = d / "blob-string"
        for path, tag in ((binary, "binary30"), (text, "ascii30")):
            check(
                path.is_file()
                and not path.is_symlink()
                and digest(path.read_bytes()) == hashes_[tag],
                "build script contents",
            )
        cpu = sorted(os.sched_getaffinity(0))
        info = dict(role=role, cpu=cpu, source=baseline["source"], hashes=hashes_, **identity)
        results = []
        symbols = []
        order = list(schedule(role))
        if progress.is_file():
            saved = json.loads(gzip.decompress(progress.read_bytes()))
            results = saved.pop("runs")
            labels = saved.pop("counts")
            check(
                saved == info
                and [(x["repeat"], x["name"]) for x in results] == order[: len(results)],
                "inconsistent interrupted job",
            )
            symbols = [Counter({k: v[i] for k, v in labels.items()}) for i in range(len(results))]
        for rep, name in order[len(results) :]:
            b, t, kind = SETTINGS[name]
            for path, which, n in ((binary, "binary", b), (text, kind, t)):
                path.write_bytes(data(which, n))
                check(digest(path.read_bytes()) == hashes_[which + str(n)], "replacement mismatch")
            result, counts = profile(lab, root, leaf)
            results.append(dict(name=name, repeat=rep, **result))
            symbols.append(counts)
            write(progress, info, results, symbols)
            print(stamp(), role, len(results), rep, name, result["instructions"], flush=True)
        progress.replace(target)


def execute(a):
    lab = a.lab.resolve()
    out = a.output.resolve()
    check(len(os.sched_getaffinity(0)) == 1, "pin worker to one CPU")
    check(
        out != (HERE / "observations").resolve() and not out.is_relative_to(lab),
        "use external output",
    )
    inputs = setup(lab, names={NAME})
    check(inputs == {NAME: original("p")["source"]}, "benchmark mismatch")
    if a.prepare_only:
        return
    out.mkdir(parents=True, exist_ok=True)
    hashes_ = hashes()
    for role in ROLES:
        measure(lab, out, role, hashes_)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--prepare-only", action="store_true")
    execute(p.parse_args())
