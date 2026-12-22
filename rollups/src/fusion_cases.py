"""Inputs to the untimed comparison of the two ordered symbol lists."""

from __future__ import annotations

import hashlib

from records import ROOT, check
from repair_results import SPEC

HELLO = b'fn main() {\n    println!("Hello world!");\n}\n'
LIBRARY = b"""
#[no_mangle]
pub extern "C" fn function(x: u32) -> u32 { x }
#[used]
static USED: u32 = 15;
#[export_name = "stored"]
pub static DATA: u32 = 17;
pub fn rust_name() -> Vec<u32> { vec![1,2,3] }
"""
MACRO = b"""
extern crate proc_macro;
#[proc_macro]
pub fn passthrough(source: proc_macro::TokenStream) -> proc_macro::TokenStream { source }
"""
DECORATED = b"""
#[no_mangle]
pub extern "stdcall" fn example(x: u32, _y: u32) -> u32 { x }
#[no_mangle]
pub static DATA: u32 = 15;
"""
FIELDS = ("before_export", "before_link", "after", "shared", "exports", "links", "different_names")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def cases():
    """Programs, argument vectors and expected crate types. -Zno-link stops before system linking."""
    check(digest(HELLO) == SPEC["inputs"]["helloworld"]["sha256"], "original input")
    for kind, option in (("debug", "-Cdebuginfo=2"), ("opt", "-Copt-level=3")):
        for output in ("link", "obj"):
            args = [
                "-Zthreads=1",
                "--error-format=json",
                "-Znext-solver=coherence",
                "--edition=2015",
                "--emit=" + output,
                "-Ccodegen-units=1",
                option,
                "helloworld.rs",
            ]
            yield f"{kind}_{output}", HELLO, args
    common = ["-Zthreads=1", "--edition=2021", "--emit=link", "-Zno-link"]
    for name, options in (
        ("off", ["-Clto=off"]),
        ("local", ["-Copt-level=2", "-Ccodegen-units=8"]),
        ("thin", ["-Clto=thin"]),
        ("fat", ["-Clto=fat"]),
    ):
        yield "bin_" + name, HELLO, [*common, "--crate-type=bin", *options, "main.rs"]
    for crate in ("rlib", "staticlib", "dylib", "cdylib", "proc-macro", "rlib,cdylib,staticlib"):
        source = MACRO if crate == "proc-macro" else LIBRARY
        yield crate.replace(",", "_"), source, [*common, "--crate-type=" + crate, "library.rs"]
    source = (ROOT / "abi/portable.rs").read_bytes() + DECORATED
    for abi in ("msvc", "gnu"):
        target = "i686-pc-windows-" + abi
        yield (
            abi,
            source,
            [*common, "--crate-type=cdylib", "--target", target, "-Cpanic=abort", "windows.rs"],
        )


def parse(line):
    crate, lto, *raw = line.split()
    check(len(raw) == len(FIELDS) and all(w.isdecimal() for w in raw), "visit counters")
    return dict(crate=crate, lto=lto, **dict(zip(FIELDS, map(int, raw), strict=True)))
