"""Three-way release and parameter changes from the EMSE 2023 aggregate tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import brotli_data as source
import brotli_trial as nt
import numpy as np

from kernsight.pilot import family, subsets

PRIORITY = family(nt.RANK)
TAGS = source.RELEASES[:12]
CAPS = (None, 0, 5, 10)
KEYS = ("time", "0", "5", "10")


def version():
    return hashlib.sha256((nt.revision() + source.digest(Path(__file__))).encode()).hexdigest()


def one(row, key, levels):
    x = [int(row[f"{key}_{n}"]) for n in levels]
    if not all(y in (0, 1) for y in x) or sum(x) != 1 or row[key] != "1":
        raise ValueError("One-hot encoding mismatch")
    return levels[x.index(1)]


def scale(v, power):
    x = Decimal(v) * 10**power
    if not x.is_finite() or int(x) != x or x < 0:
        raise ValueError("Unknown decimal precision")
    return int(x)


def table(data):
    times = {}
    cv = {}
    for filename in ("measurements.csv", "deviations.csv"):
        with source.verify(data, filename).open() as f:
            for row in csv.DictReader(f, delimiter=";"):
                v = row["revision"]
                if row["root"] != "1":
                    raise ValueError("Unknown row")
                if filename == "measurements.csv":
                    q = one(row, "CompressionLevel", range(12))
                    w = one(row, "WindowSize", range(10, 25))
                    key = v, (q, w)
                    if key in times:
                        raise ValueError("Repeated configuration")
                    times[key] = (scale(row["performance"], 3), scale(row["size"], 0))
                else:
                    key = v, (int(row["CompressionLevel"]), int(row["WindowSize"]))
                    if key in cv:
                        raise ValueError("Repeated configuration deviation")
                    cv[key] = scale(row["performance"], 6)
    grid = {(s, g) for s in TAGS for g in nt.grid()}
    if (
        grid != times.keys()
        or grid != cv.keys()
        or any(
            not (0 < t < 10**8 and 0 < b < 10**10 and 0 <= cv[k] < 10**6)
            for k, (t, b) in times.items()
        )
    ):
        raise ValueError("Invalid historical tables")
    return {k: (*params, cv[k]) for k, params in times.items()}


def contrasts(matrix):
    latency, size, fraction = matrix.transpose(2, 0, 1)
    now = latency[:, 0:1]
    old = latency[:, 7:8]
    alarm = 4 * now > 5 * old
    stdev = latency * fraction
    clear = alarm & ((now - old) * 10**6 > 2 * np.maximum(stdev[:, 0:1], stdev[:, 7:8]))
    ok = (5 * latency < 4 * now) & (2 * latency <= 3 * old)
    masks = []
    for allowance in CAPS:
        flags = ok if allowance is None else ok & (100 * size <= (100 + allowance) * size[:, 0:1])
        masks.append((flags * (1 << np.arange(8))).sum(axis=1))
    return np.column_stack((alarm, clear, *masks))


def derive(data):
    rows = table(data)
    setups = nt.orientations()
    valmap = {u: j for j, u in enumerate(nt.grid())}
    idx = []
    for a, b in setups:
        idx.append(
            [
                valmap[((a if m & 1 else b)[0], (a if m & 2 else b)[1])] + (180 if m & 4 else 0)
                for m in range(8)
            ]
        )
    idx = np.array(idx)
    scheduled = nt.schedule()
    lookup = {u: j for j, u in enumerate(setups)}
    hist = []
    samples = {}
    for j, (old, now) in enumerate(itertools.pairwise(TAGS)):
        dataarray = np.asarray([rows[v, w] for v in (now, old) for w in nt.grid()], dtype=np.int64)
        hit = contrasts(dataarray[idx]).tolist()
        counts = Counter(tuple(r) for r in hit)
        hist.append([[*k, n] for k, n in sorted(counts.items())])
        for spec in scheduled:
            if spec["sham"] or spec["interval"] != j:
                continue
            which = lookup[(tuple(spec["old"][1:]), tuple(spec["new"][1:]))]
            samples[str(spec["index"])] = hit[which]
    return {"version": version(), "histograms": hist, "sample": samples}


def first(v):
    return next((m for m in PRIORITY if v & (1 << m)), 0)


def has(v, m):
    return bool(v & (1 << m))


def minimal(v, m):
    return bool(m and has(v, m) and not any(has(v, j) for j in subsets(m) if j != m))


def summarize(counts):
    s = Counter()
    for row, n in counts:
        slow, clear, t, z, f, d = row
        if (
            min(row) < 0
            or max(row) >= 256
            or not 0 <= clear <= slow <= 1
            or (z & ~f) | (f & ~d) | (d & ~t) | (t & 1)
            or bool(slow) != has(t, 7)
            or n <= 0
        ):
            raise ValueError("Inconsistent historical flags")
        s.update(rows=n, alarms=slow * n, stable=clear * n)
        for subset, include in (("slow", slow), ("clear", clear)):
            if not include:
                continue
            for name, flags in zip(KEYS, row[2:], strict=True):
                prefix = f"{subset}.{name}."
                fast = first(t)
                joint = first(flags)
                full = has(flags, 7)
                passed = has(flags, fast)
                feed = {
                    "full": full,
                    "full_excess": full and bool(joint),
                    "code_only": has(flags, 4),
                    "joint": bool(joint),
                    "retained_code": bool(joint and not joint & 4),
                    "must_revert_code": bool(joint and not any(has(flags, k) for k in (1, 2, 3))),
                    "no_scope_under_three": not joint,
                    "fast": bool(fast),
                    "postcheck": passed,
                    "veto": bool(fast and not passed),
                    "alternative": bool(joint and not passed),
                    "wider": bool(joint and joint.bit_count() > fast.bit_count()),
                    "joint_pair": joint.bit_count() == 2,
                    "joint_single": joint.bit_count() == 1,
                    "changed_choice": bool(joint and joint != fast),
                    "only_full": bool(full and not joint),
                    "no_solution": bool(not joint and not full),
                }
                if (
                    (joint and not minimal(flags, joint))
                    or (passed and joint != fast)
                    or (joint and not fast)
                ):
                    raise ValueError("Bad ordering or contraction")
                for k, x in feed.items():
                    s[prefix + k] += n * int(x)
    if s["rows"] <= 0:
        raise ValueError("Empty table")
    return dict(s)


def report(evidence):
    if evidence["version"] != version() or len(evidence["histograms"]) != 11:
        raise ValueError("Wrong release study")
    schedule = nt.schedule()
    expected = {str(s["index"]) for s in schedule if not s["sham"] and s["interval"] < 11}
    if expected != evidence["sample"].keys():
        raise ValueError("Missing sampled transitions")
    totals = Counter()
    results = {}
    for j, items in enumerate(evidence["histograms"]):
        group = {tuple(row[:-1]): row[-1] for row in items}
        if len(items) != len(group) or sum(group.values()) != 27720:
            raise ValueError("Missing contrasts")
        counted = Counter(
            tuple(evidence["sample"][k]) for k in expected if schedule[int(k)]["interval"] == j
        )
        if sum(counted.values()) != 24 or any(group.get(r, 0) < n for r, n in counted.items()):
            raise ValueError("Sample inconsistent with census")
        results[TAGS[j] + "_" + TAGS[j + 1]] = summarize(group.items())
        totals.update(group)
    return {
        "census": summarize(totals.items()),
        "by_interval": results,
        "sampled": summarize(Counter(tuple(row) for row in evidence["sample"].values()).items()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=nt.ROOT)
    parser.add_argument("--data", type=Path, default=source.DATA)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--verify-source", action="store_true")
    args = parser.parse_args()
    path = args.out / "historical.json"
    if args.verify or args.verify_source:
        baseline = json.loads(path.read_text())
        evidence = baseline["derived"]
        if args.verify_source and derive(args.data) != evidence:
            raise ValueError("Historical tables differ")
        readings = report(evidence)
        if readings != baseline["results"]:
            raise ValueError("Historical counts changed")
    else:
        evidence = derive(args.data)
        readings = report(evidence)
        args.out.mkdir(exist_ok=True, parents=True)
        with path.open("x") as f:
            json.dump({"derived": evidence, "results": readings}, f, indent=2)
            f.write("\n")
    print({k: v for k, v in readings["census"].items() if "." not in k or k.startswith("slow.5.")})


if __name__ == "__main__":
    main()
