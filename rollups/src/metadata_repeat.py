"""Compare identical Cargo inputs in two fresh locations without equating lengths with bytes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from metadata_results import BASE, evaluate, versions
from records import ROOT, check
from score import write


def table(source):
    data = {}
    for name in versions():
        v = json.loads((source / (name + ".json")).read_bytes())
        params = {
            k: v[k]
            for k in (
                "sha",
                "rustc",
                "cargo_sha256",
                "compiler",
                "archives",
                "env",
                "consumer",
                "position",
            )
        }
        for p in v["products"]:
            for f in p["files"]:
                k = name, p["profile"], f["crate"]
                check(k not in data, "duplicate file")
                data[k] = (params, f["sha256"])
    return data


def repeat(original, extra):
    first, _ = evaluate(original)
    second, summary = evaluate(extra)
    left = table(original)
    right = table(extra)
    check(len(left) == 180 and left.keys() == right.keys(), "paired metadata observations")
    rows = []
    for before, after in zip(first, second, strict=True):
        meta = {k: before[k] for k in ("variant", "profile", "crate", "group", "features")}
        key = tuple(meta[k] for k in ("variant", "profile", "crate"))
        check(all(after[k] == v for k, v in meta.items()), "unmatched row")
        check(left[key][0] == right[key][0], "software changed")
        a = before["measured"] - before["parent"]
        b = after["measured"] - after["parent"]
        rows.append(
            dict(
                **meta,
                original=before["measured"],
                repeat=after["measured"],
                shift=after["measured"] - before["measured"],
                same_digest=int(left[key][1] == right[key][1]),
                delta1=a,
                delta2=b,
                delta_shift=b - a,
                delta1_pct=before["delta_pct"],
                delta2_pct=after["delta_pct"],
                change_pp=after["delta_pct"] - before["delta_pct"],
            )
        )
    return rows, summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original", type=Path, default=BASE / "observations")
    p.add_argument("--repeat", type=Path, default=BASE / "repeat")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    detail, summary = repeat(args.original, args.repeat)
    write(args.output / "metadata_repeat.csv", detail)
    write(args.output / "metadata_repeat_groups.csv", summary)
    print(sum(d["same_digest"] for d in detail), "byte matches")
    for key in ("shift", "delta_shift", "change_pp"):
        vs = [d[key] for d in detail]
        print(key, "nonzero", sum(bool(v) for v in vs), "min", min(vs), "max", max(vs))
