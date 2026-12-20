"""Derive ordinal vote tables from the raw TT-MDE RQ3 archive without executing it."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import zipfile
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path, PurePosixPath

from package_data import obtain

URL = "https://zenodo.org/api/records/21760554/files/ASE-2026.zip/content"
SHA = "6a4bdfb393ca563f57184630ae66ac88320e0607c3dac2c918d0ac2b9c30170d"
ANNOTATIONS = "results/mde-reproduce/rq3/case.mar1.delta0-0.001.delta-0.05.flat-0.01.all.csv"
PROJECTS = {"eclipse-collections": "jmh-tests", "rxjava": "jmh", "zipkin": "benchmarks"}
GAINS = (5, 20)


def signature(data):
    return hashlib.sha256(data).hexdigest()


def annotations(blob):
    rows = {}
    for r in csv.DictReader(io.StringIO(blob.decode("utf8"))):
        bench = r["bench"]
        project, stem, param = bench.split("::")
        name, idx = param.rsplit("_param_", 1)
        branch = r["mutant"]
        if project not in PROJECTS or "_HWO_" not in branch or not idx.isdigit():
            raise ValueError("Unknown experiment row")
        key = (branch, bench)
        if key in rows or r["mde_detected"] not in ("True", "False"):
            raise ValueError("Duplicate case or unknown verdict")
        rows[key] = {
            "project": project,
            "mutant": branch,
            "bench": name,
            "index": int(idx),
            "file": stem,
            "published": r["mde_detected"] == "True",
            "verdict": r["mde_verdict"],
        }
    return rows


def raw(row):
    metric = row["primaryMetric"]
    series = metric["rawData"]
    if (
        metric["scoreUnit"] != "ops/s"
        or row["measurementTime"] != "1000 ms"
        or row["forks"] != 5
        or len(series) != 5
        or any(len(s) != 100 for s in series)
    ):
        raise ValueError("Unexpected metric, interval or shape")
    if any(
        type(x) not in (int, Decimal) or not Decimal(x).is_finite() or x <= 0
        for s in series
        for x in s
    ):
        raise ValueError("Not a positive finite throughput")
    return series


def packed(a, b, gain, offset=None):
    """One bit per hit, least significant bit first in each fixed-width fork."""
    if gain not in GAINS or offset not in (None, 25):
        raise ValueError("Unknown roster")
    begin = 0 if offset is None else 50
    width = 100 - begin
    out = []
    with localcontext() as ctx:
        ctx.prec = 70
        for left, right in zip(a, b, strict=True):
            if len(left) != 100 or len(right) != 100:
                raise ValueError("Incomplete pair")
            bits = 0
            for t in range(width):
                i = t + begin
                j = begin + (t + (offset or 0)) % width
                if 100 * right[j] < (100 - gain) * left[i]:
                    bits |= 1 << t
            out.append(f"{bits:0{(width + 3) // 4}x}")
    return out


def votes(left, right):
    if left["benchmark"] != right["benchmark"] or left.get("params", {}) != right.get("params", {}):
        raise ValueError("Parameter mismatch")
    a, b = raw(left), raw(right)
    return {
        label + str(g): packed(a, b, g, offset)
        for label, offset in (("all", None), ("rotated", 25))
        for g in GAINS
    }


def members(z, project, listed):
    folder = f"results/projects/{project}/benchmark/"
    src = z.read(folder + "branch_to_buggy_files.json")
    index = json.loads(src)
    mutant = []
    for branch, paths in index.items():
        if not branch.startswith(f"v2-mde_{PROJECTS[project]}_HWO_"):
            raise ValueError("Unknown branch")
        for path in paths:
            key = PurePosixPath(path)
            if str(key.parent) != f"{folder}{branch}/{branch}" or key.suffix != ".json":
                raise ValueError("Unexpected benchmark name")
            base = key.parent.parent / (PROJECTS[project] + "-mde") / key.name
            mutant.append((branch, path, str(base)))
    rawset = [
        k
        for k in z.namelist()
        if k.startswith(folder) and k.endswith(".json") and len(k.split("/")) == 7
    ]
    bset = {k for k in rawset if "_HWO_" in k.split("/")[5]}
    aset = set(rawset) - bset
    bx = {b for _, b, _ in mutant}
    ax = {a for _, _, a in mutant}
    if len(bx) != len(mutant) or not bx <= bset or not ax <= aset:
        raise ValueError("Duplicate or missing indexed arm")
    listed[project] = {
        "index_sha256": signature(src),
        "branches": len(index),
        "indexed_pairs": len(mutant),
        "unindexed_mutant_files": len(bset - bx),
        "unindexed_baseline_files": len(aset - ax),
        "empty_unindexed_mutant": sum(z.getinfo(k).file_size == 0 for k in bset - bx),
        "empty_unindexed_baseline": sum(z.getinfo(k).file_size == 0 for k in aset - ax),
    }
    return mutant


def extract(archive):
    inventory = {}
    pairs = []
    rows = []
    exclusions = []
    with zipfile.ZipFile(archive) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate file in input package")
        source = z.read(ANNOTATIONS)
        cases = annotations(source)
        if len(cases) != 3060 or len({k[0] for k in cases}) != 81:
            raise ValueError("Check changed RQ3 source")
        for project in PROJECTS:
            print("Indexing", project, flush=True)
            for branch, b, a in sorted(members(z, project, inventory)):
                left, right = z.read(a), z.read(b)
                stem = PurePosixPath(b).stem
                pair = len(pairs)
                pairs.append(
                    {
                        "mutant": branch,
                        "file": stem,
                        "normal_sha256": signature(left),
                        "mutant_sha256": signature(right),
                    }
                )
                if not left or not right:
                    exclusions.append([pair, -1, "empty baseline" if not left else "empty mutant"])
                    continue
                A, B = [json.loads(s, parse_float=Decimal) for s in (left, right)]
                if len(A) != len(B):
                    exclusions.append([pair, -1, "different cardinality"])
                    continue
                for i, (x, y) in enumerate(zip(A, B, strict=True)):
                    name = f"{project}::{stem}::{x['benchmark']}_param_{i}"
                    if (branch, name) not in cases:
                        exclusions.append([pair, i, "outside RQ3"])
                        continue
                    r = cases.pop((branch, name))
                    try:
                        data = votes(x, y)
                    except ValueError as error:
                        exclusions.append([pair, i, str(error)])
                        continue
                    rows.append({**r, "pair": pair, "params": x.get("params", {}), "votes": data})
    if cases:
        raise ValueError(f"Missing RQ3 rows ({len(cases)})")
    table = {
        "doi": "10.5281/zenodo.21760554",
        "source": ANNOTATIONS,
        "archive": SHA,
        "csv_sha256": signature(source),
        "projects": inventory,
        "n": len(rows),
        "mutants": len({r["mutant"] for r in rows}),
        "included": dict(Counter(r["project"] for r in rows)),
        "omissions": exclusions,
    }
    return table, {"files": pairs, "records": rows}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/ttmde/ASE-2026.zip"))
    cli.add_argument("--out", type=Path, default=Path("runs/ttmde"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    table, records = extract(obtain(args.data, URL, SHA, args.fetch))
    index = args.out / "input.json"
    rawfile = args.out / "votes.json.gz"
    if args.verify:
        if table != json.loads(index.read_text()) or records != json.loads(
            gzip.decompress(rawfile.read_bytes())
        ):
            raise ValueError("Changed vote or case identity")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        index.write_text(json.dumps(table, indent=2, sort_keys=True) + "\n")
        rawfile.write_bytes(
            gzip.compress(json.dumps(records, sort_keys=True).encode(), compresslevel=6, mtime=0)
        )
    print(
        table["n"], table["mutants"], table["included"], Counter(r[-1] for r in table["omissions"])
    )


if __name__ == "__main__":
    main()
