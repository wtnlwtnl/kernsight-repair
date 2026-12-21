"""Recover the fixed within-rollup menu from raw service flags and source bytes."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from collections import defaultdict
from pathlib import Path

from assets import TARGET, sha256, unpack
from revisions import HERE, MEMBERS, RESOURCES, P, W, mark
from runner import call, digest

from opposition import direction
from projections import cap
from quartets import STUDY
from records import ROOT, Reader, check, rows
from score import write

CORE = (14, 185, 295, 347, 525) if STUDY.main else STUDY.keys
PROTECT = (436, 111, 646, 157) if STUDY.main else ()
ADDED = (63, 70, 184, 345, 352, 524, 529, 533, 583) if STUDY.main else ()


def pick(reader):
    e = next(v for v in reader.cohort() if v.pr == STUDY.event)
    check(
        e.row["base"] == P and e.row["version"] == W and tuple(v.number for v in e.meta) == MEMBERS,
        "wrong experiment",
    )
    up = e.flags()
    check(set(up) == set(CORE) | set(ADDED), "alerts changed")

    def key(k):
        return e.whole[k].a, k

    def votes(k):
        return tuple(direction(e.observed(i, k), 0) for i in range(4))

    classes = defaultdict(list)
    for k in up:
        classes[votes(k)].append(k)
    if STUDY.main:
        check(set(CORE) == {min(z, key=key) for z in classes.values()}, "wrong signs")
    candidates = [
        k
        for k, v in e.whole.items()
        if v.hit(sign=-1)
        and e.cells[k]["target"] == TARGET
        and int(e.cells[k]["frontend_threads"]) == 1
    ]
    for i in range(len(PROTECT)):
        check(
            min((k for k in candidates if votes(k)[i] == -1), key=key) == PROTECT[i], "trade-off key"
        )
    for k in (*CORE, *PROTECT, *ADDED):
        info = e.cells[k]
        check(
            info["target"] == TARGET
            and info["backend"] == "llvm"
            and info["frontend_threads"] == "1",
            "scope change",
        )
        x = e.whole[k]
        signs = "".join({-1: "-", 1: "+", 0: "."}[v] for v in votes(k))
        yield dict(
            group="core" if k in CORE else "protect" if k in PROTECT else "extended",
            **info,
            parent=x.a,
            bundle=x.b,
            signs=signs,
            max_unflagged_delta=cap(x.a, x.barrier),
            **{a: e.observed(i, k).b for i, a in enumerate("ABCD")},
        )


def menu():
    return {int(row["cell"]): row for row in rows(HERE / "menu.csv")}


def prepare(lab, record=False):
    mark(lab)
    names = {r["benchmark"] for r in menu().values()}

    def keep(p):
        if len(p) > 4 and p[1:3] == ("collector", "compile-benchmarks") and p[3] in names:
            return Path(*p[3:])

    check(sha256(lab / "suite.tgz") == RESOURCES["suite.tgz"]["sha256"], "suite bytes")
    if not (lab / "benchmarks").exists():
        unpack(lab / "suite.tgz", lab / "benchmarks", keep)
    values = {}
    for name in sorted(names):
        project = lab / "benchmarks" / name
        check((project / "Cargo.lock").is_file(), "missing benchmark or lockfile")
        values[name] = digest(project)
    target = HERE / "inputs.json"
    if record and not target.exists():
        target.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n")
    check(values == json.loads(target.read_bytes()), "task inputs")
    for name in ("rustc", "rustdoc"):
        script = lab / name
        if not script.exists():
            shutil.copyfile(ROOT / "replication/capture.py", script)
        check(sha256(script) == sha256(ROOT / "replication/capture.py"), "unrecognized wrapper")
        script.chmod(0o700)
    for folder in ["cargo", "home", "tmp"]:
        (lab / folder).mkdir(exist_ok=True)
    if not (lab / "cargo-bin/bin/cargo").is_file():
        check(sha256(lab / "cargo.tar.xz") == RESOURCES["cargo.tar.xz"]["sha256"], "Cargo build")
        unpack(
            lab / "cargo.tar.xz",
            lab / "cargo-bin",
            lambda p: "bin/cargo" if p[-2:] == ("bin", "cargo") else None,
        )
        (lab / "cargo-bin/bin/cargo").chmod(0o700)
    return values


def prefetch(lab, rustc):
    env = dict(
        PATH="/usr/bin:/bin",
        HOME=str(lab / "home"),
        TMPDIR=str(lab / "tmp"),
        CARGO_HOME=str(lab / "cargo"),
        CARGO_HTTP_MULTIPLEXING="false",
        LC_ALL="C",
        TZ="UTC",
        RUSTC=str(rustc),
    )
    for name in (
        "https_proxy",
        "http_proxy",
        "no_proxy",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "NO_PROXY",
        "SSL_CERT_FILE",
        "CARGO_HTTP_CAINFO",
    ):
        if name in os.environ:
            env[name] = os.environ[name]
    for name, h in prepare(lab).items():
        print("checking", name, flush=True)
        project = lab / "benchmarks" / name
        call([lab / "cargo-bin/bin/cargo", "fetch", "--locked", "--target", TARGET], project, env)
        check(digest(project) == h, "Cargo input changed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("--record", action="store_true")
    p.add_argument("--rustc", type=Path, help="Existing rustc for Cargo fetch target detection only")
    args = p.parse_args()
    lab = args.lab.resolve()
    chosen = list(pick(Reader()))
    dest = HERE / "menu.csv"
    if args.record and not dest.exists():
        write(dest, chosen)
    check(
        list(menu().values()) == [{k: str(v) for k, v in r.items()} for r in chosen], "menu changed"
    )
    prepare(lab, args.record)
    if args.rustc:
        prefetch(lab, args.rustc.resolve())
    print("menu verified", len(chosen))
