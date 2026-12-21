"""Check version identities and compute local results without replacing any missing archive cell."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from confirmation_inputs import HERE, ORDER
from records import check, rows
from score import write
from transport import MARGINS, verified

ROLES = "pwrs"


def compare(values, bp, separated):
    def pair(left, right):
        a = values[left].low if separated else values[left].mid
        b = values[right].high if separated else values[right].mid
        return int(a > b and (a - b) * 10000 >= bp * b), (a - b) * 10000 / b

    bits = {}
    for tag in ("wp", "rp", "sp", "rs"):
        hit, change = pair(*tag)
        bits[tag] = hit
        bits[tag + "_bp"] = change
    return dict(
        **bits,
        match_r=bits["wp"] * bits["rp"],
        match_s=bits["wp"] * bits["sp"],
        difference=bits["wp"] * (bits["rp"] - bits["sp"]),
    )


def events(table):
    dimensions = ("window", "event", "workers", "margin", "estimate")
    groups = defaultdict(list)
    for row in table:
        groups[tuple(row[name] for name in dimensions)].append(row)
    for key, group in groups.items():
        expected = {int(r["cell"]) for r in rows(HERE / "menu.csv") if int(r["event"]) == key[1]}
        present = {r["cell"] for r in group}
        if present != expected:
            continue
        check(len(group) == len(present), "duplicate key")
        a = sum(r["match_r"] for r in group)
        b = sum(r["match_s"] for r in group)
        yield dict(
            **dict(zip(dimensions, key, strict=True)),
            d=len(group),
            joint=sum(r["wp"] for r in group),
            r=a,
            s=b,
            both=sum(r["match_r"] * r["match_s"] for r in group),
            coverage_r=a / len(group),
            coverage_s=b / len(group),
            difference=(a - b) / len(group),
        )


def analyze(observed, output, partial=False):
    inputs = json.loads((HERE / "inputs.json").read_bytes())
    table = []
    sources = []
    status = []
    bins = {}
    tools = set()
    valid = set()
    for item in rows(HERE / "menu.csv"):
        event, cell = int(item["event"]), int(item["cell"])
        check(event in ORDER, "unknown event")
        order = list(ROLES)
        random.Random(f"167563-{event}").shuffle(order)
        key = dict(window=item["window"], event=event, cell=cell, workers=int(item["local_workers"]))
        values = {}
        invocations = set()
        for position, role in enumerate(order, 1):
            filename = f"{event}-{role}-{cell}.json"
            valid.add(filename)
            path = observed / filename
            if not path.exists():
                continue
            rec = json.loads(path.read_bytes())
            point, argv = verified(rec, item, role, position, inputs, True)
            check(rec["accumulated"] is True, "setup for patched incremental workloads")
            check(bins.setdefault(rec["sha"], rec["archives"]) == rec["archives"], "archive drift")
            invocations.add(argv)
            tools.add((rec["cargo"], rec["valgrind"]))
            values[role] = point
            sources.append(
                dict(
                    **key,
                    role=role,
                    position=position,
                    cpu=rec["cpu"][0],
                    sha=rec["sha"],
                    command=argv,
                    **point._asdict(),
                    spread_bp=10000 * (point.high - point.low) / point.mid,
                )
            )
        status.append(
            dict(**key, observed=len(values), missing="".join(k for k in ROLES if k not in values))
        )
        check(len(invocations) <= 1, f"commands differ {event} {cell}")
        if len(values) < len(ROLES):
            check(partial, f"incomplete measurement {event} {cell}")
            continue
        for margin in MARGINS:
            for separated in (False, True):
                result = compare(values, margin, separated)
                table.append(
                    dict(**key, margin=margin, estimate="ranges" if separated else "median", **result)
                )
    check({p.name for p in observed.glob("*.json")} <= valid, "unexpected observation")
    check(len(tools) <= 1, "tool mismatch")
    summary = list(events(table))
    for name, values in (
        ("support", status),
        ("audit", sources),
        ("keys", table),
        ("events", summary),
    ):
        if values:
            write(output / (name + ".csv"), values)
    print("Verified", len(sources), "records out of", len(valid))
    for row in summary:
        if row["margin"] == 20:
            print(
                row["event"],
                row["estimate"],
                row["d"],
                "keys, W",
                row["joint"],
                "R",
                row["r"],
                "S",
                row["s"],
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations")
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    if a.partial and a.output.resolve() == (HERE / "results").resolve():
        p.error("use a different location for partial calculations")
    analyze(a.observed, a.output, a.partial)
