"""Read the CppPerf ASE 2026 dataset as JSON. Never extract or run a build."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import zipfile
from collections import Counter
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

URL = "https://zenodo.org/api/records/20097425/files/CppPerf-main.zip/content"
SHA256 = "e34b5da0881311872499cb6fa7624b67410e417bd543053afe17865daeddc7df"
FILE = "clocks.jsonl.gz"
PREFIX = "CppPerf-main/data/dataset/"
CONFIG = {
    "warmup_runs": 1,
    "measurement_runs": 30,
    "min_exec_time_improvement": Decimal("0.05"),
    "min_p_value": Decimal("0.05"),
}


def ns(value):
    if type(value) not in (Decimal, int) or not 0 < value < 86400:
        raise ValueError("Invalid clock")
    ticks = int((Decimal(value) * 10**9).to_integral_value(rounding=ROUND_HALF_EVEN))
    if ticks <= 0:
        raise ValueError("Unresolved clock")
    return ticks


def pair(obj, suffix=""):
    return [[ns(t) for t in obj[name + "_times" + suffix]] for name in ("old", "new")]


def record(key, raw):
    obj = json.loads(raw, parse_float=Decimal)
    if obj["raw_timing_data"] != CONFIG:
        raise ValueError("Inconsistent repetition settings")
    settings = obj["metadata"]
    changes = obj["commit_info"]
    job = obj["performance_analysis"]
    result = obj["tests"]
    tests = result["tests"]
    if result["total_tests"] != len(tests) or len({x["test_name"] for x in tests}) != len(tests):
        raise ValueError("Invalid test roster")
    return {
        "source": key,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "repository": settings["repository_name"],
        "old": changes["old_sha"],
        "new": changes["new_sha"],
        "files": len(changes["files_changed"]),
        "suite": pair(job, "_s"),
        "suite_flag": job["is_mannwhitney_significant"],
        "test_count": result["significant_mannwhitney_improvements"],
        "test_regressions": result["significant_mannwhitney_regressions"],
        "tests": [
            [row["test_name"], row["is_mannwhitney_significant"], *pair(row)] for row in tests
        ],
    }


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def summarize(items):
    repos = Counter()
    lengths = Counter()
    unique = set()
    for doc in items:
        name = doc["repository"]
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", name):
            raise ValueError("Invalid project name")
        if doc["new"] in unique or any(
            not re.fullmatch(r"[a-f0-9]{40}", doc[k]) for k in ("new", "old")
        ):
            raise ValueError("Wrong commit identity")
        if type(doc["suite_flag"]) is not bool or type(doc["files"]) is not int or doc["files"] < 1:
            raise ValueError("Bad patch metadata")
        if any(
            type(doc[key]) is not int or doc[key] < 0 for key in ("test_count", "test_regressions")
        ):
            raise ValueError("Bad test metadata")
        unique.add(doc["new"])
        repos[name] += 1

        def check(times, expected):
            if len(times) != expected or any(type(t) is not int or t <= 0 for t in times):
                raise ValueError("Invalid test or suite vector")

        a, b = doc["suite"]
        check(a, 31)
        check(b, 31)
        seen = set()
        for label, flag, x, y in doc["tests"]:
            if not label or label in seen or type(flag) is not bool:
                raise ValueError("Invalid named test")
            seen.add(label)
            check(x, len(y))
            check(y, len(x))
            lengths[str(len(x))] += 1
    if (len(unique), len(repos), sum(lengths.values())) != (347, 42, 13797):
        raise ValueError("Incomplete CppPerf census")
    return {
        "source": URL,
        "sha256": SHA256,
        "units": "nanoseconds",
        "commits": len(items),
        "no_test_records": sum(not x["tests"] for x in items),
        "multiple_files": sum(x["files"] > 1 for x in items),
        "projects": dict(repos),
        "label_sizes": dict(lengths),
        "clocks_sha256": hashlib.sha256(b"".join(map(encode, items))).hexdigest(),
    }


def read(folder):
    sizes = json.loads((folder / "roster.json").read_bytes())
    with gzip.open(folder / FILE, "rb") as f:
        buf = f.read()
    if hashlib.sha256(buf).hexdigest() != sizes["clocks_sha256"]:
        raise ValueError("Archive contents changed")
    items = [json.loads(l) for l in buf.splitlines()]
    if summarize(items) != sizes:
        raise ValueError("Archive descriptors changed")
    return items


def extract(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unrecognized archive")
    with zipfile.ZipFile(path) as z:
        entries = sorted(x for x in z.namelist() if x.startswith(PREFIX) and x.endswith(".json"))
        if len(entries) != 347 or len(set(entries)) != 347:
            raise ValueError("Missing or duplicate input files")
        rows = [record(name[len(PREFIX) :], z.read(name)) for name in entries]
        license_text = z.read("CppPerf-main/LICENSE")
    return rows, license_text


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--archive", type=Path, default=Path("data/cppperf/CppPerf-main.zip"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--verify-source", action="store_true")
    a = p.parse_args()
    if a.verify and a.fetch and not a.verify_source:
        p.error("Use --verify-source with --fetch")
    if a.verify_source or not a.verify:
        if a.fetch and not a.archive.exists():
            import requests

            r = requests.get(URL, timeout=180)
            r.raise_for_status()
            if hashlib.sha256(r.content).hexdigest() != SHA256:
                raise ValueError("Unexpected response from Zenodo")
            a.archive.parent.mkdir(parents=True, exist_ok=True)
            with a.archive.open("xb") as f:
                f.write(r.content)
        items, lic = extract(a.archive)
        meta = summarize(items)
        if a.verify_source:
            if read(a.out) != items or (a.out / "LICENSE").read_bytes() != lic:
                raise ValueError("Source mismatch")
        else:
            a.out.mkdir(parents=True, exist_ok=True)
            with (
                (a.out / FILE).open("xb") as f,
                gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as g,
            ):
                g.writelines(map(encode, items))
            (a.out / "roster.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
            (a.out / "LICENSE").write_bytes(lic)
    verified = read(a.out)
    print(
        "Checked",
        len(verified),
        "CppPerf patches and",
        sum(len(x["tests"]) for x in verified),
        "test records.",
    )


if __name__ == "__main__":
    main()
