"""Rerun all versions on every flagged key of each selected small panel."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from assets import unpack
from bench import run_role
from prefetch import locked
from rerun import stamp
from runner import digest, resource, setup

from records import ROOT, check
from small_inputs import HERE, OLD, panels

LATER = (
    "https://codeload.github.com/rust-lang/rustc-perf/tar.gz/ee091931ffa5a28947ea277053ad1545aaadad9e"
)
HASH = "e5820de72b8878352fa01ab21d9a0e92455e4dd84ae8add130462854d863fcf3"


def prepare(lab, record, prefetch):
    names = {r["benchmark"] for _, group, _ in panels() for r in group}
    sources = setup(lab, names=names - {OLD})
    archive = resource(lab / "later.tgz", LATER, HASH)
    target = lab / "benchmarks" / OLD
    if not target.is_dir():

        def keep(p):
            if len(p) > 4 and p[1:4] == ("collector", "compile-benchmarks", OLD):
                return Path(*p[3:])

        unpack(archive, lab / "benchmarks", keep)
    sources[OLD] = digest(target)
    for name in names:
        base = lab / "benchmarks" / name
        cfg = json.loads((base / "perf-config.json").read_bytes())
        check(
            (base / "Cargo.lock").exists() and not cfg.get("cargo_opts"),
            "unexpected options or lockfile",
        )
    other = target.with_name("deeply-nested-multi")
    for f in ("Cargo.toml", "Cargo.lock", "src/lib.rs"):
        check((other / f).read_bytes() == (target / f).read_bytes(), "solver pair")
    for base in (other, target):
        check(
            json.loads((base / "perf-config.json").read_bytes())["cargo_rustc_opts"]
            == "-Znext-solver=coherence",
            "solver flag",
        )
    original = HERE / "inputs.json"
    if record and not original.exists():
        original.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")
    check(sources == json.loads(original.read_bytes()), "benchmark source")
    for key, value in json.loads((ROOT / "replication/inputs.json").read_bytes()).items():
        check(sources.get(key, value) == value, "shared workload")
    if prefetch:
        locked(lab, prefetch, sources)
    return sources


def main(a):
    lab = a.lab.resolve()
    check(len(os.sched_getaffinity(0)) == 1, "pin process to one CPU")
    check(a.output.resolve() != (HERE / "observations").resolve(), "use a separate output")
    inputs = prepare(lab, a.record, a.prefetch and a.prefetch.resolve())
    if a.prepare_only:
        return
    a.output.mkdir(parents=True, exist_ok=True)
    failed = []
    for n, group, sequence in panels():
        if a.events and n not in a.events:
            continue
        for pos, role in sequence:
            try:
                run_role(
                    lab,
                    a.output,
                    group,
                    inputs,
                    role,
                    pos,
                    a.record,
                    archive_dir=HERE / "observations",
                )
            except Exception as err:
                print(stamp(), "failure", n, role, type(err).__name__, str(err)[-1000:], flush=True)
                failed.append((n, role))
                if a.strict:
                    raise
    check(not failed, f"failures: {failed}")
    print(stamp(), "done", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--events", nargs="+", type=int)
    p.add_argument("--prepare-only", action="store_true")
    p.add_argument("--record", action="store_true")
    p.add_argument("--prefetch", type=Path)
    p.add_argument("--strict", action="store_true")
    main(p.parse_args())
