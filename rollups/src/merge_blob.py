"""Which input accounts for a matched or unmatched include-blob alert in Rust #166613?"""

from __future__ import annotations

import argparse
import gzip
import json
from itertools import product
from pathlib import Path

from blob_inputs import EMPTY, HERE, NAME, ORIGINAL, SETTINGS, digest, hashes
from blob_results import FORMS, append_samples, by_function, deltas, residuals
from records import ROOT, check
from score import write

CI = ROOT / "replication/bridge/observations"
SOURCE = ROOT / "controls/166613"
ROLES = {"build": "pw", "ci": "pwabcd"}
CORNERS = (EMPTY, "b30-t0", "b0-t30", ORIGINAL)
INPUTS = {k: SETTINGS[k] for k in (*CORNERS, "utf8")}
COMMON = ("argv", "cargo_args", "cargo", "controls", "tool", "valgrind")
SOURCE_HASH = json.loads((SOURCE / "inputs.json").read_bytes())[NAME]


def order(method, role):
    check(method in ROLES and role in tuple(ROLES[method]), "unknown pair")
    for rep in (1, 2, 3):
        for name in sorted(
            INPUTS, key=lambda x: digest(f"166613 {method} {role} {rep} {x}".encode())
        ):
            yield rep, name


def earlier(method, role, bridge, source=SOURCE):
    check(method in ROLES and role in tuple(ROLES[method]), "unknown version")
    if method == "ci":
        old = json.loads((bridge / f"166613-{role}-243.json").read_bytes())
        identity = ("compiler", "archives", "sha")
        check(
            old["event"] == 166613
            and old["role"] == role
            and old["source"] == SOURCE_HASH
            and old["input"] == NAME
            and ("commit-hash: " + old["sha"]) in old["compiler"],
            "CI input",
        )
    else:
        key = "0000" if role == "p" else "1111"
        old = json.loads((source / "observations" / f"{key}-243.json").read_bytes())
        build = json.loads((source / "builds" / (key + ".json")).read_bytes())
        identity = ("binaries", "label")
        check(
            old["input"] == SOURCE_HASH
            and old["binaries"] == build["binaries"]
            and old["label"] == key,
            "source input",
        )
    check(old["cell"] == 243 and old["tool"] == "rustc" and len(old["runs"]) == 3, "workload")
    return {k: old[k] for k in (*identity, *COMMON)}, old


def align(doc):
    tag = "task" if doc["method"] == "ci" else "job-243"
    expected = "$LAB/" + tag + "/measurement/out"
    check(doc["argv"].count(expected) == 1, "unexpected output directory")
    normalized = ["out" if x == expected else x for x in doc["argv"]]
    return normalized, *(doc[k] for k in COMMON if k != "argv")


def analyze(directory, bridge, source=SOURCE):
    expected = {f"{m}-{r}.json.gz" for m, roles in ROLES.items() for r in roles}
    check({p.name for p in directory.glob("*.json.gz")} == expected, "incomplete input grid")
    settings = hashes()
    outputs = {k: [] for k in ("counts", "deltas", "models", "labels")}
    key = None
    cpus = set()
    for method, roles in ROLES.items():
        values, functions, counts = {}, {}, []
        for role in roles:
            file = directory / f"{method}-{role}.json.gz"
            raw = json.loads(gzip.decompress(file.read_bytes()))
            ident, earlier_run = earlier(method, role, bridge, source)
            check(
                raw["method"] == method
                and raw["role"] == role
                and raw["source"] == SOURCE_HASH
                and raw["hashes"] == settings
                and all(raw[k] == v for k, v in ident.items()),
                "identity",
            )
            check(len(raw["cpu"]) == 1 and type(raw["cpu"][0]) is int, "affinity")
            cpus.add(raw["cpu"][0])
            key = key or align(raw)
            check(align(raw) == key, "different command")
            append_samples(
                raw, earlier_run, role, order(method, role), INPUTS, values, functions, counts
            )
        changes = roles[1:]
        tables = dict(
            counts=counts,
            deltas=deltas(values, changes, INPUTS),
            models=(residuals(values, k, m, CORNERS) for k, m in product(changes, FORMS)),
            labels=by_function(values, functions, versions=changes, settings=INPUTS),
        )
        for name, records in tables.items():
            outputs[name].extend(dict(method=method, **r) for r in records)
    check(len(cpus) == 1, "changed CPU")
    return outputs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "merge")
    p.add_argument("--bridge", type=Path, default=CI)
    p.add_argument("--source", type=Path, default=SOURCE)
    p.add_argument("--output", type=Path, default=ROOT / "replication/results")
    a = p.parse_args()
    result = analyze(a.observed, a.bridge, a.source)
    for name, rows in result.items():
        write(a.output / ("merge_blob_" + name + ".csv"), rows)
    for row in result["models"]:
        print(row)
