"""Isolated local code for the compiler case. Only metadata, no linked programs."""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import COMMITS, CRATES, TARGET, UI, compiler, inventory, unpack

SEED = 162487
BASE = ["-Zthreads=1", "--emit=metadata", "--error-format=json"]
FULL = ["-Zassumptions-on-binders", "-Znext-solver"]
FLAGS = {
    "default": [],
    "full": FULL,
    "next": ["-Znext-solver"],
    "globally": ["-Zassumptions-on-binders", "-Znext-solver=globally"],
}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def execute(args, cwd, env):
    return subprocess.run(
        args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240
    )


def ui_checks(rustc, cwd, env):
    for name in UI:
        path = Path(name + ".rs")
        modes = ("default", "full", "next") if name.startswith("canonical-") else ("globally",)
        for mode in modes:
            expected = []
            for n, line in enumerate((cwd / path).read_text().splitlines(), 1):
                ann = re.search(r"//(?:\[(\w+)\])?~\^ ERROR:? (.*)$", line)
                if ann and ann[1] in (mode, None):
                    expected.append([n - 1, ann[2]])
            proc = execute([rustc, *BASE, *FLAGS[mode], path], cwd, env)
            diagnostics = []
            for line in proc.stderr.splitlines():
                try:
                    detail = json.loads(line)
                except json.JSONDecodeError:
                    diagnostics.append([[], line[:160]])
                    continue
                if detail["level"] != "error" or detail["message"].startswith("aborting due to"):
                    continue
                positions = sorted(
                    {
                        s["line_start"]
                        for s in detail.get("spans", [])
                        if s.get("is_primary") and s["file_name"] == str(path)
                    }
                )
                diagnostics.append([positions, detail["message"]])
            matched = [
                any(n in lines and msg in text for lines, text in diagnostics) for n, msg in expected
            ]
            ok = (
                proc.returncode == int(bool(expected))
                and len(expected) == len(diagnostics)
                and all(matched)
            )
            yield dict(
                kind="ui",
                test=name,
                mode=mode,
                expected=expected,
                observed=diagnostics,
                matched=matched,
                status=proc.returncode,
                ok=ok,
            )


def profile(label, rustc, valgrind, cwd, env, log):
    order = [(name, i) for i in (1, 2, 3) for name in CRATES]
    random.Random(f"{SEED}-{label}").shuffle(order)
    for pos, (name, rep) in enumerate(order):
        src = cwd / name
        pkg = tomllib.loads((src / "Cargo.toml").read_text())
        edition = pkg["package"].get("edition", "2015")
        if pkg["package"]["version"] != CRATES[name]:
            raise ValueError("crate version changed")
        target = Path("sample.cg")
        cmd = [
            valgrind,
            "--tool=cachegrind",
            "--cache-sim=no",
            "--branch-sim=no",
            "--cachegrind-out-file=" + str(target),
            rustc,
            *BASE,
            "--crate-type=lib",
            "--edition=" + edition,
            "--crate-name",
            name.replace("-", "_"),
            str(Path(name) / pkg.get("lib", {}).get("path", "src/lib.rs")),
        ]
        outpath = cwd / target
        if outpath.exists():
            outpath.unlink()
        before = stamp()
        proc = execute(cmd, cwd, env)
        ir = None
        if proc.returncode == 0 and outpath.is_file():
            with outpath.open() as srcfile:
                for line in srcfile:
                    if line.startswith("summary: "):
                        ir = int(line.split()[1])
            found = re.search(r"I refs:\s+([0-9,]+)", proc.stderr)
            if not found or int(found[1].replace(",", "")) != ir:
                raise ValueError("profiler counters disagree")
        if ir is None:
            (log / f"{label}-{name}-{rep}.err").write_text(proc.stderr)
        yield dict(
            kind="profile",
            crate=name,
            version=CRATES[name],
            edition=edition,
            repetition=rep,
            position=pos + 1,
            started=before,
            ended=stamp(),
            instructions=ir,
            status=proc.returncode,
        )


def run(cache, out, *, labels):
    inventory(cache)
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        scratch = Path(folder)
        vg = scratch / "vg"
        subprocess.run(["dpkg-deb", "-x", cache / "valgrind.deb", vg], check=True)
        valgrind = vg / "usr/bin/valgrind"
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(scratch),
            "LC_ALL": "C",
            "TZ": "UTC",
            "VALGRIND_LIB": str(vg / "usr/libexec/valgrind"),
        }
        version = execute([valgrind, "--version"], scratch, env)
        version.check_returncode()
        for label in labels:
            dest = out / (label + ".jsonl")
            if dest.exists():
                raise FileExistsError(f"output already present: {dest}")
            with TemporaryDirectory(dir=scratch) as directory:
                base = Path(directory)
                session = base / "work"
                session.mkdir()
                env["TMPDIR"] = str(session)
                for name in CRATES:
                    unpack(cache / f"{name}.crate", session / name, lambda parts: Path(*parts[1:]))
                for test in UI:
                    shutil.copyfile(cache / f"{test}.rs", session / f"{test}.rs")
                rustc = compiler(cache, base / "sysroot", label)
                vv = execute([rustc, "-vV"], session, env)
                vv.check_returncode()
                if ("commit-hash: " + COMMITS[label]) not in vv.stdout or TARGET not in vv.stdout:
                    raise ValueError(f"unexpected compiler for {label}")
                meta = {
                    "kind": "metadata",
                    "version": vv.stdout,
                    "valgrind": version.stdout.strip(),
                    "seed": SEED,
                    "label": label,
                    "host": os.uname().machine,
                    "stamp": stamp(),
                }
                tmp = dest.with_suffix(".partial")
                with tmp.open("x") as stream:
                    for ls in (
                        [meta],
                        ui_checks(rustc, session, env),
                        profile(label, rustc, valgrind, session, env, out),
                    ):
                        for r in ls:
                            print(json.dumps(r, sort_keys=True), file=stream, flush=True)
                            print(
                                label,
                                r["kind"],
                                r.get("crate", r.get("test", "")),
                                r.get("mode", ""),
                                r.get("instructions", r.get("ok", "")),
                                flush=True,
                            )
                tmp.replace(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--labels", nargs="+", choices=list(COMMITS), default=list(COMMITS))
    opt = parser.parse_args()
    run(opt.cache.resolve(), opt.output.resolve(), labels=opt.labels)
