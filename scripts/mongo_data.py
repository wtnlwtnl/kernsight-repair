"""Project the 2021 CC BY MongoDB archive to numeric windows and triage labels.

Source: David Daly, MongoDB Performance Test Result Dataset,
https://doi.org/10.5281/zenodo.5138516, licensed under CC BY 4.0.
See docs/mongo.md for exclusions and the interpretation of the results.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import math
import tarfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path

SOURCE = "4f1e5d0aad661d3af66b679eed52ab1f9598271afcfe7d4cdebc161140279441"
LABELS = ("true_positive", "false_positive")
KEY = ("project", "variant", "task", "test", "measurement", "args")
RATES = ("ops_per_sec", "OperationThroughput")
LATENCIES = (
    "AverageLatency",
    "LatencyMax",
    "Latency50thPercentile",
    "Latency80thPercentile",
    "Latency90thPercentile",
    "Latency95thPercentile",
    "Latency99thPercentile",
)
LENGTHS = {36: 8079, 412: 1609}


def normalize(x):
    if isinstance(x, dict):
        return {k: normalize(v) for k, v in x.items()}
    if isinstance(x, list):
        return [normalize(v) for v in x]
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


def line(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"), default=str)


def identity(info):
    return line(normalize([info.get(k) for k in KEY]))


def decreasing(data, key):
    values = [x.get(key) for x in data]
    if any(x is None for x in values):
        return -1
    return sum(y < x for x, y in itertools.pairwise(values))


@contextmanager
def source(archive, kind, cache):
    import bson

    target = f"mongodb_performance_results/expanded_metrics/{kind}.bson.gz"
    with tarfile.open(archive, "r|gz", bufsize=512 * 1024) as tar:
        for member in tar:
            if not member.isfile():
                continue
            if (
                member.name == "mongodb_performance_results/suspect_points.json"
                and kind == "change_points"
            ):
                (cache / "suspect_points.json").write_bytes(tar.extractfile(member).read())
            if member.name == target:
                with gzip.GzipFile(fileobj=tar.extractfile(member)) as f:
                    yield bson.decode_file_iter(f)
                return
    raise ValueError(f"Missing {kind}")


def project(archive, cache):
    digest = hashlib.sha256()
    with archive.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != SOURCE:
        raise ValueError("Expected the exact 2021-07-26 snapshot")
    cache.mkdir(parents=True, exist_ok=True)
    selected = defaultdict(set)
    counts = Counter()
    with (
        source(archive, "change_points", cache) as docs,
        gzip.open(cache / "alerts.gz", "wt", compresslevel=2) as raw,
    ):
        for row in docs:
            status = (row.get("triage") or {}).get("triage_status")
            counts[status] += 1
            if status not in LABELS:
                continue
            key = identity(row.get("time_series_info") or {})
            selected[key].add(row.get("order"))
            flag = [
                row.get("order"),
                status,
                row.get("percent_change"),
                row.get("z_score_change"),
                row.get("commit"),
                row.get("cedar_perf_result_id"),
                len(row.get("build_failures") or []),
                str(row.get("calculated_on")),
                str((row.get("triage") or {}).get("triaged_on")),
                str(row.get("commit_date")),
                str(row.get("_id")),
            ]
            raw.write(line([key, flag]) + "\n")
    found = Counter()
    total = nobs = 0
    with (
        source(archive, "time_series", cache) as docs,
        gzip.open(cache / "values.gz", "wt", compresslevel=3) as raw,
    ):
        for row in docs:
            data = row.get("data") or []
            total += 1
            nobs += len(data)
            k = identity(row)
            if k not in selected:
                continue
            found[k] += 1
            ids = [
                (j, v.get("commit"), v.get("cedar_perf_result_id"))
                for j, v in enumerate(data)
                if v.get("order") in selected[k]
            ]
            flags = {
                name: decreasing(data, name) for name in ("order", "commit_date", "evg_create_date")
            }
            raw.write(
                line(
                    [k, ids, flags, [v.get("order") for v in data], [v.get("value") for v in data]]
                )
                + "\n"
            )
    meta = {
        "total": total,
        "nobs": nobs,
        "triage": counts,
        "keys": len(selected),
        "matched": len(found),
        "matches": sum(found.values()),
    }
    (cache / "meta.json").write_text(json.dumps(meta))


def exclusion(info, suspect, flags, orders, marks, alert, values):
    if suspect:
        return "suspect"
    if any(t <= s for s, t in itertools.pairwise(orders)):
        return "order"
    if flags["evg_create_date"] or flags["commit_date"]:
        return "dates"
    if alert[0] not in marks:
        return "missing_order"
    j, commit, cedar = marks[alert[0]]
    if alert[4] and alert[4] != commit:
        return "commit"
    if not cedar or cedar != alert[5]:
        return "result_id"
    if info[4] not in RATES + LATENCIES:
        return "field"
    if not all(type(t) in (float, int) and t > 0 and math.isfinite(t) for t in values):
        return "nonpositive_or_missing"
    if j < 24 or j + 12 > len(values):
        return "window"
    return None


def reduce(cache):
    meta = json.loads((cache / "meta.json").read_text())
    audit = {k: meta[k] for k in ("total", "nobs", "triage", "keys", "matched", "matches")}
    if audit["matched"] != audit["matches"]:
        raise ValueError("Non-unique series key")
    suspect = set(map(identity, json.loads((cache / "suspect_points.json").read_text())))
    alerts = defaultdict(dict)
    with gzip.open(cache / "alerts.gz", "rt") as src:
        for key, r in map(json.loads, src):
            if r[1] not in LABELS or r[0] in alerts[key]:
                raise ValueError("Ambiguous triage")
            alerts[key][r[0]] = r
    excluded = Counter()
    out = []
    with gzip.open(cache / "values.gz", "rt") as src:
        for key, ids, flags, orders, values in map(json.loads, src):
            info = json.loads(key)
            marks = {orders[j]: (j, c, a) for j, c, a in ids}
            for at, alert in alerts.pop(key).items():
                why = exclusion(info, key in suspect, flags, orders, marks, alert, values)
                if why:
                    excluded[why] += 1
                    continue
                j, commit, _ = marks[at]
                offset = 400 if j >= 400 else 24
                out.append(
                    {
                        "id": alert[-1],
                        "project": info[0],
                        "order": at,
                        "commit": commit or f"{info[0]}:{at}",
                        "series": hashlib.sha256(key.encode()).hexdigest(),
                        "test": hashlib.sha256(line(info[2:4]).encode()).hexdigest(),
                        "metric": info[4],
                        "percent_change": alert[2],
                        "label": alert[1],
                        "values": values[j - offset : j + 12],
                    }
                )
    excluded["missing_series"] = sum(len(v) for v in alerts.values())
    audit.update(
        sha256=SOURCE, excluded=dict(excluded), suspect_keys=len(suspect), eligible=len(out)
    )
    if len(out) + sum(excluded.values()) != sum(audit["triage"][t] for t in LABELS):
        raise ValueError("Alert count does not balance")
    return audit, sorted(out, key=lambda r: r["id"])


def check(rows):
    if (
        len(rows) != LENGTHS[36]
        or sum(len(r["values"]) == 412 for r in rows) != LENGTHS[412]
        or len({r["id"] for r in rows}) != len(rows)
    ):
        raise ValueError("Unexpected window count")
    for row in rows:
        v = row["values"]
        if (
            len(v) not in LENGTHS
            or row["label"] not in LABELS
            or row["metric"] not in RATES + LATENCIES
            or not math.isfinite(row["percent_change"])
            or not all(x > 0 and math.isfinite(x) for x in v)
        ):
            raise ValueError("Unexpected window contents")


def load(root):
    with gzip.open(root / "windows.jsonl.gz", "rt") as src:
        rows = list(map(json.loads, src))
    check(rows)
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="Original .tgz file. Requires pymongo 4.20.3")
    cli.add_argument("--cache", type=Path, default=Path("data/mongo"))
    cli.add_argument("--out", type=Path, default=Path("runs/mongo"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.archive:
        project(args.archive, args.cache)
    audit, rows = reduce(args.cache)
    check(rows)
    path = args.out / "cohort.json"
    if args.verify:
        if audit != json.loads(path.read_text()) or rows != load(args.out):
            raise ValueError("Projection changed")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / "windows.jsonl.gz").open("xb") as handle:
            raw = "".join(line(x) + "\n" for x in rows)
            handle.write(gzip.compress(raw.encode(), mtime=0))
        with path.open("x") as handle:
            json.dump(audit, handle, indent=2, sort_keys=True)
            handle.write("\n")
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
