"""Exact family test costs and probabilities on already published workload cells."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import workload_trial as w

from kernsight import family_exact as exact
from kernsight import simultaneous as sm


def original(folder):
    doc = w.read(folder / "workloads.json.gz")
    reference = json.loads((folder / "grades.json").read_text())["systems"]
    if doc["version"] != w.version() or w.db.PROVENANCE != doc["credit"]:
        raise ValueError("Wrong source revision")
    for label, table in doc["systems"].items():
        configs, _, costs = zip(*table["vectors"], strict=True)
        _, faces = w.db.faces(table["options"], configs, w.db.FROZEN.get(label, set()))
        ranks, caps = w.db.thresholds(costs)
        for d in (2, 3):
            if d not in faces:
                continue
            rows = w.oriented(np.asarray(faces[d]))
            masks = w.bitsets(rows, ranks, caps, 20, True)
            yield label, d, w.ballots(masks, ranks.shape[1], d, False), reference[label][str(d)]


def extension(folder):
    doc = json.loads((folder / "landscape.json").read_text())
    with np.load(folder / "claims.npz", allow_pickle=False) as archive:
        for label, tables in doc["results"].items():
            n = len(doc["input"][label]["workloads"])
            for d in (2, 3):
                bits = archive[f"{label}_d{d}_bits"][1]
                yield label, d, w.ballots(bits, n, d, False), tables[str(d)]["20"]["pilot"]


def evaluate(table, dimension, mode):
    size = len(next(iter(table)))
    plan = sm.design(dimension)
    scale = size**plan.n
    outcomes = Counter()
    conditional = Counter()
    worst = possible = 0
    for row, weight in table.items():
        if len(row) != size:
            raise ValueError("Mixed number of workloads")
        counts, eligible = exact.counts(row, dimension, mode, plan)
        if counts["overstated"] * 20 > scale:
            raise ValueError("Overstatement above the advertised bound")
        worst = max(worst, counts["overstated"])
        possible += weight * eligible
        for key, n in counts.items():
            outcomes[key] += n * weight
            if eligible:
                conditional[key] += n * weight
    total = sum(table.values())
    return {
        "n": total,
        "opportunity": possible,
        "worst": worst / scale,
        "cost": plan.n * (1 + dimension * (dimension + 1) // 2),
        "all": {k: v / (scale * total) for k, v in outcomes.items()},
        "conditional": {k: v / (scale * possible) for k, v in conditional.items()}
        if possible
        else None,
    }


def calculated(folder, study):
    source = {"workloads": original, "landscape": extension}[study]
    results = {}
    for label, d, table, prior in source(folder):
        group = {}
        for mode in ("pass", "levels", "joint"):
            stats = evaluate(table, d, mode)
            if any(stats[k] != prior[k] for k in ("n", "opportunity")):
                raise ValueError("Different action or trial population")
            group[mode] = stats
        results.setdefault(label, {})[str(d)] = group
        print(label, d, len(table), flush=True)
    doc = {"results": results}
    if study == "workloads":
        doc["credit"] = w.db.PROVENANCE
        macros = {}
        for d in ("2", "3"):
            macros[d] = {}
            for mode in ("pass", "levels", "joint"):
                macros[d][mode] = {}
                for key in ("all", "conditional"):
                    rows = [
                        v[d][mode][key]
                        for v in results.values()
                        if d in v and v[d][mode][key] is not None
                    ]
                    means = {k: sum(e[k] for e in rows) / len(rows) for k in rows[0]}
                    macros[d][mode][key] = {"systems": len(rows), **means}
        doc["macro"] = macros
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("results"))
    p.add_argument("--root", type=Path, default=Path("runs"))
    p.add_argument("--study", choices=["workloads", "landscape"], required=True)
    p.add_argument("--verify", action="store_true")
    opt = p.parse_args()
    destination = opt.root / opt.study / "family.json"
    data = calculated(opt.source / opt.study, opt.study)
    if opt.verify:
        if json.loads(destination.read_text()) != data:
            raise ValueError("Different exact frequencies")
    else:
        destination.parent.mkdir(exist_ok=True, parents=True)
        with destination.open("x") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    print(exact.paths.cache_info(), exact.mass.cache_info())


if __name__ == "__main__":
    main()
