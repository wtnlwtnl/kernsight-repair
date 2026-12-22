"""Replay the small original rustc-perf tasks on hash-checked snapshots of repaired compilers."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from assets import sha256
from measure import details
from prefetch import locked
from rerun import stamp
from runner import (
    SUITE_DIGEST,
    VERSION_CONTROLS,
    call,
    capture,
    digest,
    env_for,
    fresh,
    measure,
    setup,
)
from snapshots import expected, save
from trees import verify_lab

from records import ROOT, check
from transfer_inputs import BASE, CARGO, LABELS, LLVM, REMOVALS, extension, schedule, selected
from transport import command


def library(lab):
    where = lab / "llvm"
    obj = where / "libLLVM.so.23.1-rust-1.102.0-nightly"
    check(
        sha256(obj) == LLVM and (where / "libLLVM-23-rust-1.102.0-nightly.so").resolve() == obj,
        "LLVM",
    )
    return str(where)


def prepare(lab, source, archive, record):
    verify_lab(source)
    lab.mkdir(exist_ok=True, parents=True)
    if not any(lab.iterdir()):
        (lab / ".probe").write_text(SUITE_DIGEST)
    check((lab / ".probe").read_text() == SUITE_DIGEST, "unrelated benchmark scratch")
    for filename in ("valgrind.deb", "cargo.tar.xz", "bench.tgz"):
        dest = lab / filename
        original = archive if filename == "bench.tgz" else source / filename
        if original is not None and not dest.exists():
            shutil.copyfile(original, dest)
    if not (lab / "llvm").exists():
        # Duplicate only the shared library. Hard links keep the same file on a common volume.
        def duplicate(before, after):
            try:
                os.link(before, after)
            except OSError:
                shutil.copyfile(before, after)

        shutil.copytree(source / "llvm/lib", lab / "llvm", symlinks=True, copy_function=duplicate)
    library(lab)
    items = selected()
    names = {r["benchmark"] for r in items.values()}
    sources = setup(lab, names=names)
    check(sha256(lab / "cargo-bin/bin/cargo") == CARGO, "Cargo")
    for name in names:
        folder = lab / "benchmarks" / name
        check((folder / "Cargo.lock").is_file(), "Cargo.lock")
        settings = json.loads((folder / "perf-config.json").read_bytes())
        check(settings["cargo_rustc_opts"] == "-Znext-solver=coherence", "Rust options")
        expected_opts = "--bin token-stream-stress-bin" if name == "token-stream-stress" else ""
        check(settings.get("cargo_opts", "") == expected_opts, "Cargo options")
    lock = BASE / "inputs.json"
    if record and not lock.exists():
        save(lock, sources)
    check(sources == json.loads(lock.read_bytes()), "benchmark digest")
    rustc = source / "source/build/x86_64-unknown-linux-gnu/stage0/bin/rustc"
    locked(lab, rustc, dict(sorted(sources.items())))
    print(stamp(), "ready", len(sources), flush=True)


def key(lab, output, label, build, cell, task, source, root, position, smoke):
    path = output / f"{label}-{cell}.json"
    if path.exists():
        r = json.loads(path.read_bytes())
        check(
            r["cell"] == cell
            and r["label"] == label
            and r["binaries"] == build["binaries"]
            and r["source"] == source
            and r["position"] == position
            and len(r["runs"]) == 3,
            "completed job",
        )
        command(r, task, True)
        return
    env = env_for(lab, root)
    env.update(VERSION_CONTROLS, LD_LIBRARY_PATH=library(lab), CARGO_NET_OFFLINE="true")
    print(stamp(), label, position, cell, "prepare", flush=True)
    with fresh(root / "project-slot") as temporary:
        start = stamp()
        # capture uses root/project and root/leaf.json for every key and version.
        try:
            args, leaf = capture(lab, root, task, env, versioned=True, use_cargo_options=True)
            check(all(leaf["env"].get(k) == v for k, v in VERSION_CONTROLS.items()), "setup")
            if smoke:
                print(stamp(), label, position, cell, "capture ok", flush=True)
                return
            record = dict(
                label=label,
                cell=cell,
                source=source,
                position=position,
                binaries=build["binaries"],
                cpu=sorted(os.sched_getaffinity(0)),
                cargo=sha256(lab / "cargo-bin/bin/cargo"),
                llvm=LLVM,
                valgrind=call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
                tool=leaf["tool"],
                argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
                cargo_args=args,
                controls=VERSION_CONTROLS,
                started=start,
                runs=[],
            )
            patched = task["scenario"].startswith("incr-patched")
            if patched:
                targets = {
                    ("html5ever-0.31.0", "incr-patched: println"): "lib.rs",
                    ("helloworld", "incr-patched: println"): "main.rs",
                    ("large-workspace", "incr-patched: println"): "main.rs",
                    ("unify-linearly", "incr-patched: dummy fn"): "main.rs",
                }
                job = task["benchmark"], task["scenario"]
                check(job in targets, "patch type")
                modified = root / "project/src" / targets[job]
                before = sha256(modified)
            for rep in range(1, 4):
                result = measure(lab, root, task, leaf, rep, accumulated=True, timeout=3600)
                if patched:
                    check(sha256(modified) == before, "patch reversal")
                record["runs"].append(result)
                print(stamp(), label, position, cell, rep, result["instructions"], flush=True)
            record["ended"] = stamp()
            command(record, task, True)
            save(path, record)
        finally:
            for name in ("project", "leaf.json"):
                src = root / name
                if src.exists():
                    src.rename(temporary / name)


def run(lab, builds, packs, output, labels, smoke, keep, *, extend=False):
    check((lab / ".probe").read_text() == SUITE_DIGEST, "scratch directory")
    sources = json.loads((BASE / "inputs.json").read_bytes())
    items = selected()
    check(
        sources
        == {r["benchmark"]: digest(lab / "benchmarks" / r["benchmark"]) for r in items.values()},
        "source bytes",
    )
    check(
        sha256(lab / "rustc") == sha256(ROOT / "replication/capture.py") == sha256(lab / "rustdoc"),
        "capture shim",
    )
    if extend:
        check(set(labels) <= {"parent", "whole", "joint", "fuse", "inline"}, "unsupported extension")
    else:
        check(
            not {"fuse", "inline"}.intersection(labels), "use the extended menu with Fuse and Inline"
        )
    check(len(os.sched_getaffinity(0)) == 1, "select a single CPU")
    output.mkdir(exist_ok=True, parents=True)
    failed = []
    for label in labels:
        if extend:
            items = extension()
            if label in {"fuse", "inline"}:
                items.update(selected())
        build = json.loads((builds / (label + ".json")).read_bytes())
        package = packs / (label + ".tar.zst")
        check(
            build["label"] == label
            and build["tree"] == expected(label)
            and sha256(package) == build["pack"],
            "source or snapshot",
        )
        with fresh(lab / "active") as root:
            sysroot = root / "sysroot"
            sysroot.mkdir()
            subprocess.run(["tar", "--zstd", "-xf", package, "-C", sysroot], check=True)
            check(details(sysroot) == build["binaries"], "snapshot mismatch")
            for position, cell in enumerate(schedule(label, items), 1):
                if keep and cell not in keep:
                    continue
                task = items[cell]
                try:
                    key(
                        lab,
                        output,
                        label,
                        build,
                        cell,
                        task,
                        sources[task["benchmark"]],
                        root,
                        position,
                        smoke,
                    )
                except (ValueError, subprocess.TimeoutExpired, FileNotFoundError) as error:
                    failed.append((label, cell))
                    print(stamp(), "deferred", label, cell, str(error)[-1500:], flush=True)
            check(details(sysroot) == build["binaries"], "compiler changed")
    check(not failed, "unfinished " + str(failed))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("lab", "builds", "packs", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--prepare", type=Path, help="prepared Rust build directory with matching LLVM")
    p.add_argument("--archive", type=Path)
    p.add_argument("--record", action="store_true")
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--labels", nargs="+", choices=(*LABELS, *REMOVALS, "fuse", "inline"))
    p.add_argument("--extend", action="store_true", help="27 new keys or all 58 for Fuse and Inline")
    p.add_argument("--cells", nargs="+", type=int)
    args = p.parse_args()
    paths = [d.resolve() for d in (args.lab, args.builds, args.packs, args.output)]
    check(
        len(set(paths)) == 4 and all(not d.is_relative_to(ROOT) for d in paths), "use external paths"
    )
    if args.prepare:
        prepare(paths[0], args.prepare.resolve(), args.archive, args.record)
    else:
        run(*paths, args.labels or LABELS, args.smoke, args.cells, extend=args.extend)
