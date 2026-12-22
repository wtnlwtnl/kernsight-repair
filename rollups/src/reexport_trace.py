"""Account for the opposite movements of two incremental checks after keeping reexports."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

from blob_profile import label
from records import check
from reexport_cases import BASE, HERE, ORIGINAL, VERSIONS
from score import write
from transfer_results import hex64

CELLS = (184, 185, 295)
W = "1111"
AREAS = ("resolver", "unknown", "other")


def anchor(version, cell, original=BASE, edits=HERE):
    path = (original if version in ORIGINAL else edits) / "observations"
    ref = json.loads((path / f"{version}-{cell}.json").read_bytes())
    check(ref["cell"] == cell and ref["label"] == version, "trace input")
    return ref


def identity(measured, ref):
    for key in (
        "argv",
        "tool",
        "cargo_args",
        "cargo",
        "valgrind",
        "controls",
        "label",
        "binaries",
        "cell",
        "input",
    ):
        check(measured[key] == ref[key], "changed profile field " + key)


def classify(name):
    if "rustc_resolve" in name:
        return "resolver"
    return "unknown" if name.startswith("???") else "other"


def read_row(folder, version, k, original, edits, *, by_object=False):
    path = folder / f"{version}-{k}.json.gz"
    doc = json.loads(gzip.decompress(path.read_bytes()))
    ref = anchor(version, k, original, edits)
    identity(doc, ref)
    runs = doc["runs"]
    counts = doc["counts"]
    check(all(("flags" in r) == by_object for r in runs), "unexpected profiler")
    check(
        len(runs) == len(ref["runs"]) == 3
        and [p["repeat"] for p in runs] == [p["repeat"] for p in ref["runs"]],
        "profiles",
    )
    check(
        all(
            label(s) == s and len(v) == 3 and all(type(i) is int and i >= 0 for i in v)
            for s, v in counts.items()
        ),
        "invalid function label or count",
    )
    vectors = []
    for i, r in enumerate(runs):
        values = Counter({s: v[i] for s, v in counts.items()})
        check(
            hex64(r["trace"]) and r["instructions"] == r["log_total"] == values.total() > 0,
            "trace total",
        )
        check(
            r["finished"] >= r["started"] >= max(t["finished"] for t in ref["runs"]),
            "trace chronology",
        )
        vectors.append(values)
    return vectors, median(t["instructions"] for t in ref["runs"])


def groups(v):
    d = Counter()
    for name, value in v.items():
        d[classify(name)] += value
    check(set(d) <= set(AREAS) and sum(d.values()) == sum(v.values()), "disjoint areas")
    return d


def by_total(vectors):
    order = sorted(range(len(vectors)), key=lambda i: vectors[i].total())
    return order[1]


def account(target, baseline):
    a = by_total(target)
    b = by_total(baseline)
    left, right = target[a], baseline[b]
    delta = left.total() - right.total()
    areas = []
    for key in ("total", *AREAS):

        def part(v, k=key):
            return v.total() if k == "total" else groups(v)[k]

        change = part(left) - part(right)
        values = [part(x) - part(y) for x in target for y in baseline]
        half = delta != 0 and change * delta > 0 and abs(2 * change) >= abs(delta)
        areas.append(
            dict(
                area=key,
                candidate=part(left),
                base=part(right),
                change=change,
                low=min(values),
                high=max(values),
                same_half=int(half),
            )
        )
    check(sum(t["change"] for t in areas[1:]) == delta, "grouped instruction change")
    labels = sorted(set(left) | set(right))
    diffs = {s: left[s] - right[s] for s in labels}
    check(sum(diffs.values()) == delta, "net profile")
    top = []
    for direction, sign in (("increase", 1), ("decrease", -1)):
        names = sorted((s for s in labels if diffs[s] * sign > 0), key=lambda s: -diffs[s] * sign)
        for rank, s in enumerate(names[:10], 1):
            pairs = [x[s] - y[s] for x in target for y in baseline]
            top.append(
                dict(
                    direction=direction,
                    rank=rank,
                    label=s,
                    area=classify(s),
                    change=diffs[s],
                    low=min(pairs),
                    high=max(pairs),
                )
            )
    return areas, top


def tables(folder, original, edits):
    expected = {f"{v}-{k}.json.gz" for v in VERSIONS for k in CELLS}
    check({x.name for x in folder.glob("*.json.gz")} == expected, "trace menu")
    totals = []
    ranks = []
    for k in CELLS:
        data = {v: read_row(folder, v, k, original, edits) for v in VERSIONS}
        baseline, old = data[W]
        for version in VERSIONS:
            if version == W:
                continue
            candidate, prior = data[version]
            change = prior - old
            areas, top = account(candidate, baseline)
            ids = dict(cell=k, version=version)
            totals.extend(dict(**ids, earlier_change=change, **v) for v in areas)
            ranks.extend(dict(**ids, **v) for v in top)
    return dict(trace_areas=totals, trace_ranks=ranks)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=HERE / "traces")
    p.add_argument("--original", type=Path, default=BASE)
    p.add_argument("--edits", type=Path, default=HERE)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    data = tables(a.folder, a.original, a.edits)
    for name, items in data.items():
        write(a.output / (name + ".csv"), items)
    for r in data["trace_areas"]:
        if r["area"] == "total":
            print(r["cell"], r["version"], r["earlier_change"], r["change"], r["low"], r["high"])
