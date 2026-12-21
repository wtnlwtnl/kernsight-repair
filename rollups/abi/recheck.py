"""Repeat ABI checks with a single version-independent no_core prelude.

Read the original unsupported outcomes alongside this supplementary run.
The assembly, IR and static-library test sources are unchanged.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import compiler, fetch, sha256
from fixtures import HERE, obtain
from rerun import execute, stamp
from rerun_abi import ARCHES, BUILDS, windows

from records import check


def compatible(fixtures, dest):
    meta = obtain(fixtures)
    dest.mkdir(exist_ok=True)
    for name in meta:
        path = HERE / "portable.rs" if name == "minicore" else fixtures / (name + ".rs")
        shutil.copyfile(path, dest / (name + ".rs"))
    return {n: sha256(dest / (n + ".rs")) for n in meta}


def supplement(cache, fixtures, out):
    out.mkdir(exist_ok=True, parents=True)
    cache.mkdir(exist_ok=True, parents=True)
    for label, sha in BUILDS.items():
        ref = json.loads((HERE / "observations" / (label + ".json")).read_bytes())
        check(ref["sha"] == sha, "reference snapshot")
        target = out / (label + ".json")
        if target.is_file():
            old = json.loads(target.read_bytes())
            check(
                old["sha"] == sha and old["fixtures"]["minicore"] == sha256(HERE / "portable.rs"),
                "resume mismatch",
            )
            continue
        print("witness", label, flush=True)
        with TemporaryDirectory(dir=cache) as work:
            tmp = Path(work)
            hashes = compatible(fixtures, tmp / "portable")
            for part, meta in ref["archives"].items():
                check(
                    part in ("rustc", "rust-std")
                    and meta["url"].startswith(
                        "https://ci-artifacts.rust-lang.org/rustc-builds/" + sha + "/"
                    ),
                    "archive identity",
                )
                path = tmp / f"{label}-{part}.xz"
                fetch(path, meta["url"])
                check(sha256(path) == meta["sha256"], "archive changed")
            rustc = compiler(tmp, tmp / "tool", label)
            env = {"PATH": "/usr/bin:/bin", "HOME": work, "TMPDIR": work, "LC_ALL": "C", "TZ": "UTC"}
            version = execute([rustc, "-vV"], tmp, env)
            version.check_returncode()
            check(version.stdout == ref["compiler"], "version drift")
            info = dict(
                label=label,
                sha=sha,
                fixtures=hashes,
                started=stamp(),
                abi=[windows(rustc, tmp, env, tmp / "portable", t) for t in ARCHES],
                ended=stamp(),
            )
            for test in info["abi"]:
                print(
                    label,
                    test["target"],
                    test["minicore"],
                    test.get("llvm_ir", {}).get("matches"),
                    [s for s in test.get("assembly", {}).get("observed", []) if "overaligned" in s],
                    flush=True,
                )
            tmpfile = target.with_suffix(".partial")
            tmpfile.write_text(json.dumps(info, sort_keys=True, indent=2) + "\n")
            tmpfile.replace(target)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "fixtures", "out"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    supplement(args.cache.resolve(), args.fixtures.resolve(), args.out.resolve())
