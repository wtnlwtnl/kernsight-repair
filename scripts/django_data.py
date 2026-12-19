"""Pinned ASV flags and the corresponding raw observations and source releases."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath

from package_data import obtain

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "manifests/django.json"
LOCK = ROOT / "requirements/django.txt"
SOURCE = "https://codeload.github.com/django"
DASH = "https://raw.githubusercontent.com/django/django-asv"
MANIFEST = json.loads(DESIGN.read_text())
METHODS = sorted({s["test"] for s in MANIFEST["cases"]})
PAIRS = {s["revision_hi"]: (s["from"], s["to"]) for s in MANIFEST["cases"]}


def prepare(folder: Path, fetch=False):
    for name, expected in MANIFEST["sha256"].items():
        address = (
            f"{SOURCE}/django-asv/tar.gz/{MANIFEST['asv']}"
            if name == "bench.tar.gz"
            else f"{DASH}/{MANIFEST['dashboard']}/{name}"
        )
        obtain(folder / name, address, expected, fetch)
    for sha, expected in MANIFEST["django"].items():
        obtain(folder / (sha + ".tar.gz"), f"{SOURCE}/django/tar.gz/{sha}", expected, fetch)


def unpack(folder, destination, sha=None):
    """Only the benchmark package or the framework package. Ignore links."""
    if sha is None:
        prefix, package = "django-asv-" + MANIFEST["asv"], "benchmarks"
        archive = folder / "bench.tar.gz"
    else:
        if sha not in MANIFEST["django"]:
            raise ValueError("Unknown Django release")
        prefix, package = "django-" + sha, "django"
        archive = folder / (sha + ".tar.gz")
    digest = hashlib.sha256()
    names = {}
    with tarfile.open(archive, "r|gz") as f:
        for entry in f:
            parts = PurePosixPath(entry.name).parts
            if not entry.isfile() or parts[:2] != (prefix, package):
                continue
            out = destination.joinpath(*parts[1:])
            if ".." in parts or not out.resolve().is_relative_to(destination.resolve()):
                raise ValueError("Unexpected archive path")
            out.parent.mkdir(parents=True, exist_ok=True)
            with f.extractfile(entry) as src, out.open("xb") as target:
                shutil.copyfileobj(src, target)
            names["/".join(parts[1:])] = hashlib.sha256(out.read_bytes()).hexdigest()
    if f"{package}/__init__.py" not in names:
        raise ValueError("Cannot locate expected package in archive")
    for path, h in sorted(names.items()):
        digest.update(json.dumps([path, h]).encode())
    return {"digest": digest.hexdigest(), "files": len(names)}


def key(record):
    return record["revision_hi"], record["test"], record["machine"], record["python"]


def check(cases):
    """The offline path checks structural membership without interpreting upstream code."""
    required = Counter({(r["revision_hi"], r["test"]): r["alerts"] for r in MANIFEST["cases"]})
    if (
        len(cases) != 45
        or len(required) != 36
        or len(METHODS) != 23
        or len(PAIRS) != 15
        or len(MANIFEST["django"]) != 29
        or Counter(key(r)[:2] for r in cases) != required
        or len({key(r) for r in cases}) != len(cases)
        or cases != sorted(cases, key=key)
    ):
        raise ValueError("Unexpected cohort or order")
    for unit in cases:
        for name in ("old", "new"):
            meta = unit[name]
            if (
                not all(type(meta[k]) is int and meta[k] >= 1 for k in ("number", "repeat"))
                or not all(0 < meta[k] < math.inf for k in ("median_s", "fit_s"))
                or not meta["driver"]
            ):
                raise ValueError("Missing benchmark observations")
    return cases


def observations(folder):
    """Join by test, exact project revision, original machine and interpreter."""
    names = set(METHODS)
    runs = {}
    wanted = set(MANIFEST["django"])
    prefixes = {v[:8] for v in wanted}
    with tarfile.open(folder / "bench.tar.gz", "r|gz") as f:
        for entry in f:
            parts = PurePosixPath(entry.name).parts
            if (
                not entry.isfile()
                or len(parts) != 4
                or parts[1] != "results"
                or parts[3][:8] not in prefixes
            ):
                continue
            doc = json.load(f.extractfile(entry))
            if doc["commit_hash"] not in wanted:
                continue
            for name in names & doc["results"].keys():
                cells = doc["results"][name]
                if not cells:
                    continue
                data = dict(zip(doc["result_columns"], cells, strict=False))
                k = (doc["commit_hash"], name, doc["params"]["machine"], doc["params"]["python"])
                if k in runs:
                    raise ValueError("Duplicate environment for an ASV result")
                runs[k] = data
    index = json.loads((folder / "index.json").read_text())
    raw = json.loads((folder / "regressions.json").read_text())["regressions"]
    if len(raw) != 42:
        raise ValueError("Dashboard row count changed")
    cases = []
    mapped = {(c["revision_hi"], c["test"]): c for c in MANIFEST["cases"]}
    for name, _, params, offset, _, _, jumps in raw:
        if offset is not None or index["benchmarks"][name]["unit"] != "seconds":
            raise ValueError("Expected an unparameterized timing")
        machine, py = params["machine"], params["python"]
        for low, high, left, right in jumps:
            c = mapped[high, name]
            if (
                c["revision_lo"] != low
                or c["to"] != index["revision_to_hash"][str(high)]
                or (low is not None and index["revision_to_hash"][str(low)] != c["from"])
            ):
                raise ValueError("Dashboard and manifest disagree about a revision")
            event = {"revision_hi": high, "test": name, "machine": machine, "python": py}
            for side, sha, fit in [("old", c["from"], left), ("new", c["to"], right)]:
                hit = runs[sha, name, machine, py]
                event[side] = {
                    "driver": hit["version"],
                    "number": hit["stats_number"][0],
                    "repeat": hit["stats_repeat"][0],
                    "median_s": hit["result"][0],
                    "fit_s": fit,
                }
            cases.append(event)
    return check(sorted(cases, key=key))
