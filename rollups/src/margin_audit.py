"""Verify the small examples directly against both raw count tables, with no study imports.

This second implementation checks every claimed positive panel using only
its two displayed configurations. For a claimed zero, it checks the given
candidate on *all* selected configurations. The numerical minima and the
sampling frame are calculated separately by margins.py.
"""

from __future__ import annotations

import csv
import gzip
from collections import defaultdict
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(test, why):
    if not test:
        raise ValueError(why)


def read(file):
    with (gzip.open if file.suffix == ".gz" else open)(file, "rt", encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def check_panel(p, proofs, roster, cells, raw, cycles, targets):
    n = int(p["event"])
    condition = p["view"]
    cut = p["rule"]
    by_arm = condition == "architecture"
    by_cycle = condition == "cycles"
    observed = {}
    group = {}
    for left, right in targets:
        if by_arm and right is None:
            continue
        current = {}
        for j in roster:
            count, hit = raw[j, left]
            aux, other = (
                raw[j, right] if by_arm else (cycles[n, j, left], hit) if by_cycle else (0, hit)
            )
            current[j] = (count, aux)
            group[left, j] = 2 if hit and other else 1 if hit or other else 0
        observed[left] = current
    require(len(observed) == int(p["keys"]) and len(roster) == int(p["members"]), "shape")

    def challenges(k, i, j):
        if group[k, i] != 2 or group[k, j] != 0:
            return False
        if cut == "flags":
            return True
        for x, y in zip(observed[k][i], observed[k][j], strict=True):
            if x == y == 0:
                continue
            if cut == "strict":
                if x <= y:
                    return False
            elif x * 10000 < y * (10000 + int(cut)):
                return False
        return True

    if int(p["minimum"]) == 0:
        # The displayed PR alone suffices to show that the minimum cannot be positive.
        j = int(p["candidate"])
        require(j in roster and not proofs and not p["cells"], "negative example")
        require(not any(challenges(k, i, j) for k in observed for i in roster), "bad zero")
        return
    keys = {int(i) for i in p["cells"].split()}
    require(len(keys) == int(p["exhibit"]) == 2, "expected two-key certificate")
    require(len({cells[k]["benchmark"] for k in keys}) == 2, "benchmark names")
    require(sorted(int(r["candidate"]) for r in proofs) == sorted(roster), "unaccounted member")
    require({int(r["cell"]) for r in proofs} == keys, "unneeded key")
    right = dict(targets)
    for r in proofs:
        k, i, j = (int(r[s]) for s in ("cell", "challenger", "candidate"))
        require(k in observed and i in roster and j in roster and challenges(k, i, j), "invalid pair")
        require(r["benchmark"] == cells[k]["benchmark"], "changed name")
        other = right[k] if by_arm else k if by_cycle else None
        require(r["other_cell"] == ("" if other is None else str(other)), "second key")
        for m, a, b in [(i, "challenger_value", "aux_challenger"), (j, "value", "aux_value")]:
            require((int(r[a]), int(r[b] or "0")) == observed[k][m], "copied measurement")


def audit(root=ROOT):
    pending = defaultdict(list)
    examples = defaultdict(list)
    for r in read(root / "results/margins.csv"):
        pending[int(r["event"])].append(r)
    for r in read(root / "results/margin_examples.csv"):
        examples[int(r["event"]), r["view"], r["rule"]].append(r)
    cycles = {
        (int(r["event"]), int(r["variant"]), int(r["cell"])): int(r["value"])
        for r in read(root / "cycles/cycles.csv")
    }
    total = positive = claims = 0
    for folder in [root / "archive", root / "later/archive"]:
        cells = {int(r["cell"]): r for r in read(folder / "cells.csv")}
        rosters = defaultdict(list)
        for r in read(folder / "members.csv"):
            rosters[int(r["event"])].append(int(r["member"]))

        def signature(k, table=cells):
            return tuple(
                table[k][col]
                for col in ("benchmark", "profile", "scenario", "backend", "frontend_threads")
            )

        source = read(folder / "instructions.csv.gz")
        for n, group in groupby(source, key=lambda r: int(r["event"])):
            if n not in pending:
                continue
            roster = rosters[n]
            raw = {}
            bases = {}
            for r in group:
                j, k = int(r["variant"]), int(r["cell"])
                a, b = int(r["base"]), int(r["value"])
                raw[j, k] = (b, b > a and r["relevant"] == "1")
                bases[j, k] = a
            whole = [
                k
                for (j, k), (_, hit) in raw.items()
                if j == n and hit and all(bases.get((m, k)) == bases[n, k] for m in roster)
            ]
            arm = {
                signature(k): k for k in whole if cells[k]["target"] == "aarch64-unknown-linux-gnu"
            }
            targets = [
                (k, arm.get(signature(k)))
                for k in whole
                if cells[k]["target"] == "x86_64-unknown-linux-gnu"
            ]
            for p in pending.pop(n):
                proofs = examples.pop((n, p["view"], p["rule"]), [])
                check_panel(p, proofs, roster, cells, raw, cycles, targets)
                total += 1
                positive += bool(proofs)
                claims += len(proofs)
    require(not pending and not examples and total, "missing source or result")
    return total, positive, claims


if __name__ == "__main__":
    print("Verified margins (panels at cuts, positive, challenger rows)", audit())
