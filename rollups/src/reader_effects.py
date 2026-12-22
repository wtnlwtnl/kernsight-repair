"""Fixed read volume with one versus two reading sites in #167996."""

from __future__ import annotations

import argparse
from pathlib import Path

from reader_shapes import HERE, LABELS, LOCK, METER, SHAPES, WIDTHS, menu, specification
from records import check
from scaling_inputs import HERE as SCAN
from scaling_results import installed, load, triplet, verify_lock
from score import write
from site_inputs import FLAGS, validated
from transfer_results import hex64


def plan():
    doc = load(LOCK)
    check(doc["fixed"] == specification(), "input or patch")
    variants = doc["variants"]
    check(
        set(variants) == set(LABELS) and variants["base"] == verify_lock()["variants"]["base"],
        "source reference",
    )
    keys = set(doc["original"])
    check(len(keys) == 2 and all(map(hex64, doc["original"].values())), "original file digests")
    for k in LABELS[1:]:
        check(
            set(variants[k]["files"]) == keys and all(map(hex64, variants[k]["files"].values())),
            "edited file digests",
        )
    trees = {x["tree"] for x in variants.values()}
    check(len(trees) == 3 and all(map(hex64, trees)), "compiler sources")
    return doc


def compare(row, data, tools, start):
    key = {k: row[k] for k in ("id", "shape", "width")}
    check(data["setting"] == row and data["tools"] == tools, "input/build pairing")
    check(data["argv"] == list(FLAGS) and data["collector"] == METER, "invocation")
    check(type(data["cpu"]) is int and data["cpu"] >= 0, "worker")
    check([x["version"] for x in data["runs"]] == row["order"], "trial order")
    for run in data["runs"]:
        check(start <= run["started"] <= run["ended"], "measurement clock")
        start = run["ended"]
        check(type(run["status"]) is int or run["status"] == "timeout", "status")
        if run["status"] == "timeout":
            continue
        check(
            hex64(run["stdout"]) and hex64(run["stderr"]) and run["stderr_bytes"] >= 0,
            "output digest",
        )
        if run["version"] == "verify":
            check("instructions" not in run, "checked compiler measured")
        else:
            check(not run["snapshots"], "checker output in profile")
    observed = data["runs"]
    inspector = observed[0]
    ref = next(r for r in observed if r["version"] == "base")

    def same(r):
        return r["status"] != "timeout" and all(
            ref.get(k) == r[k] for k in ("status", "stdout", "stderr", "stderr_bytes")
        )

    summary = dict(
        **key,
        source_bytes=row["size"],
        cpu=data["cpu"],
        **validated(inspector.get("snapshots", [])),
        stderr_bytes=ref.get("stderr_bytes", ""),
        changed=sum(not same(r) for r in observed[1:]),
        checker_changed=int(not same(inspector)),
        errors=sum(r["status"] != 0 for r in observed),
    )
    if any(r["status"] != 0 for r in observed[1:]):
        return summary, None, None
    parent, edited = [
        triplet([r["instructions"] for r in observed if r["version"] == label])
        for label in LABELS[:2]
    ]
    diff = parent - edited
    stats = dict(
        **key,
        base=parent.mid,
        inline=edited.mid,
        saved=diff.mid,
        low=diff.low,
        high=diff.high,
        pct=100 * diff.mid / parent.mid,
        low_pct=100 * diff.low / parent.low,
        high_pct=100 * diff.high / parent.high,
        pass20=int(diff.mid * 500 >= parent.mid),
        rise20=int(-diff.mid * 500 >= parent.mid),
    )
    return summary, stats, diff


def contrast(effects):
    a, b = SHAPES[:2]
    changes = []
    for small, large in zip([WIDTHS[0]] * 3, WIDTHS[1:], strict=True):
        terms = [(x, y) for x in (a, b) for y in (small, large)]
        if not all(k in effects for k in terms):
            continue
        wide = effects[a, large] - effects[b, large]
        narrow = effects[a, small] - effects[b, small]
        inc = wide - narrow
        changes.append(
            dict(
                small=small,
                large=large,
                primary=int(large == WIDTHS[-1]),
                gap_small=narrow.mid,
                gap_large=wide.mid,
                change=inc.mid,
                low=inc.low,
                high=inc.high,
            )
        )
    return changes


def report(folder, scale):
    record = plan()
    base = folder / "builds/base.json"
    check(base.read_bytes() == (scale / "builds/base.json").read_bytes(), "changed reference")
    builds, tools = installed(folder / "builds", record, LABELS)
    start = max(load(folder / "builds" / (k + ".json"))["ended"] for k in LABELS)
    support, measurements, active = [], [], {}
    source = folder / "observations"
    check({p.stem for p in source.glob("*.json")} == {r["id"] for r in menu()}, "coverage")
    for r in menu():
        q = load(source / (r["id"] + ".json"))
        counts, entry, diff = compare(r, q, tools, start)
        support.append(counts)
        if diff is not None:
            measurements.append(entry)
            active[(r["shape"], r["width"])] = diff
    check(len({q["cpu"] for q in support}) == 1, "changed CPU")
    return dict(
        builds=builds, inspections=support, measurements=measurements, change=contrast(active)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measured", type=Path, default=HERE)
    p.add_argument("--scale", type=Path, default=SCAN)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    t = report(a.measured, a.scale)
    for name, records in t.items():
        if records:
            write(a.output / (name + ".csv"), records)
    print(len(t["measurements"]), "of", len(t["inspections"]), "complete contrasts")
    print([q for q in t["change"] if q["primary"]])
