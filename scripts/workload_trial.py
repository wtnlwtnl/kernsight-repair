"""External timing-only study of configurations. No subject application is executed."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
import workload_data as db

from kernsight import finite, pilot

POPCOUNT = np.asarray([x.bit_count() for x in range(1 << 15)], dtype=np.int16)
CONDITIONS = {
    "primary": (20, True),
    "ten": (10, True),
    "thirty": (30, True),
    "relative": (20, False),
}


def version():
    h = hashlib.sha256()
    for p in (__file__, db.__file__, db.SPEC, finite.__file__, pilot.__file__):
        h.update(Path(p).read_bytes())
    return h.hexdigest()


def oriented(cubes):
    """Each set of columns has one old corner for each possible installed corner."""
    shape = cubes.shape[1]
    ix = np.arange(shape)
    return cubes[:, ix[:, None] ^ ix[None, :]].reshape(-1, shape)


def bitsets(rows, ranks, caps, margin, absolute):
    """One bit per workload, one column per intervention."""
    n = ranks.shape[1]
    limit = caps[margin][rows[:, 0]]
    if absolute:
        limit = np.minimum(limit, caps["old"][rows[:, -1]])
    masks = np.array([1 << k for k in range(n)], dtype=np.uint16)
    take = ranks[rows] < limit[:, None, :]
    bits = take.astype(np.uint16) @ masks
    if bits[:, 0].any() or bits.shape != rows.shape:
        raise ValueError("Impossible self-improvement")
    return bits


def census(bits, d, n):
    k = 1 << d
    if bits.shape[1] != k or n < 1:
        raise ValueError("Mismatched cube")
    hits = POPCOUNT[bits]
    eligible = 2 * hits > n
    full = eligible[:, -1]
    single = [1 << j for j in range(d)]
    pairs = np.array(list(combinations(single, 2)))
    a, b = pairs[:, 0], pairs[:, 1]
    both = a + b
    singles = eligible[:, single].any(axis=1)
    contact = bits[:, both] & ~(bits[:, a] | bits[:, b])
    joint = POPCOUNT[contact] * 2 > n
    minimal = eligible[:, both] & ~(eligible[:, a] | eligible[:, b])
    tie = (2 * hits[:, a] == n) | (2 * hits[:, b] == n)
    if (joint & (~minimal | tie)).any():
        raise ValueError("A joint majority must disqualify every proper singleton")
    has_pair = minimal.any(axis=1)
    has_joint = joint.any(axis=1)
    immediate = [k - 1 - j for j in single]
    one = full & ~eligible[:, immediate].any(axis=1)
    over = one & eligible[:, 1:-1].any(axis=1)
    block = bits[:, -1] & ~np.bitwise_or.reduce(bits[:, immediate], axis=1)
    wrong = block & np.bitwise_or.reduce(bits[:, 1:-1], axis=1)
    if d == 2 and (over.any() or wrong.any()):
        raise ValueError("Unexpected one-step minimality for a square")
    stats = {
        "contrasts": len(bits),
        "opportunity": (singles | has_pair).sum(),
        "singleton": singles.sum(),
        "pair_available": has_pair.sum(),
        "any_joint": (singles | has_joint).sum(),
        "pair_only": (has_pair & ~singles).sum(),
        "pair_lacked_joint": (has_pair & ~singles & ~has_joint).sum(),
        "minimal_pairs": minimal.sum(),
        "minimal_with_tie": (minimal & tie).sum(),
        "strict_minimal_without_joint": (minimal & ~tie & ~joint).sum(),
        "joint_pairs": joint.sum(),
        "full": full.sum(),
        "one_deletion": one.sum(),
        "excess": over.sum(),
        "one_workloads": POPCOUNT[block].sum(),
        "excess_workloads": POPCOUNT[wrong].sum(),
    }
    examples = {
        "one_deletion": over,
        "joint_gap": (minimal & ~tie & ~joint).any(axis=1),
        "block_deletion": wrong != 0,
    }
    return {key: int(count) for key, count in stats.items()}, examples


def ballots(bits, n, d, reverse):
    """Rank-ordered timing events, canonicalized across workloads."""
    ranks = list(range(d))
    arms = list(pilot.family(tuple(reversed(ranks)) if reverse else ranks))
    powers = (1 << np.arange(len(arms))).astype(np.uint16)
    values = bits[:, arms, None]
    cells = (values >> np.arange(n, dtype=np.uint16)) & 1
    encoded = powers @ cells
    encoded.sort(axis=1)
    found, repeats = np.unique(encoded, axis=0, return_counts=True)
    return {tuple(map(int, row)): int(f) for row, f in zip(found, repeats, strict=True)}


def policies(stream, n, d):
    possible = 0
    totals = [[0] * len(finite.OUTCOMES) for _ in finite.RULES]
    productive = [[0] * len(finite.OUTCOMES) for _ in finite.RULES]
    denominator = n ** (pilot.PILOT + finite.HORIZON)
    k = len(pilot.family(tuple(range(d))))
    for codes, repeats in stream.items():
        mass = finite.expectation(codes, d)
        opportunity = any(2 * sum(bool(v & (1 << idx)) for v in codes) > n for idx in range(k))
        if opportunity:
            possible += repeats
        for j, row in enumerate(mass):
            for i, value in enumerate(row):
                totals[j][i] += repeats * value
                if opportunity:
                    productive[j][i] += repeats * value

    def proportions(output, count):
        scaled = count * denominator
        if not count:
            return None
        result = {}
        for key, t in zip(finite.RULES, output, strict=True):
            if sum(t[:4]) != scaled:
                raise ValueError("Outcome counts do not cover all draws")
            result[key] = {k: r / scaled for k, r in zip(finite.OUTCOMES, t, strict=True)}
        return result

    count = sum(stream.values())
    return {
        "n": count,
        "opportunity": possible,
        "all": proportions(totals, count),
        "conditional": proportions(productive, possible),
    }


def per_size(rows, d, unique, ranks, caps):
    n = ranks.shape[1]
    size = 1 << d
    scenarios = {k: Counter() for k in (*CONDITIONS, "unique")}
    cells = {k: Counter() for k in ("original", "reverse", "unique")}
    examples = {}
    batch = max(1, 300000 // (size * size))
    for start in range(0, len(rows), batch):
        orders = oriented(rows[start : start + batch])
        for key, (margin, abs_limit) in CONDITIONS.items():
            bits = bitsets(orders, ranks, caps, margin, abs_limit)
            stats, flags = census(bits, d, n)
            scenarios[key].update(stats)
            if key != "primary":
                continue
            for label, indicators in flags.items():
                if label not in examples and indicators.any():
                    k = int(indicators.argmax())
                    examples[label] = {
                        "vertices": orders[k].tolist(),
                        "hit_masks": bits[k].tolist(),
                    }
            sole = bits[unique[orders].all(axis=1)]
            scenarios["unique"].update(census(sole, d, n)[0])
            if d in (2, 3):
                cells["original"].update(ballots(bits, n, d, False))
                cells["reverse"].update(ballots(bits, n, d, True))
                cells["unique"].update(ballots(sole, n, d, False))
    decisions = {}
    if d in (2, 3):
        for key, records in cells.items():
            answer = policies(records, n, d)
            target = scenarios["unique" if key == "unique" else "primary"]
            if answer["n"] != target["contrasts"] or answer["opportunity"] != target["opportunity"]:
                raise ValueError("Mismatched face population")
            decisions[key] = answer
    return {
        "faces": len(rows),
        "census": {k: dict(v) for k, v in scenarios.items()},
        "pilot": decisions,
        "examples": examples,
    }


def analyze(system, table):
    configs = db.validate(table)
    options = table["options"]
    vectors, grouped, values = zip(*table["vectors"], strict=True)
    active, cubes = db.faces(options, vectors, db.FROZEN.get(system, set()))
    w = len(table["workloads"])
    unique = np.array([len(x) == 1 for x in grouped])
    ranks, caps = db.thresholds(values)
    results = {}
    for d, v in cubes.items():
        if d >= 2:
            results[str(d)] = per_size(np.asarray(v, dtype=np.int32), d, unique, ranks, caps)
    return {
        "configurations": configs,
        "records": w * configs,
        "vectors": len(vectors),
        "workloads": w,
        "duplicates": int((~unique).sum()),
        "allowed": active,
        "edges": len(cubes.get(1, [])),
        "sizes": results,
    }


def macro(systems):
    summary = {}
    for d in ("2", "3"):
        select = [obj["sizes"][d] for obj in systems.values() if d in obj["sizes"]]
        by_policy = {}
        for variant in ("original", "reverse", "unique"):
            comparisons = {}
            for key in ("all", "conditional"):
                available = [
                    row["pilot"][variant][key] for row in select if row["pilot"][variant][key]
                ]
                method = {}
                for tactic in finite.RULES:
                    if available:
                        method[tactic] = {
                            endpoint: sum(t[tactic][endpoint] for t in available) / len(available)
                            for endpoint in finite.OUTCOMES
                        }
                comparisons[key] = {"systems": len(available), "rules": method}
            by_policy[variant] = comparisons
        summary[d] = by_policy
    return summary


def read(path):
    with gzip.open(path, "rt", encoding="utf8") as f:
        return json.load(f)


def compute(doc):
    if (
        doc["credit"] != db.PROVENANCE
        or doc["version"] != version()
        or sorted(doc["systems"]) != db.SYSTEMS
    ):
        raise ValueError("Study version or source list changed")
    results = {}
    for system in db.SYSTEMS:
        row = analyze(system, doc["systems"][system])
        results[system] = row
        print(system, row["records"], {d: t["faces"] for d, t in row["sizes"].items()}, flush=True)
    return {"credit": db.PROVENANCE, "systems": results, "macro": macro(results)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/workloads"))
    cli.add_argument("--data", type=Path, default=Path("data/workloads"))
    cli.add_argument("--fetch", action="store_true")
    check = cli.add_mutually_exclusive_group()
    check.add_argument("--verify-source", action="store_true")
    check.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    table = args.out / "workloads.json.gz"
    summary = args.out / "workloads.json"
    if not args.verify:
        db.files(args.data, args.fetch)
        observed = {
            "credit": db.PROVENANCE,
            "version": version(),
            "systems": {s: db.prepare(args.data / s, s) for s in db.SYSTEMS},
        }
    if args.verify or args.verify_source:
        doc = read(table)
        if args.verify_source and doc != observed:
            raise ValueError("Table does not match external CSVs")
        if compute(doc) != json.loads(summary.read_text()):
            raise ValueError("Archived statistics differ")
    else:
        if table.exists() or summary.exists():
            raise FileExistsError("Use an empty output folder")
        result = compute(observed)
        args.out.mkdir(exist_ok=True, parents=True)
        with gzip.open(table, "xt", encoding="utf8") as f:
            json.dump(observed, f, separators=(",", ":"), allow_nan=False)
        with summary.open("x", encoding="utf8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    main()
