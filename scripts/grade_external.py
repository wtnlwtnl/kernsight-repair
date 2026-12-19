"""Exact sampling model for three nested claims on the external workload collection."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
import workload_trial as w

from kernsight import finite, grades

CAP = {2: 17, 3: 26}
SETTINGS = ("fixed", "sized")
RULES = ("levels", "joint", "pass")
ENDPOINTS = (
    "no_nominee",
    "rejected",
    "restore_only",
    "minimal_only",
    "matched",
    "overstated",
    "activated",
    "adequate",
    "minimal",
    "overreach",
    "late",
    "max_cost",
)
ARMS = {2: 3, 3: 6}


@lru_cache(maxsize=1024)
def tail(size, hits, plan):
    return sum(
        math.comb(plan.n, j) * hits**j * (size - hits) ** (plan.n - j)
        for j in range(plan.k, plan.n + 1)
    )


@lru_cache(maxsize=24000)
def nested(frequencies, plan):
    """The three admission events are nested on every sequence of draws."""
    n = sum(frequencies)
    hits = sum(frequencies[::2])
    if len(frequencies) == 2:
        numerator = tail(n, hits, plan)
        return (numerator,) * 3
    options = [((i & 1, (i >> 1) & 1, i >> 2), z) for i, z in enumerate(frequencies) if z]
    alive = {(0, 0, 0): 1}
    limit = plan.n - plan.k
    for _ in range(plan.n):
        updated = defaultdict(int)
        for (a, b, c), paths in alive.items():
            for (u, v, x), weight in options:
                key = (a + u, b + v, c + x)
                if max(key) <= limit:
                    updated[key] += paths * weight
        alive = updated
    restore = tail(n, hits, plan)
    minimal = sum(alive.values())
    joint = tail(n, frequencies[0], plan)
    if not 0 <= joint <= minimal <= restore <= n**plan.n:
        raise ValueError("Non-nested confirmation events")
    return restore, minimal, joint


def census(counts, d, j):
    size = sum(q for _, q in counts)
    frequencies = [0] * (2 if j < d else 8)
    for ballot, q in counts:
        code = int(not ballot & (1 << j))
        if j >= d:
            a, b = finite.pairs(d)[j - d]
            code += 2 * ((ballot >> a) & 1) + 4 * ((ballot >> b) & 1)
        frequencies[code] += q
    ok = 2 * sum(frequencies[::2]) > size
    opposite = [sum(v for m, v in enumerate(frequencies) if m & bit) for bit in (2, 4) if j >= d]
    smaller = any(2 * x > size for x in opposite)
    truth = 0
    if ok:
        truth = 1
        if all(2 * x < size for x in opposite):
            truth = 2
        if 2 * frequencies[0] > size:
            truth = 3
    return tuple(frequencies), ok, smaller, truth


@lru_cache(maxsize=64)
def plan_for(d, j, mode, sized):
    pilot = 3 * (1 + ARMS[d])
    width = 2 if j < d or mode == "pass" else 4
    return grades.design(pilot, width, CAP[d], fixed=not sized)


def draws(ballots, d, mode, sized):
    """Return counts over uniform length-(3+cap) paths, padding unused draws."""
    size = len(ballots)
    pilot = 3 * (1 + ARMS[d])
    scale = size ** (CAP[d] + 3)
    counts = tuple(sorted(Counter(ballots).items()))
    candidates = finite.selection(counts, d)[grades.PURPOSE[mode]]
    obs = dict.fromkeys(ENDPOINTS, 0)
    obs["max_cost"] = pilot * scale
    obs["no_nominee"] = candidates[0] * size ** CAP[d]
    possible = False
    for j, freq in enumerate(candidates[1:]):
        events, ok, smaller, true = census(counts, d, j)
        possible |= ok
        if not freq:
            continue
        design = plan_for(d, j, mode, sized)
        R, M, J = nested(events, design)
        if mode == "pass":
            M = J = 0
        elif mode == "joint":
            R = M = J
        factor = freq * size ** (CAP[d] - design.n)
        paths = size**design.n
        obs["rejected"] += (paths - R) * factor
        obs["restore_only"] += (R - M) * factor
        obs["minimal_only"] += (M - J) * factor
        obs["matched"] += J * factor
        obs["overstated"] += (R, M, J, 0)[true] * factor
        full_cost = design.n * (2 if j < d or mode == "pass" else 4)
        obs["max_cost"] += factor * paths * full_cost
        # The pass-only comparator acts even when it establishes level 1 alone.
        action = (R if mode == "pass" else M) * factor
        obs["activated"] += action
        obs["adequate"] += action * ok
        obs["minimal"] += action * (ok and not smaller)
        obs["overreach"] += action * (ok and smaller)
        obs["late"] += action * (not ok)
    if (
        sum(obs[k] for k in ENDPOINTS[:5]) != scale
        or obs["overstated"] * 20 > scale
        or obs["max_cost"] > 80 * scale
        or obs["activated"] != sum(obs[k] for k in ("minimal", "overreach", "late"))
    ):
        raise ValueError("Invalid exact decision counts or excess error")
    return obs, possible


def assess(table, d):
    n = sum(table.values())
    size = len(next(iter(table)))
    possible = 0
    outputs = {}
    for kind in SETTINGS:
        outputs[kind] = {}
        for mode in RULES:
            total = Counter()
            conditional = Counter()
            possible = 0
            worst = 0
            for profile, weight in table.items():
                row, ok = draws(profile, d, mode, kind == "sized")
                worst = max(worst, row["overstated"])
                for k, v in row.items():
                    total[k] += weight * v
                    if ok:
                        conditional[k] += weight * v
                possible += weight * ok
            scale = size ** (CAP[d] + 3)
            outputs[kind][mode] = {
                "all": {k: v / (n * scale) for k, v in total.items()},
                "conditional": {k: v / (possible * scale) for k, v in conditional.items()}
                if possible
                else None,
                "worst_overstatement": worst / scale,
            }
    return {"n": n, "opportunity": possible, "analysis": outputs}


def external(source):
    doc = w.read(source / "workloads.json.gz")
    prior = json.loads((source / "workloads.json").read_text())["systems"]
    if doc["credit"] != w.db.PROVENANCE or doc["version"] != w.version():
        raise ValueError("Changed workload archive")
    systems = {}
    for system, table in doc["systems"].items():
        configs, _, costs = zip(*table["vectors"], strict=True)
        _, faces = w.db.faces(table["options"], configs, w.db.FROZEN.get(system, set()))
        ranks, caps = w.db.thresholds(costs)
        current = {}
        for d in (2, 3):
            if d not in faces:
                continue
            rows = w.oriented(np.asarray(faces[d]))
            bits = w.bitsets(rows, ranks, caps, 20, True)
            profiles = w.ballots(bits, ranks.shape[1], d, False)
            s = assess(profiles, d)
            before = prior[system]["sizes"][str(d)]["pilot"]["original"]
            if s["opportunity"] != before["opportunity"] or s["n"] != before["n"]:
                raise ValueError("Mismatched data or criteria")
            for name, old in grades.PURPOSE.items():
                for key, orig in (
                    ("minimal", "minimal"),
                    ("overreach", "excess"),
                    ("late", "insufficient"),
                ):
                    if s["analysis"]["fixed"][name]["all"][key] != before["all"][old][orig]:
                        raise ValueError("Inconsistent with the original analysis")
            current[str(d)] = s
        systems[system] = current
    macro = {}
    for d in ("2", "3"):
        macro[d] = {}
        for setting in SETTINGS:
            macro[d][setting] = {}
            for rule in RULES:
                macro[d][setting][rule] = {}
                for group in ("all", "conditional"):
                    records = [
                        obj[d]["analysis"][setting][rule][group]
                        for obj in systems.values()
                        if d in obj
                    ]
                    active = [r for r in records if r is not None]
                    rates = {k: sum(r[k] for r in active) / len(active) for k in ENDPOINTS}
                    macro[d][setting][rule][group] = {"systems": len(active), **rates}
    return {"credit": w.db.PROVENANCE, "version": version(), "systems": systems, "macro": macro}


def version():
    h = hashlib.sha256(w.version().encode())
    for path in (__file__, grades.__file__):
        h.update(Path(path).read_bytes())
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("results/workloads"))
    p.add_argument("--out", type=Path, default=Path("runs/workloads"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    path = args.out / "grades.json"
    result = external(args.source)
    if args.verify:
        if json.loads(path.read_text()) != result:
            raise ValueError("Changed grade results")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        with path.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    for d, obj in result["macro"].items():
        for size, group in obj.items():
            for rule, m in group.items():
                v = m["conditional"]
                print(
                    d,
                    size,
                    rule,
                    {
                        k: round(v[k], 6)
                        for k in ["minimal", "overreach", "late", "overstated", "max_cost"]
                    },
                )


if __name__ == "__main__":
    main()
