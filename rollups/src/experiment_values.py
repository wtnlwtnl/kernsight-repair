"""Bind the article's local experimental results to the released measurements."""

from __future__ import annotations

import argparse
from pathlib import Path

from paper_values import Numbers
from records import ROOT, check


def from_bp(value):
    return f"{float(value) / 100:.3f}"


def report():
    m = Numbers()
    for name in ("hello_debug", "hello_opt", "unused", "derive_doc", "path8", "path1"):
        fields = {k: (k + "_bp", from_bp) for k in ("last", "min", "max")}
        fields["parent"] = ("parent_add_bp", from_bp)
        if not name.startswith("path"):
            fields["service"] = ("service_add_bp", from_bp)
        m.group(
            "factorial/results/correspondence",
            "context." + name.replace("_", "-") + ".",
            fields,
            input=name,
            mode="link" if name.startswith("hello") else "shared",
        )
    return m


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "manuscript/experiments.tex")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    numbers = report()
    data = numbers.tex(header=False).encode()
    if args.verify:
        check(args.output.read_bytes() == data, "stale article measurements")
    else:
        args.output.write_bytes(data)
    print(len(numbers.rows), "local measurements", args.output)
