"""Hold field-read counts fixed while changing the number of distinct reader definitions."""

from __future__ import annotations

import json

from records import check
from scaling_inputs import BUNDLE, VGCMD, sha
from scaling_inputs import LOCK as SCAN
from site_inputs import FLAGS
from site_inputs import HERE as SITES

HERE = SITES / "width"
LOCK = HERE / "inputs.json"
WIDTHS = (8, 64, 256, 614)
SHAPES = ("one", "two", "ordinary")
LABELS = ("base", "inline", "verify")
METER = [*VGCMD, "--log-file=profile"]
SILENCED = (*FLAGS, "--cap-lints=allow")
BODIES = ("a", "b")
TAG = "#[rustc_trivial_field_reads]\n"


def readers(kind, n):
    check(kind in SHAPES and n in WIDTHS and n % 2 == 0, "input")
    if kind == "two":
        return (list(range(n)), list(range(n)))
    return tuple(list(range(lo, lo + n // 2)) * 2 for lo in (0, n // 2))


def fixture(kind, n):
    fields = [f"f{k:03}" for k in range(n)]
    attrs = "#![feature(rustc_attrs)]\n#![allow(internal_features)]\n"
    definition = "struct Fields {\n" + "".join(f"    {f}: u8,\n" for f in fields) + "}\n"
    code = attrs + definition
    for name, indices in zip(BODIES, readers(kind, n), strict=True):
        if kind != "ordinary":
            code += TAG
        code += f"fn {name}(x: &Fields) -> u8 {{\n    let mut v = 0u8;\n"
        code += "".join(f"    v ^= x.{fields[i]};\n" for i in indices) + "    v\n}\n"
    code += "fn main() {\n    let x = Fields {\n"
    code += "".join(f"        {f}: 42,\n" for f in fields)
    code += "    };\n    let _ = a(&x) ^ b(&x);\n}\n"
    return code.encode()


def menu():
    for j, n in enumerate(WIDTHS):
        for i, shape in enumerate(SHAPES):
            a, b = LABELS[:2] if (i + j) % 2 == 0 else LABELS[1::-1]
            data = fixture(shape, n)
            yield dict(
                id=f"{shape}-{n}",
                width=n,
                shape=shape,
                source=sha(data),
                size=len(data),
                order=["verify", a, b, b, a, a, b],
            )


def specification():
    prior = json.loads(SCAN.read_bytes())
    check(prior["fixed"]["revision"] == BUNDLE, "host revision")
    return dict(
        revision=BUNDLE,
        earlier_lock=sha(SCAN.read_bytes()),
        patches={k: sha((SITES / (k + ".patch")).read_bytes()) for k in LABELS[1:]},
        base=prior["variants"]["base"]["tree"],
        command=list(FLAGS),
        collector=METER,
        inputs=list(menu()),
    )
