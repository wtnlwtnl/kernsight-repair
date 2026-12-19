"""Generate all numeric LaTeX table cells from frozen measured results."""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "results"


def get(name):
    return json.loads((DATA / (name + ".json")).read_text())


def pct(x):
    return f"{100 * x:.1f}" if x is not None else "--"


def rows(folder, filename, records):
    lines = []
    for cells in records:
        if cells is None:
            lines.append(r"\midrule")
        else:
            lines.append(" & ".join(map(str, cells)) + r" \\")
    (folder / (filename + ".tex")).write_text("\n".join(lines) + "\n")


def amtrace(folder):
    old = get("legacy")
    raw = get("amtrace")["methods"]
    secondary = get("ablation")
    out = []
    for label, stats in [
        ("Original overlap", old["overlap"]),
        ("One-to-one overlap", old["overlap_one"]),
        ("Issued in event", old["strict"]),
    ]:
        out.append(
            [
                label,
                f"{stats['hit_segments']:,}",
                f"{stats['hit_events']:,}",
                *map(pct, (stats["p"], stats["r"], stats["f1"])),
            ]
        )
    rows(folder, "matching", out)
    out = []
    for label, v in [
        ("Shipped + reports", dict(raw["upstream"], yield1=old["strict_yield1"], yield3=None)),
        ("Shipped + new rank", raw["upstream+full-rank"]),
        ("Retuned + new rank", raw["upstream-retuned+full-rank"]),
        (None, None),
        ("Current values", raw["static"]),
        ("One scale", raw["single"]),
        ("Multiple scales", raw["full"]),
        ("New + static rank", raw["full+static-rank"]),
        (None, None),
        ("Raw + long", secondary["raw+long"]),
        ("Raw + three shifts", secondary["raw+shorts"]),
        ("Without long", secondary["without-long"]),
        ("Without derived pair", secondary["without-margin"]),
    ]:
        if label is None:
            out.append(None)
        else:
            out.append(
                [
                    label,
                    f"{v['alarms']:,}",
                    f"{v['matched']:,}",
                    pct(v["f1"]),
                    pct(v["yield1"]),
                    pct(v["yield3"]),
                ]
            )
    rows(folder, "amtrace", out)


def services(folder):
    a = get("rcaeval")["overall"]
    b = get("bayes")["overall"]
    shift = get("shift")
    c = shift["source-0.1"]["overall"]
    d = shift["local-0.1"]["overall"]
    records = []
    for name, v in [
        ("CUSUM", a["cusum"]),
        ("Robust peak", a["iqr"]),
        ("Raw level", a["static"]),
        ("One scale", a["one"]),
        ("Multiple scales", a["multi"]),
        ("Peer", a["peer"]),
        (None, None),
        ("Bayesian jump", b["bayes-map"]),
        ("Bayesian odds", b["bayes-odds"]),
        ("Scaled CUSUM", c["scaled-cusum"]),
        ("Scaled peak", c["scaled-peak"]),
        ("Relative, one", c["relative-one"]),
        ("Relative", c["relative"]),
        ("Envelope", c["envelope"]),
        (None, None),
        ("Local relative", d["relative"]),
        ("Local envelope", d["envelope"]),
    ]:
        if v is None:
            records.append(None)
        else:
            records.append(
                [
                    name,
                    v["early"],
                    v["detected"],
                    v["late_or_missed"],
                    pct(v["hit1"]),
                    pct(v["yield1"]),
                    pct(v["yield3"]),
                ]
            )
    rows(folder, "services", records)


def trials(folder):
    c = get("combined")["policy"]
    records = []
    for name, k in [
        ("First action", "blind"),
        ("Health", "health"),
        ("Health + output", "health+output"),
        ("No output check", "paired"),
        ("Top one only", "top1"),
        ("All checks", "verified"),
        (None, None),
        ("Before/after", "before-after"),
        ("Arm medians", "median-arms"),
        ("Median of gains", "median-pairs"),
        ("No health limit", "only-gain"),
    ]:
        if name is None:
            records.append(None)
            continue
        v = c[k]
        records.append(
            [
                name,
                v["applied"],
                v["success"],
                v["wrong_or_unverified"],
                v["audit_output_mismatch"],
                v["audit_timing_failure"],
            ]
        )
    rows(folder, "trials", records)
    y = get("factorial/factorial")["results"]
    records = []
    for name, k in [
        ("Total", "total"),
        ("Workers", "phase"),
        ("Delete", "necessary"),
        ("Adaptive", "adaptive"),
    ]:
        v = y["overall"][k]
        records.append(
            [
                name,
                v["commit"],
                v["wrong_proposal"],
                v["kept"],
                v["partial"],
                v["extra"],
                v["exact"],
                v["exact_common"],
            ]
        )
    rows(folder, "factorial", records)
    records = []
    x = get("jobs/jobs")["results"]["by_kind"]
    for label, k in [
        ("Single", "single"),
        ("Mixed", "mixed"),
        ("Double", "double"),
        ("Load", "load"),
        ("Steady", "steady"),
    ]:
        v = x[k]
        records.append(
            [
                label,
                v["early"],
                v["timely"],
                v["time"],
                v["excess"],
                v["contrast"],
                v["projection"],
                v["exact"],
            ]
        )
    rows(folder, "jobs", records)


def make(folder):
    amtrace(folder)
    services(folder)
    trials(folder)


if __name__ == "__main__":
    make(Path(__file__).resolve().parent / "build")
