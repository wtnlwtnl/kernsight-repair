"""Independently count archive members and isolate a marker sensitivity analysis.

Listing input comes from GNU tar -tzf, kept locally. The public index positions
are used only in sensitivity analysis. No archive file is extracted by this script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from kernsight import propagation_study as st

SNAPSHOT = Path(__file__).resolve().parents[1] / "manifests" / "propagation.json"
BASE = {
    name + "_" + source + ".parquet"
    for name in ("normal", "abnormal")
    for source in ("logs", "metrics", "metrics_histogram", "metrics_sum", "traces")
}
BASE.update(("", ".finished", "injection.json", "env.json", "conclusion.parquet"))


def inventory(lines, full, review):
    names = {}
    counts = Counter()
    for raw in lines:
        case, name = raw.removesuffix("\n").split("/")
        uid = hashlib.sha256(case.encode()).hexdigest()
        if not case or name in names.setdefault(uid, set()):
            raise ValueError("Missing name or repeated file")
        names[uid].add(name)
        counts[name or "directory"] += 1
    if not all(files - {".invalid"} == BASE for files in names.values()):
        raise ValueError("Unexpected archive layout")
    ids = [row["id"] for row in full]
    caches = {row["id"]: row["sha256"] for row in full}
    if set(ids) != set(names) or len(ids) != len(names):
        raise ValueError("Header enumeration and extraction disagree")
    overlap = sum(caches.get(row["id"]) == row["sha256"] for row in review)
    return {
        "entries": sum(counts.values()),
        "directories": len(names),
        "counts": dict(sorted(counts.items())),
        "review_sample": len(review),
        "review_overlap": overlap,
        "marked": [i for i, k in enumerate(ids) if ".invalid" in names[k]],
    }


def prepare(listing, runs, summary):
    source = runs / "propagation-input"
    full = json.loads((source / "index.json").read_text())
    review = json.loads((runs / "propagation-sample/index.json").read_text())
    if full["sample"] or not review["sample"]:
        raise ValueError("Unexpected samples")
    with listing.open("r", encoding="utf8") as f:
        counts = inventory(f, full["records"], review["records"])
    dest = runs / "unmarked-input"
    if dest.exists() or summary.exists():
        raise FileExistsError("Use a fresh sensitivity folder")
    reduced = []
    with TemporaryDirectory(dir=runs) as tmp:
        stage = Path(tmp) / "input"
        stage.mkdir()
        for i, row in enumerate(full["records"]):
            if row["index"] != i or row["file"] != f"{i:05}.npz":
                raise ValueError("Nonstandard extraction order")
            if i in counts["marked"]:
                continue
            new = dict(row, index=len(reduced), file=f"{len(reduced):05}.npz")
            shutil.copyfile(source / row["file"], stage / new["file"])
            reduced.append(new)
        (stage / "index.json").write_text(json.dumps(dict(full, records=reduced), indent=2) + "\n")
        stage.rename(dest)
    summary.parent.mkdir(parents=True, exist_ok=True)
    with summary.open("x") as f:
        print(json.dumps(counts, indent=2), file=f)
    print(
        f"{counts['directories']} records, {counts['review_overlap']} also in review sample, {len(reduced)} without marker"
    )


def index(path):
    with np.load(path / "evidence/index.npz", allow_pickle=False) as a:
        return pd.DataFrame(a["meta"], columns=st.INFO), pd.DataFrame(
            a["reports"], columns=a["fields"]
        )


def rebuild(runs):
    full = runs / "propagation"
    audit = json.loads((full / "headers.json").read_text())
    spec = json.loads(SNAPSHOT.read_text())
    meta, reports = index(full)
    n = len(meta)
    flags = audit["marked"]
    if flags != sorted(set(flags)) or not all(0 <= i < n for i in flags):
        raise ValueError("Invalid marker positions")
    expected = {k or "directory": n for k in BASE}
    expected[".invalid"] = len(flags)
    if (
        n != spec["full"]["records"]
        or audit["directories"] != n
        or audit["counts"] != expected
        or audit["entries"] != sum(expected.values())
        or audit["review_overlap"] != audit["review_sample"]
        or audit["review_sample"] != spec["sample"]["records"]
    ):
        raise ValueError("Archive census differs")
    ret = {"marked": len(flags), "short_marked": int((~st.observable(meta.iloc[flags])).sum())}
    clean = np.flatnonzero(~meta.index.isin(flags))
    smaller, stats = index(runs / "unmarked")
    for expected_df, actual in ((meta, smaller), (reports, stats)):
        expected_df = expected_df.iloc[clean].reset_index(drop=True)
        if "start" in expected_df:
            expected_df[["start", "end"]] -= expected_df.start.min()
        if not expected_df.equals(actual):
            raise ValueError("Refit does not match the unmarked population")
    for name in ("group", "time"):
        frames = []
        for k, (_, cal, test) in st.split(meta).items():
            if not k.startswith(name):
                continue
            with np.load(full / "evidence" / (k + ".npz"), allow_pickle=False) as f:
                part = {x: f[x] for x in f.files}
            st._validate(cal, test, part)
            _, obs = st.observations(meta.loc[test], part, 0.1)
            frames.append(obs)
        all_rows = pd.concat(frames, ignore_index=True)
        sub = all_rows.loc[all_rows["index"].isin(clean)]
        ret[name] = st.compile_tables([sub], 0.1, name)
    return ret


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("runs"))
    g = p.add_mutually_exclusive_group()
    g.add_argument("--listing", type=Path)
    g.add_argument("--verify", action="store_true")
    args = p.parse_args()
    full = args.root / "propagation"
    if args.listing:
        prepare(args.listing, args.root, full / "headers.json")
        return
    results = rebuild(args.root)
    file = full / "audit.json"
    if args.verify:
        if results != json.loads(file.read_text()):
            raise ValueError("Marker sensitivity differs")
        print("Verified trial coverage and unmarked test sensitivity")
    else:
        with file.open("x") as f:
            print(json.dumps(results, indent=2, allow_nan=False), file=f)
        print("Wrote", file)


if __name__ == "__main__":
    main()
