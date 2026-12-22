"""Check compatibility, then repeat each matched task with a constant target library."""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import sha256
from measure import details
from measure_keys import key, library
from rerun import stamp
from runner import SUITE_DIGEST, VERSION_CONTROLS, digest, env_for, fresh
from snapshots import save

from component_files import BASE, DROP, IDS, INSTALL, PAIRS, PREFLIGHT, described, hybrid, loads
from records import ROOT, check
from transfer_inputs import CARGO, selected
from transfer_results import read


def install(folder, label, transfer, removals):
    name = IDS[label]
    build = read((BASE if label == "w" else DROP) / "builds" / (name + ".json"))
    pkg = (transfer if label == "w" else removals) / (name + ".tar.zst")
    check(sha256(pkg) == build["pack"], "archive hash")
    folder.mkdir()
    subprocess.run(["tar", "--zstd", "-xf", pkg, "-C", folder], check=True)
    check(details(folder) == described(INSTALL[name]) == build["binaries"], "installed files")
    return build["pack"]


def preflight(root, env):
    checks = []
    with TemporaryDirectory(dir=root) as tmp:
        (Path(tmp) / "verify.rs").write_bytes(PREFLIGHT)
        for name in ("rustc", "rustdoc"):
            args = ["-Zthreads=1", "--edition=2021", "--crate-type=rlib"]
            if name == "rustc":
                args.append("--emit=metadata")
            args.append("verify.rs")
            p = subprocess.run(
                [root / "sysroot" / "bin" / name, *args],
                cwd=tmp,
                env=env,
                timeout=180,
                stdin=subprocess.DEVNULL,
                capture_output=True,
            )
            expected = "libverify.rmeta" if name == "rustc" else "doc/verify/index.html"
            checks.append(
                dict(
                    name=name,
                    argv=args,
                    status=p.returncode,
                    product=(Path(tmp) / expected).is_file(),
                    stderr=hashlib.sha256(p.stderr).hexdigest(),
                    stdout=hashlib.sha256(p.stdout).hexdigest(),
                )
            )
            if p.returncode:
                print(name, "incompatible", p.stderr.decode(errors="replace")[-640:], flush=True)
    return checks


def run(lab, transfer, removals, output, stage):
    check(
        all(not p.is_relative_to(ROOT) for p in (lab, output))
        and not output.is_relative_to(lab)
        and not lab.is_relative_to(output),
        "use separate directories",
    )
    check((lab / ".probe").read_text() == SUITE_DIGEST, "transfer workspace")
    check(
        sha256(lab / "rustc") == sha256(ROOT / "replication/capture.py") == sha256(lab / "rustdoc"),
        "capture shim",
    )
    check(sha256(lab / "cargo-bin/bin/cargo") == CARGO, "pinned Cargo")
    cpus = sorted(os.sched_getaffinity(0))
    check(len(cpus) == 1, "pin the runner to a single CPU")
    items = selected()
    inputs = read(BASE / "inputs.json")
    check(inputs == {name: digest(lab / "benchmarks" / name) for name in inputs}, "benchmark content")
    (output / "observations").mkdir(exist_ok=True, parents=True)
    (output / "installs").mkdir(exist_ok=True, parents=True)
    for pair in PAIRS:
        with fresh(lab / "active") as root:
            a, b = pair
            sysroot = root / "sysroot"
            tools = install(sysroot, a, transfer, removals)
            other = root / "other"
            libs = install(other, b, transfer, removals)
            (sysroot / "lib/rustlib").rename(root / "unused")
            (other / "lib/rustlib").rename(sysroot / "lib/rustlib")
            bins = details(sysroot)
            check(bins == described(hybrid(pair)), "files changed in swap")
            target = output / "installs" / (pair + ".json")
            meta = dict(
                label=pair,
                binaries=bins,
                tools=tools,
                libraries=libs,
                sha256=hashlib.sha256(PREFLIGHT).hexdigest(),
                cpu=cpus,
            )
            if not target.exists():
                env = env_for(lab, root)
                env.update(VERSION_CONTROLS, LD_LIBRARY_PATH=library(lab), CARGO_NET_OFFLINE="true")
                runs = preflight(root, env)
                ok = all(r["status"] == 0 and r["product"] for r in runs)
                save(target, dict(**meta, runs=runs, accepted=ok, sealed=stamp()))
            build = read(target)
            check(all(build[k] == v for k, v in meta.items()), "different preflight")
            print(stamp(), pair, "compatible", build["accepted"], flush=True)
            if not build["accepted"] or stage == "preflight":
                continue
            affected = a if a != "w" else b
            for i, cell in enumerate(loads()[affected], 1):
                task = items[cell]
                failure = output / "failures" / f"{pair}-{cell}.json"
                if failure.is_file():
                    continue
                path = output / "observations" / failure.name
                sealed = path.exists()
                try:
                    key(
                        lab,
                        output / "observations",
                        pair,
                        build,
                        cell,
                        task,
                        inputs[task["benchmark"]],
                        root,
                        i,
                        False,
                    )
                except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                    if sealed or path.exists():
                        raise
                    failure.parent.mkdir(exist_ok=True)
                    kind = (
                        "timeout"
                        if isinstance(exc, subprocess.TimeoutExpired)
                        else "os"
                        if isinstance(exc, OSError)
                        else "command"
                    )
                    save(
                        failure,
                        dict(
                            label=pair,
                            cell=cell,
                            position=i,
                            binaries=bins,
                            source=inputs[task["benchmark"]],
                            cpu=cpus,
                            kind=kind,
                            error=hashlib.sha256(str(exc).encode()).hexdigest(),
                            ended=stamp(),
                        ),
                    )
                    print(stamp(), pair, cell, "failed", kind, flush=True)

            check(details(sysroot) == bins, "compiler files changed during measurement")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("lab", "transfer", "removals", "output"):
        p.add_argument(k, type=lambda s: Path(s).resolve())
    p.add_argument("--stage", choices=("preflight", "all"), default="all")
    a = p.parse_args()
    run(a.lab, a.transfer, a.removals, a.output, a.stage)
