"""Repeat three incremental checks with retained function-level Cachegrind profiles."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from assets import sha256
from evaluate import audit_build, read
from measure import details
from measure_all import KEYS, prepare_compiler
from rerun import stamp
from runner import VERSION_CONTROLS, call, capture, fresh, measure
from workloads import prepare

import reexport_objects as objects
from blob_profile import parse
from quartets import STUDY
from records import ROOT, check
from reexport_cases import BASE, HERE, VERSIONS
from reexport_trace import CELLS, anchor, identity, read_row


def profile(lab, argv, project, env, work, by_object):
    trace = work / "record"
    log = work / "log"
    if by_object:
        flags = objects.FLAGS
        reader = objects.parse
        kind = "callgrind"
        marker = r"Collected\s*:\s+([\d,]+)"
    else:
        flags = ("--tool=cachegrind", "--cache-sim=no", "--branch-sim=no")
        reader = parse
        kind = "cachegrind"
        marker = r"I refs:\s+([\d,]+)"
    cmd = [
        lab / "vg/usr/bin/valgrind",
        *flags,
        f"--{kind}-out-file=" + str(trace),
        "--log-file=" + str(log),
        *argv,
    ]
    started = stamp()
    call(cmd, project, env, 1800)
    finished = stamp()
    with trace.open(errors="replace") as source:
        counts = reader(source)
    m = re.findall(marker, log.read_text())
    check(len(m) == 1 and int(m[0].replace(",", "")) == counts.total(), "profile and log totals")
    return dict(
        started=started,
        finished=finished,
        instructions=counts.total(),
        log_total=int(m[0].replace(",", "")),
        trace=sha256(trace),
        **(dict(flags=list(flags)) if by_object else {}),
    ), counts


def trace(lab, work, out, key, version, sources, original, edits, by_object):
    validate = objects.validate if by_object else read_row
    target = out / f"{version}-{key}.json.gz"
    if target.exists():
        validate(out, version, key, original, edits)
        return
    ref = anchor(version, key, original, edits)
    build = read(work / "builds" / (version + ".json"))
    row = KEYS[key]

    def verify(b, v):
        audit_build(b, v, reference=original)

    with fresh(lab / f"job-{key}") as root:
        env = prepare_compiler(lab, root, work / "packs", build, version, verify_source=verify)
        cargo = call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip()
        vg = call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip()
        args, leaf = capture(lab, root, row, env)
        check(
            all(leaf["env"].get(k) == v for k, v in VERSION_CONTROLS.items()),
            "missing version controls",
        )
        record = dict(
            label=version,
            cell=key,
            binaries=build["binaries"],
            input=sources[row["benchmark"]],
            cpu=sorted(os.sched_getaffinity(0)),
            cargo=cargo,
            valgrind=vg,
            tool=leaf["tool"],
            argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
            cargo_args=args,
            controls=VERSION_CONTROLS,
            runs=[],
        )
        identity(record, ref)
        signatures = []

        def capture_profile(*a):
            return profile(lab, *a, by_object=by_object)

        main = root / "project/src/main.rs"
        old = sha256(main) if key == 184 else None
        for r in ref["runs"]:
            n = r["repeat"]
            stats, counts = measure(
                lab, root, row, leaf, n, accumulated=True, inspect_final=capture_profile
            )
            if old is not None:
                check(sha256(main) == old, "source file not restored")
            record["runs"].append(dict(repeat=n, **stats))
            signatures.append(counts)
            print(stamp(), key, version, n, stats["instructions"], flush=True)
        check(details(root / "sysroot", with_rustdoc=True) == build["binaries"], "toolchain changed")
        record["counts"] = {s: [r[s] for r in signatures] for s in sorted(set().union(*signatures))}
    temporary = target.with_suffix(".partial")
    temporary.write_bytes(
        gzip.compress(
            json.dumps(record, separators=(",", ":"), ensure_ascii=True).encode(),
            compresslevel=6,
            mtime=0,
        )
    )
    temporary.replace(target)
    validate(out, version, key, original, edits)


def run(a):
    check(STUDY.event == 162859, "expected the September rollup")
    check(all(not t.is_relative_to(ROOT) for t in (a.out, a.work, a.lab)), "run outside study files")
    check(not a.out.is_relative_to(a.lab) and not a.lab.is_relative_to(a.out), "use separate output")
    check(
        len(set(a.cpus)) == len(a.cpus) and set(a.cpus) <= os.sched_getaffinity(0), "available CPUs"
    )
    a.out.mkdir(parents=True, exist_ok=True)
    sources = prepare(a.lab)

    def run_group(j):
        os.sched_setaffinity(0, {a.cpus[j]})
        for k in CELLS[j :: len(a.cpus)]:
            versions = list(objects.VERSIONS if a.by_object else VERSIONS)
            random.Random("reexport-trace:" + str(k)).shuffle(versions)
            for v in versions:
                trace(a.lab, a.work, a.out, k, v, sources, a.original, a.edits, a.by_object)

    with ThreadPoolExecutor(max_workers=len(a.cpus)) as pool:
        list(pool.map(run_group, range(len(a.cpus))))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("lab", "work", "out"):
        p.add_argument(key, type=lambda s: Path(s).resolve())
    p.add_argument("--original", type=Path, default=BASE)
    p.add_argument("--edits", type=Path, default=HERE)
    p.add_argument("--cpus", type=int, nargs="+", required=True)
    p.add_argument(
        "--by-object", action="store_true", help="use Callgrind and retain totals per loaded object"
    )
    run(p.parse_args())
