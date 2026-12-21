"""Run the ten-library metadata reader on each archived compiler in Rust #165244."""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import tomllib
from pathlib import Path

from assets import TARGET, sha256, unpack
from prefetch import locked
from rerun import stamp
from runner import REV, VERSION_CONTROLS, call, digest, fresh, resource, toolchain

from metadata_results import BASE, EVENT, check_record, modes, versions
from records import ROOT, check


def setup(lab):
    lab.mkdir(exist_ok=True, parents=True)
    marker = lab / ".metadata-lab"
    if not list(lab.iterdir()):
        marker.write_text(str(EVENT))
    check(marker.read_text() == str(EVENT), "use a dedicated scratch directory")
    for d in ("home", "cargo", "tmp", "benchmarks"):
        (lab / d).mkdir(exist_ok=True)
    cargo = REV["cargo.tar.xz"]
    packed = resource(lab / "cargo.tar.xz", cargo["url"], cargo["sha256"])
    exe = lab / "cargo-bin/bin/cargo"
    if not exe.is_file():
        unpack(
            packed, lab / "cargo-bin", lambda p: "bin/cargo" if p[-2:] == ("bin", "cargo") else None
        )
        exe.chmod(0o700)
    project = lab / "benchmarks/consumer"
    if not project.exists():
        shutil.copytree(BASE / "consumer", project)
    check(digest(project) == digest(BASE / "consumer"), "consumer differs")
    return exe, project


def compile_one(root, cargo, env, project, profile):
    command = modes(profile)
    with fresh(root / "reading") as cwd:
        src = cwd / "consumer"
        shutil.copytree(project, src)
        lock = tomllib.loads((src / "Cargo.lock").read_text())
        inputs = tomllib.loads((src / "Cargo.toml").read_text())["dependencies"]
        names = [pkg["name"] for pkg in lock["package"] if pkg["name"] in inputs]
        result = call([cargo, *command], src, env)
        messages = [json.loads(line) for line in result.stdout.splitlines() if line]
        end = messages[-1]
        check(end == dict(reason="build-finished", success=True), "incomplete build")
        library = [
            m
            for m in messages
            if m.get("reason") == "compiler-artifact" and m["target"]["name"] == "metadata_reader"
        ]
        check(len(library) == 1 and library[0]["fresh"] is False, "downstream crate")
        sub = "debug" if profile == "check" else "release"
        files = []
        for name in names:
            stem = name.replace("-", "_")
            paths = list((src / "target" / sub).rglob(f"lib{stem}-*.rmeta"))
            check(
                len(paths) == 1 and paths[0].is_file() and not paths[0].is_symlink(),
                "unique rmeta for " + name,
            )
            artifacts = [
                m
                for m in messages
                if m.get("reason") == "compiler-artifact"
                and m["target"]["name"] == stem
                and str(paths[0]) in m["filenames"]
            ]
            check(len(artifacts) == 1 and artifacts[0]["fresh"] is False, "stale artifact " + name)
            files.append(
                dict(
                    crate=name,
                    artifact=paths[0].name,
                    bytes=paths[0].stat().st_size,
                    sha256=sha256(paths[0]),
                    features=artifacts[0]["features"],
                    opt=artifacts[0]["profile"]["opt_level"],
                )
            )
        return dict(
            profile=profile,
            files=files,
            command=command,
            status=result.returncode,
            consumer=library[0]["target"]["name"],
            lock=sha256(src / "Cargo.lock"),
        )


def go(lab, output, record=False, prefetch=True):
    cargo, project = setup(lab)
    output.mkdir(exist_ok=True, parents=True)
    work = list(versions().items())
    random.Random(EVENT).shuffle(work)
    for index, (label, sha) in enumerate(work, 1):
        dst = output / (label + ".json")
        if dst.exists():
            data = json.loads(dst.read_bytes())
            check_record(data, label, sha)
            continue
        first = BASE / "observations" / dst.name
        expected = None if record else json.loads(first.read_bytes())
        print(stamp(), "stage", label, sha, flush=True)
        with fresh(lab / "staging") as root:
            archives = toolchain(root, sha, expected and expected["archives"])
            rustc = root / "sysroot/bin/rustc"
            rustdoc = root / "sysroot/bin/rustdoc"
            if prefetch:
                locked(lab, rustc, {"consumer": digest(project)})
                prefetch = False
            env = dict(
                PATH="/usr/bin:/bin",
                HOME=str(lab / "home"),
                TMPDIR=str(lab / "tmp"),
                LC_ALL="C",
                TZ="UTC",
                CARGO_HOME=str(lab / "cargo"),
                RUSTC=str(rustc),
                RUSTDOC=str(rustdoc),
                CARGO_INCREMENTAL="0",
                CARGO_BUILD_JOBS="1",
                RUSTFLAGS="-Zthreads=1",
                RUSTC_BOOTSTRAP="1",
                **VERSION_CONTROLS,
            )
            compiler = call([rustc, "-vV"], root, env).stdout
            check(f"commit-hash: {sha}" in compiler and f"host: {TARGET}" in compiler, "identity")
            row = dict(
                label=label,
                sha=sha,
                position=index,
                compiler=compiler,
                rustc=sha256(rustc),
                cargo=call([cargo, "--version"], root, env).stdout.strip(),
                cargo_sha256=sha256(cargo),
                archives=archives,
                consumer=digest(project),
                started=stamp(),
                env={
                    k: env[k]
                    for k in ("CARGO_INCREMENTAL", "CARGO_BUILD_JOBS", "RUSTFLAGS", *VERSION_CONTROLS)
                },
                cores=sorted(os.sched_getaffinity(0)),
                products=[],
            )
            for mode in ("check", "release"):
                row["products"].append(compile_one(root, cargo, env, project, mode))
                print(stamp(), label, mode, len(row["products"][-1]["files"]), flush=True)
            row["ended"] = stamp()
            check_record(row, label, sha)
            tmp = dst.with_suffix(".partial")
            tmp.write_text(json.dumps(row, sort_keys=True, indent=2) + "\n")
            tmp.replace(dst)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lab", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--record", action="store_true", help="create first observations for an audit")
    ap.add_argument("--prefetched", action="store_true", help="crates already cached")
    args = ap.parse_args()
    check(
        not args.output.resolve().is_relative_to(ROOT.resolve()),
        "write observations in a fresh location outside the release",
    )
    go(args.lab.resolve(), args.output.resolve(), args.record, not args.prefetched)
