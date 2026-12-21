"""Rescore generated path probes after checking every input and compiler identity."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from records import ROOT, check
from score import write
from syntax_inputs import BUILD, MODES, inputs


def check_cases(record, label, compiler):
    check(
        record["label"] == label == compiler["label"] and record["binaries"] == compiler["binaries"],
        "compiler mismatch",
    )
    check(record["arguments"] == MODES, "flags")
    check(record["started"] <= record["ended"] and len(record["cores"]) > 0, "run metadata")
    for (kind, name, text), row in zip(inputs(), record["cases"], strict=True):
        check(
            row["name"] == name and hashlib.sha256(text.encode()).hexdigest() == row["source"],
            "wrong syntax input",
        )
        check(all(re.fullmatch(r"[a-f0-9]{64}", row[k]) for k in ("stdout", "stderr")), "output hash")
        check(row["crash"] in (0, 1) and (row["crash"] or row["status"] in (0, 1)), "compiler exit")
        if kind == "parse":
            check(row["positions"] is None, "unexpected positions")
        else:
            for p in row["positions"]:
                check(len(p) == 4 and min(p) > 0 and p[:2] <= p[2:], "primary positions")


def compare(label, row, old):
    check(row["source"] == old["source"] and row["name"] == old["name"], "alignment")
    name = row["name"]
    kind = name.split("-")[0]
    changed = {k: int(row[k] != old[k]) for k in ("status", "stdout", "stderr", "crash", "positions")}
    return dict(
        build=label,
        family=kind,
        case=name,
        before=old["status"],
        after=row["status"],
        crash=row["crash"],
        any_change=int(any(changed.values())),
        status_diff=changed["status"],
        stdout_diff=changed["stdout"],
        stderr_diff=changed["stderr"],
        position_diff=changed["positions"],
        expected_macro_status=None if kind != "macro" else int(name[-1]),
        old_spans=json.dumps(old["positions"]) if kind == "macro" else "",
        new_spans=json.dumps(row["positions"]) if kind == "macro" else "",
    )


def summarized(label, pairs):
    groups = defaultdict(list)
    for r, digest in pairs:
        groups[r["family"]].append((r, digest))
        if r["family"] != "macro":
            groups["all_parse"].append((r, digest))
    for family, data in groups.items():
        records = [r for r, _ in data]
        counts = {
            k: sum(r[k] for r in records)
            for k in (
                "crash",
                "any_change",
                "status_diff",
                "stdout_diff",
                "stderr_diff",
                "position_diff",
            )
        }
        yield dict(
            build=label,
            family=family,
            cases=len(records),
            distinct_sources=len({d for _, d in data}),
            distinct_rejections=len({d for r, d in data if r["after"] == 1}),
            changed_sources=len({d for r, d in data if r["any_change"]}),
            shifted_sources=len({d for r, d in data if r["position_diff"]}),
            success=sum(r["after"] == 0 for r in records),
            rejection=sum(r["after"] == 1 for r in records),
            unexpected_macro_status=None
            if family != "macro"
            else sum(r["expected_macro_status"] != r["after"] for r in records),
            **counts,
        )


def collect(probes, observed):
    details = []
    totals = []
    for label in BUILD:
        path = label + ".json"
        record = json.loads((probes / path).read_bytes())
        compiler = json.loads((observed / path).read_bytes())
        check_cases(record, label, compiler)
        if label == "whole":
            reference = record["cases"]
        pairs = [
            (compare(label, r, s), r["source"])
            for r, s in zip(record["cases"], reference, strict=True)
        ]
        totals.extend(summarized(label, pairs))
        details.extend(
            r
            for r, _ in pairs
            if r["any_change"]
            or r["crash"]
            or (r["family"] == "macro" and r["after"] != r["expected_macro_status"])
        )
    return totals, details


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--probes", type=Path, default=ROOT / "repair/syntax")
    ap.add_argument("--observed", type=Path, default=ROOT / "repair/observations")
    ap.add_argument("--output", type=Path, default=ROOT / "repair/results")
    opt = ap.parse_args()
    totals, differences = collect(opt.probes, opt.observed)
    write(opt.output / "generated_syntax.csv", totals)
    if differences:
        write(opt.output / "generated_differences.csv", differences)
    print(len(totals), "groups", len(differences), "changes or unexpected results")
