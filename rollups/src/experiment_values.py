"""Bind the article's local experimental results to the released measurements."""

from __future__ import annotations

import argparse
from pathlib import Path

from paper_values import Numbers
from records import ROOT, check


def from_bp(value):
    return f"{float(value) / 100:.3f}"


def grouped_integer(value):
    return f"{int(value):,}"


def magnitude(value):
    return f"{abs(float(value)):.3f}"


def saving(value):
    check(float(value) < 0, "increase presented as a saving")
    return magnitude(value)


def rise(value):
    check(float(value) > 0, "decrease presented as an increase")
    return magnitude(value)


def parser_edits(m):
    base = "repair/results/"
    cells = base + "contrasts"
    m.group(
        base + "behavior",
        "edit.",
        {"comparisons": ("direct_pairs", grouped_integer)},
        version="ordered",
    )
    for label in ("whole", "ordered", "peek"):
        m.group(
            base + "symbols_by_depth",
            "edit." + label + ".",
            {"self": ("symbol", grouped_integer)},
            version=label,
            input="path8",
        )
    for label in ("ordered", "inline", "peek"):
        m.group(
            cells,
            "edit." + label + ".",
            {"saving": ("delta_pct", saving)},
            version=label,
            input="path8",
        )
    m.group(cells, "edit.", {"short": ("delta_pct", rise)}, version="peek", input="path1")
    m.group(
        base + "summary",
        "edit.file.",
        {"count": "lower", "reduction": ("min_pct", saving)},
        scope="files",
        version="ordered",
    )
    m.group(
        base + "summary",
        "edit.file.",
        {"adverse": "higher", "maximum": ("max_pct", rise)},
        scope="files",
        version="peek",
    )
    for name, input_name in [("path", "path8"), ("debug", "hello_debug"), ("unused", "unused")]:
        m.group(
            base + "five_inputs",
            "edit.both.",
            {name: ("delta_pct", saving if name == "path" else rise)},
            version="both",
            input=input_name,
            baseline="parent",
            mode="link",
        )
    m.group(
        base + "generated_syntax",
        "edit.macro.",
        {"rejections": "distinct_rejections", "differences": "shifted_sources"},
        build="removed",
        family="macro",
    )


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
    parser_edits(m)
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
