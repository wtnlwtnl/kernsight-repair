"""Read two pinned CSVs per subject, keeping exact costs and source identifiers."""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
from bisect import bisect_left, bisect_right
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import numpy as np
import requests

SPEC = Path(__file__).resolve().parents[1] / "manifests/workloads.json"
MANIFEST = json.loads(SPEC.read_text())
SYSTEMS = sorted({path.split("/")[0] for path in MANIFEST["sources"]})
FROZEN = {
    "xz": {"crc32", "crc64", "sha256", "none"},
    "lrzip": {"encryption", "integrityCheck"},
    "jump3r": {"CRC"},
    "kanzi": {"checksum"},
    "batik": {"anyScriptOrigin", "validate", "onload"},
}
PROVENANCE = {
    "credit": "Mühlbauer, Sattler, Kaltenecker, Dorn, Apel and Siegmund, ICSE 2023",
    "paper": "https://doi.org/10.1109/ICSE48619.2023.00176",
    "source": "https://doi.org/10.5281/zenodo.7504284",
    "repository": MANIFEST["repository"],
    "commit": MANIFEST["commit"],
    "license": "CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/",
    "changes": "Merged duplicate option vectors by median cost, inverted H2 throughput, derived complete contrasts and policy expectations.",
}


def files(base, fetch):
    prefix = f"https://raw.githubusercontent.com/{MANIFEST['repository']}/{MANIFEST['commit']}/dashboard/resources/"
    for name, digest in MANIFEST["sources"].items():
        path = base / name
        if not path.exists() and fetch:
            r = requests.get(prefix + name, timeout=90)
            r.raise_for_status()
            if hashlib.sha256(r.content).hexdigest() != digest:
                raise ValueError(f"Unexpected content for {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(r.content)
        if not path.exists():
            raise FileNotFoundError(f"Missing {name}. Use --fetch")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"File digest changed for {name}")


def prepare(path, name):
    configs = {}
    with (path / "sample.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        headers = [k for k in rows.fieldnames if k != "config_id"]
        if not FROZEN.get(name, set()).issubset(headers) or len(headers) != len(set(headers)):
            raise ValueError("Missing or ambiguous option")
        for record in rows:
            k = record["config_id"]
            if k in configs or not k or not all(record.values()):
                raise ValueError("Missing or repeated setting")
            configs[k] = tuple(record[h] for h in headers)
    metric = "throughput" if name == "h2" else "time"
    costs = defaultdict(dict)
    labels = set()
    with (path / "measurements.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            k, z = row["config_id"], row["workload"]
            v = Fraction(row[metric])
            if not z or k not in configs or v <= 0 or z in costs[k]:
                raise ValueError("Unknown, nonpositive or duplicate cell")
            labels.add(z)
            costs[k][z] = 1 / v if name == "h2" else v
    tasks = sorted(labels)
    if (
        not tasks
        or configs.keys() != costs.keys()
        or any(set(values) != labels for values in costs.values())
    ):
        raise ValueError("Incomplete workload table")
    grouped = defaultdict(list)
    for key, config in configs.items():
        grouped[config].append(key)
    vectors = []
    for config, ids in sorted(grouped.items()):
        cell = [str(statistics.median(costs[k][z] for k in ids)) for z in tasks]
        vectors.append([list(config), sorted(ids), cell])
    return {"options": headers, "workloads": tasks, "vectors": vectors}


def faces(columns, configs, frozen):
    """Generate every complete binary subcube once, ordered by dimension and column.

    Work only inside strata of identical frozen options. A subcube is
    anchored at its unique all-low vertex. Extend only if all new vertices
    exist with all other columns held fixed.
    """
    levels = [sorted(set(v)) for v in zip(*configs, strict=True)]
    if len(columns) != len(levels) or len(configs) != len(set(map(tuple, configs))):
        raise ValueError("Expected distinct vectors and named columns")
    allowed = [j for j, k in enumerate(columns) if len(levels[j]) == 2 and k not in frozen]
    fixed = [j for j in range(len(columns)) if j not in allowed]
    clusters = defaultdict(dict)
    for idx, row in enumerate(configs):
        part = tuple(row[j] for j in fixed)
        tag = sum(1 << i for i, j in enumerate(allowed) if row[j] == levels[j][1])
        if tag in clusters[part]:
            raise ValueError("Lost configuration coordinate")
        clusters[part][tag] = idx
    outputs = defaultdict(list)

    def grow(pool, vertices, options, depth):
        for j, bit in enumerate(options):
            new = [v | bit for v in vertices]
            if not all(code in pool for code in new):
                continue
            cube = vertices + new
            outputs[depth].append([pool[v] for v in cube])
            grow(pool, cube, options[j + 1 :], depth + 1)

    for vertices in clusters.values():
        for first in sorted(vertices):
            directions = [
                1 << i
                for i in range(len(allowed))
                if not first & (1 << i) and (first | (1 << i)) in vertices
            ]
            grow(vertices, [first], directions, 1)
    return [columns[j] for j in allowed], dict(sorted(outputs.items()))


def thresholds(costs):
    """Precompute rank cutoffs with exact rational comparisons, including ties."""
    n = len(costs)
    if n >= 2**31 or len(costs[0]) > 15:
        raise ValueError("Unsupported number of settings or workload bits")
    ranks = np.empty((n, len(costs[0])), dtype=np.int32)
    caps = {z: np.empty_like(ranks) for z in (10, 20, 30, "old")}
    for w, col in enumerate(zip(*costs, strict=True)):
        values = [Fraction(c) for c in col]
        if min(values) <= 0:
            raise ValueError("Nonpositive cost")
        unique = sorted(set(values))
        lookup = {v: i for i, v in enumerate(unique)}
        ranks[:, w] = [lookup[v] for v in values]
        for margin in (10, 20, 30):
            # hits iff rank is strictly below the precomputed cutoff
            caps[margin][:, w] = [bisect_left(unique, v * (100 - margin) / 100) for v in values]
        caps["old"][:, w] = [bisect_right(unique, 3 * v / 2) for v in values]
    return ranks, caps


def validate(table):
    if not table["vectors"] or not table["options"] or not 0 < len(table["workloads"]) <= 15:
        raise ValueError("Empty or oversized design")
    ids = set()
    for config, group, values in table["vectors"]:
        if (
            not group
            or ids.intersection(group)
            or len(set(group)) != len(group)
            or len(config) != len(table["options"])
            or len(values) != len(table["workloads"])
        ):
            raise ValueError("Invalid derived workload data")
        ids.update(group)
    return len(ids)
