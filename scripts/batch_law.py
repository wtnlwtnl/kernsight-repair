"""Derive the exact marked law at every feasible majority cutoff on finite jobs."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

from kernsight import workload_rules as wr

STRATA = ("equal2", "equal3", "normalized2", "normalized3")
ARCHIVE = "laws.json.gz"


@lru_cache(maxsize=4096)
def marked(cells):
    pop = wr.Population(10, cells)
    maximum = wr.longest(pop.candidates)
    law = Counter()
    for possibilities, freq in pop.pilots().items():
        if not possibilities:
            continue
        # A rule can repeat under more than one pilot. A fresh confirmation
        # samples whole workload columns, not independent votes per condition.
        rule = possibilities[wr.METHODS.index("boundary")]
        test = pop.decision(rule)
        n, base = wr.horizon(pop.candidates, rule.default)
        scale = pop.w ** (maximum - n)
        previous = 0
        for k in range(n, base - 1, -1):
            current = wr.probability_count(n, k, pop.w, test.events)
            if current < previous or (k == base and current != test.mass):
                raise ValueError("Changed pass count")
            if current > previous:
                law[n, k, test.correct] += (current - previous) * scale * freq
            previous = current
    return tuple((*key, law[key]) for key in sorted(law))


def stratum(name, observations, prior):
    trials = []
    d = int(name[-1])
    common = 10 ** (3 + wr.longest(d))
    if observations[name].shape != (4096, 2**d, 10):
        raise ValueError("Changed finite workload grid")
    index = observations["draws" + str(d)]
    for ident, cells, (i, _, reference) in zip(index, observations[name], prior, strict=True):
        if i != int(ident):
            raise ValueError("Rotated contrast list")
        law = marked(tuple(tuple(int(a) for a in row) for row in cells))
        returned = sum(x[3] for x in law)
        true = sum(x[3] for x in law if x[2])
        if (
            not 0 <= true <= returned <= common
            or returned != reference.get("boundary_issued", 0)
            or true != reference.get("boundary_true", 0)
        ):
            raise ValueError(f"Original count changed at {name} {i}")
        trials.append([i, [list(z) for z in law]])
    print(name, len(trials), sum(bool(v) for i, v in trials), "nonempty laws", flush=True)
    return {"denominator": common, "entries": trials}


def study(results):
    root = results / "operations"
    with np.load(root / "events.npz", allow_pickle=False) as f:
        grids = {k: f[k] for k in f.files}
    with gzip.open(root / "counts.json.gz", "rt") as f:
        prior = json.load(f)
    return {name: stratum(name, grids, prior[name]) for name in STRATA}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("results/batch"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = study(args.results)
    path = args.out / ARCHIVE
    if args.verify:
        with gzip.open(path, "rt") as f:
            if data != json.load(f):
                raise ValueError("Different distributions")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        payload = json.dumps(data, separators=(",", ":")).encode()
        with path.open("xb") as f:
            f.write(gzip.compress(payload, mtime=0))
