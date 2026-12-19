"""Independent tables, ordered exact reductions and fixed workload distributions."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path

import grade_external as grades
import landscape_data as source
import numpy as np
import workload_trial as workloads

from kernsight import reduction

PROPOSALS = 4096
DIMS = (2, 3, 6, 8)
GAINS = (10, 20, 30)
CRITERIA = {
    "LLVM": ("LLVM", False, ()),
    "SQLite": ("SQLite", False, ()),
    "SQLite_reverse": ("SQLite", True, ()),
    "Apache": ("Apache", True, ()),
    "Apache_seven": ("Apache", True, ("250_250_result.csv",)),
}


def version():
    state = hashlib.sha256(source.revision().encode())
    state.update(grades.version().encode())
    for path in (Path(__file__), Path(reduction.__file__)):
        state.update(path.read_bytes())
    return state.hexdigest()


def draw(name, d, options):
    locked = {"AcceptFilter", "SQLITE_SECURE_DELETE"}
    legal = [i for i, k in enumerate(options) if k not in locked]
    sizes = [len(v) for v in source.GRID[name]]
    steps = [math.prod(sizes[j + 1 :]) for j in range(len(sizes))]
    if len(sizes) != len(options):
        raise ValueError("Missing dimension")
    rand = random.Random(f"layout-52781:{name}:{d}")
    widths = 1 << d
    rows = np.empty((PROPOSALS, widths), dtype=np.int32)
    for i in range(PROPOSALS):
        values = [rand.randrange(n) for n in sizes]
        keys = sorted(rand.sample(legal, d))
        start = sum(z * k for z, k in zip(values, steps, strict=True))
        vertices = [start]
        for j in keys:
            other = rand.randrange(sizes[j] - 1)
            other += int(other >= values[j])
            shift = steps[j] * (other - values[j])
            vertices += [old + shift for old in vertices]
        rows[i] = vertices
    if int(rows.min()) < 0 or int(rows.max()) >= math.prod(sizes):
        raise ValueError("Unknown configuration")
    return rows


def key(label, d):
    return f"{label}_d{d}"


def events(table, vertices, higher):
    """Return a validity vector and one bit per named workload for each candidate."""
    n = len(table)
    shape = (len(GAINS), len(vertices), vertices.shape[1])
    passed = np.zeros(shape, dtype=np.uint16)
    ok = np.ones(len(vertices), dtype=bool)
    if not 1 <= n < 16:
        raise ValueError("Invalid number of workloads")
    for j, row in enumerate(table):
        cost = row[vertices]
        ok &= np.all(cost > 0, axis=1)
        now, old = cost[:, 0:1], cost[:, -1:]
        if np.any(cost < 0) or int(cost.max()) > np.iinfo(np.int64).max // 100:
            raise ValueError("Unsafe measurement range")
        allowed = (3 * cost >= 2 * old) if higher else (2 * cost <= 3 * old)
        for k, g in enumerate(GAINS):
            # If cost is reciprocal then 1/q < u/q0 iff q0 < u*q.
            fast = (100 * now < (100 - g) * cost) if higher else (100 * cost < (100 - g) * now)
            passed[k] |= (allowed & fast).astype(np.uint16) << j
    return ok, passed[:, ok, :]


def metadata(name, labels, records, plan):
    widths = source.configuration_count(name)
    return {
        "source": name,
        "options": plan["options"],
        "workloads": labels,
        "grid": widths,
        "records": records,
        "table_rows": sum(x["rows"] for x in records),
        "usable_entries": sum(x["usable"] for x in records),
        "common_configurations": plan["common"],
        "file": source.SOURCES[name]["sha256"],
        "matrix": plan["sha256"],
    }


def derive(cache):
    rows = {}
    meta = {}
    for system in source.GRID:
        matrix, plan = source.cached(cache, system)
        for label, (name, higher, omit) in CRITERIA.items():
            if name != system:
                continue
            subset = [
                i for i, x in enumerate(plan["records"]) if Path(x["member"]).name not in omit
            ]
            labels = [Path(plan["records"][i]["member"]).name for i in subset]
            if len(labels) + len(omit) != matrix.shape[0]:
                raise ValueError("Workload selection does not match proposal")
            desc = metadata(name, labels, plan["records"], plan)
            meta[label] = desc
            table = [matrix[j] for j in subset]
            if omit:
                common = np.ones(matrix.shape[1], dtype=bool)
                for group in table:
                    common &= group > 0
                desc["common_configurations"] = int(common.sum())
            for d in DIMS:
                vertices = draw(system, d, plan["options"])
                ok, bits = events(table, vertices, higher)
                handle = key(label, d)
                rows[handle + "_valid"] = ok
                rows[handle + "_bits"] = bits
        del table, matrix
    return meta, rows


def audit_reductions(bits, n, d, ids):
    matrix = 2 * workloads.POPCOUNT[bits] > n
    order = tuple(1 << j for j in range(d))
    # Do not feed the exhaustive set to the search except through exact cached queries.
    fixed = {
        "queries": 0,
        "selected": 0,
        "members": 0,
        "queries_initial_hit": 0,
        "min_cardinality": 0,
        "one_deletion": 0,
        "minimal": 0,
        "excess": 0,
        "larger_than_smallest": 0,
    }
    table = {
        rule: dict(fixed) for rule in ("size", "ddmin", "ddmin_reverse", "delete", "delete_reverse")
    }
    full = any_hit = full_missed = 0
    examples = {}
    for index, flags in zip(ids, matrix.tolist(), strict=True):
        possible = [m for m, v in enumerate(flags) if v]
        if flags[0]:
            raise ValueError("Empty action passes")
        if flags[-1]:
            full += 1
        if possible:
            any_hit += 1
            full_missed += int(not flags[-1])
        minimum = min((m.bit_count() for m in possible), default=0)
        for label, totals in table.items():
            scope = order[::-1] if label.endswith("_reverse") else order
            report = reduction.search(label.split("_")[0], scope, flags.__getitem__)
            m = report.selected
            totals["queries"] += len(report.queries)
            if flags[-1]:
                totals["queries_initial_hit"] += len(report.queries)
            if (label == "size" and m.bit_count() != minimum) or (
                label != "size" and bool(m) != flags[-1]
            ):
                raise ValueError("Incorrect starting state or enumeration")
            if not m:
                continue
            if not flags[m] or any(flags[m ^ x] for x in order if x & m):
                raise ValueError("Search lost one-deletion minimality")
            smaller = [u for u in possible if u != m and u & m == u]
            totals["selected"] += 1
            totals["members"] += m.bit_count()
            totals["one_deletion"] += 1
            totals["min_cardinality"] += int(m.bit_count() == minimum)
            totals["minimal"] += int(not smaller)
            totals["excess"] += int(bool(smaller))
            totals["larger_than_smallest"] += int(m.bit_count() > minimum)
            if smaller and label not in examples:
                examples[label] = {
                    "index": int(index),
                    "returned": m,
                    "queries": list(report.queries),
                    "smaller": min(smaller, key=lambda k: (k.bit_count(), k)),
                }
    if any(
        t["excess"] + t["minimal"] != t["selected"]
        or t["one_deletion"] != t["selected"]
        or t["min_cardinality"] + t["larger_than_smallest"] != t["selected"]
        for t in table.values()
    ):
        raise ValueError("Incomplete accounting")
    return {
        "opportunity": any_hit,
        "full": full,
        "missed_start": full_missed,
        "policies": table,
        "examples": examples,
    }


def compare(meta, rows):
    summaries = {}
    if set(meta) != set(CRITERIA) or len(rows) != 2 * len(CRITERIA) * len(DIMS):
        raise ValueError("Incomplete external data")
    for label, (name, _, omit) in CRITERIA.items():
        desc = meta[label]
        n = len(desc["workloads"])
        if (
            desc["file"] != source.SOURCES[name]["sha256"]
            or desc["source"] != name
            or n + len(omit) != source.SOURCES[name]["members"]
        ):
            raise ValueError("Source mismatch")
        studies = {}
        for d in DIMS:
            handle = key(label, d)
            valid = rows[handle + "_valid"]
            bits = rows[handle + "_bits"]
            if (
                valid.shape != (PROPOSALS,)
                or valid.dtype != np.bool_
                or bits.dtype != np.uint16
                or bits.shape != (len(GAINS), int(valid.sum()), 1 << d)
                or bits[:, :, 0].any()
                or (bits >= 1 << n).any()
                or (bits[1:] & ~bits[:-1]).any()
            ):
                raise ValueError("Invalid or inconsistent endpoint indicators")
            trials = draw(name, d, desc["options"])
            identities = [(int(v[0]), int(v[-1])) for v in trials]
            kept = [v for v, x in zip(identities, valid, strict=True) if x]
            record = {
                "proposed": PROPOSALS,
                "eligible": len(kept),
                "unique": len(set(kept)),
                "duplicates": len(identities) - len(set(identities)),
            }
            studies[str(d)] = record
            if not kept:
                print(label, d, "No complete cases", flush=True)
                continue
            for pct, cells in zip(GAINS, bits, strict=True):
                report = audit_reductions(cells, n, d, np.flatnonzero(valid))
                counts, _ = workloads.census(cells, d, n)
                if (
                    report["full"] != counts["full"]
                    or report["opportunity"] < counts["opportunity"]
                ):
                    raise ValueError("Inconsistent opportunity count")
                report["census"] = counts
                if pct == 20 and d in (2, 3):
                    report["pilot"] = grades.assess(workloads.ballots(cells, n, d, False), d)
                record[str(pct)] = report
            main = record["20"]
            print(
                label,
                d,
                len(kept),
                main["opportunity"],
                main["full"],
                main["policies"]["ddmin"]["excess"],
                flush=True,
            )
        summaries[label] = studies
    return {"version": version(), "input": meta, "results": summaries}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, default=Path("runs/landscape-cache"))
    cli.add_argument("--out", type=Path, default=Path("runs/landscape"))
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--verify-source", action="store_true")
    args = cli.parse_args()
    summary = args.out / "landscape.json"
    votes = args.out / "claims.npz"
    if args.verify or args.verify_source:
        baseline = json.loads(summary.read_text())
        with np.load(votes, allow_pickle=False) as archive:
            rows = {k: archive[k] for k in archive.files}
        if args.verify_source:
            meta, complete = derive(args.cache)
            if (
                meta != baseline["input"]
                or complete.keys() != rows.keys()
                or any(not np.array_equal(complete[k], z) for k, z in rows.items())
            ):
                raise ValueError("Derived indicators changed")
        if compare(baseline["input"], rows) != baseline:
            raise ValueError("Changed policy or census values")
    else:
        if summary.exists() or votes.exists():
            raise FileExistsError("Use a new output directory")
        meta, rows = derive(args.cache)
        result = compare(meta, rows)
        args.out.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(votes, **rows)
        summary.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
