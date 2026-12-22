"""Named and ordinary symbols in an unchanged consumer's precompiled Rust dependency."""

from __future__ import annotations

import hashlib
import json

from records import ROOT, check

HERE = ROOT / "repair/scaling"
LOCK = HERE / "inputs.json"
BUNDLE = "bd0fb336e8ff18611c2743d68fd5ae792664e3d8"
FILES = ("compiler/rustc_codegen_ssa/src/base.rs", "compiler/rustc_codegen_ssa/src/back/linker.rs")
TARGET = "x86_64-unknown-linux-gnu"
COMMON = [
    "-Zthreads=1",
    "--edition=2021",
    "-Ccodegen-units=1",
    "-Clto=off",
    "-Cdebuginfo=2",
    "-Copt-level=0",
]
LIBRARY = COMMON + ["--crate-type=rlib", "--crate-name=payload", "payload.rs"]
BINARY = b'extern crate payload;\nfn main() { println!("{}", payload::entry(41)); }\n'
ANSWER = b"42\n"
VGCMD = ["--tool=cachegrind", "--cache-sim=no", "--branch-sim=no", "--cachegrind-out-file=counter"]
SIZES = (0, 16, 128, 1024, 4096)
SLOTS = {0: 0, 16: 1, 128: 2, 1024: 1, 4096: 0}
LABELS = ("base", "shared", "checked")
TEMP = "Disposable build for a scan comparison at " + BUNDLE
FIELDS = ("base", "shared")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(fields):
    return sha(json.dumps(fields, separators=(",", ":"), sort_keys=True).encode())


def consumer(mode):
    check(mode in ("obj", "link"), "bad output type")
    return [
        *COMMON,
        "--crate-type=bin",
        "--emit=" + mode,
        "--extern",
        "payload=libpayload.rlib",
        "main.rs",
    ]


def library(kind, n):
    check(
        n in SIZES and ((not n and kind == "empty") or (n and kind in ("ordinary", "named"))),
        "dependency setting",
    )
    attr = "#[no_mangle]\n" if kind == "named" else ""
    content = "#[inline(never)]\npub fn entry(x: u32) -> u32 { x.wrapping_add(1) }\n"
    return (
        content
        + "".join(
            f'{attr}#[inline(never)]\npub extern "C" fn item_{i:05d}(x: u32) -> u32 {{ x.wrapping_add({i}) }}\n'
            for i in range(n)
        )
    ).encode()


def cells():
    for n in SIZES:
        for group in ("empty",) if not n else ("ordinary", "named"):
            yield dict(
                id=f"{group}-{n}",
                family=group,
                amount=n,
                slot=SLOTS[n],
                sha256=sha(library(group, n)),
            )


def order(first):
    check(first in FIELDS, "unknown starting role")
    a, b = FIELDS if first == "base" else FIELDS[::-1]
    return [a, b, b, a, a, b]


def study():
    resources = json.loads((HERE / "resources.json").read_bytes())
    check(
        resources["commit"] == BUNDLE and BUNDLE in resources["resources"]["src.tgz"]["url"], "commit"
    )
    return dict(
        revision=BUNDLE,
        bootstrap=sha((ROOT / "factorial/boot.toml.in").read_bytes()),
        resources=sha((HERE / "resources.json").read_bytes()),
        patches={
            name: sha((ROOT / f"repair/fusion/{name}.patch").read_bytes())
            for name in ("fuse", "check")
        },
        main=sha(BINARY),
        stdout=sha(ANSWER),
        rlib=LIBRARY,
        collector=VGCMD,
        cells=list(cells()),
        commands={k: consumer(k) for k in ("link", "obj")},
    )


def sequence():
    for pos, cell in enumerate(cells()):
        for i, mode in enumerate(("link", "obj")):
            yield cell, mode, order(FIELDS[(pos + i) % 2])
