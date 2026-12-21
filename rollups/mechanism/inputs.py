"""Small, inspectable input generators for the cross-member exercise."""

import hashlib

DEPTHS = (1, 4, 8)
REPEATS = 4096
LITERAL = 40237
VALUE_BYTES = LITERAL.to_bytes(4, "little") * REPEATS
FULL = "a::b::c::d::e::f::g::V"


def path_input(depth):
    expression = {1: "V", 4: "lead::f::g::V", 8: FULL}[depth]
    chain = "a::b::c::d::e::f::g"
    lines = ["#![allow(unused_imports)]"]
    lines.extend(f"pub mod {k} {{" for k in chain.split("::"))
    lines.append(f"pub const V: u32 = {LITERAL};")
    lines.extend(["}"] * 7)
    lines.extend(
        [
            f"use {FULL};",
            "use a::b::c::d::e as lead;",
            "#[no_mangle]",
            f"pub static VALUES: [u32; {REPEATS}] = [",
        ]
    )
    lines.extend([expression.ljust(len(FULL)) + ","] * REPEATS)
    return "\n".join([*lines, "];", ""]).encode("ascii")


def derive_input(active):
    attr = "#[derive(Clone, Debug)]"
    lines = []
    for i in range(32):
        lines.append(attr if active else " " * len(attr))
        lines.append(f"pub struct Row{i} {{ pub key: u32, pub value: u64 }}")
    return ("\n".join(lines) + "\n").encode("ascii")


def sources():
    return {
        **{f"path{d}": path_input(d) for d in DEPTHS},
        "plain": derive_input(False),
        "derive": derive_input(True),
    }


def fingerprints():
    return {k: hashlib.sha256(v).hexdigest() for k, v in sources().items()}
