"""Check #165760 workload verdicts from the archive and raw process counts.

Standalone with Python 3.11+. Uses no project imports, no derived cost
columns, no endpoint shortcuts, and no floating-point comparisons.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRS = {"A": 165458, "B": 164217, "C": 165569, "D": 165047}
CHAIN = ("parent", "whole", "replacement", "both", "joint")
DROP = {"A": "drop-a", "B": "drop-b", "C": "drop-c", "D": "drop-d", "R-010": "chosen"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def table(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def universe(root):
    """Recover the 158 alert keys and all member matches from the service archive."""
    archive = root / "archive"
    cells = {
        int(r["cell"]): r
        for r in table(archive / "cells.csv")
        if r["target"] == "x86_64-unknown-linux-gnu"
    }
    roster = {int(r["member"]) for r in table(archive / "members.csv") if r["event"] == "165760"}
    require(len(roster) == 24, "unexpected roster")
    raw = defaultdict(dict)
    with gzip.open(archive / "instructions.csv.gz", "rt", encoding="ascii") as f:
        for line in f:
            if not line.startswith("165760,"):
                continue
            _, m, k, p, x, flag, _ = line.split(",")
            if int(k) in cells:
                row = raw[int(k)]
                require(int(m) not in row, "duplicate member")
                row[int(m)] = (int(p), flag == "1" and int(x) > int(p))
    pool = {}
    for k, items in raw.items():
        if not items.get(165760, (0, False))[1]:
            continue
        require(
            set(items) == roster | {165760} and len({v[0] for v in items.values()}) == 1,
            "incomplete key",
        )
        matches = {m for m in roster if items[m][1]}
        pool[k] = (items[165760][0], matches)
    require(len(pool) == 158, "wrong whole alerts")
    freq = Counter(m for _, hits in pool.values() for m in hits)
    require(freq.most_common(1) == [(PRS["A"], 81)], "unexpected best PR")
    return cells, pool


def select(root, *, include_all=False):
    """Reconstruct the smaller panel, retaining the full denominator on request."""
    cells, pool = universe(root)
    chosen = {}
    leader = set()
    for k in sorted(pool, key=lambda k: (pool[k][0], k)):
        base, hits = pool[k]
        if base > 1_000_000_000:
            continue
        name = cells[k]["benchmark"]
        if hits == {PRS["A"]}:
            if name in leader:
                continue
            leader.add(name)
        letters = {a for a, m in PRS.items() if m in hits}
        require(len(hits) == len(letters), "unknown member on selected input")
        chosen[k] = (cells[k], letters)
    require(len(chosen) == 31 and len(leader) == 15, "wrong retained inputs")
    menu = table(root / "repair/transfer/menu.csv")
    require(
        {int(r["cell"]) for r in menu if int(r["selected"])} == set(chosen), "different selection"
    )
    require(len(menu) == len(pool) and {int(r["cell"]) for r in menu} == pool.keys(), "menu coverage")
    for r in menu:
        base, hits = pool[int(r["cell"])]
        require(
            int(r["parent"]) == base and set(map(int, r["matches"].split())) == hits,
            "different service record",
        )
    return (chosen, pool) if include_all else chosen


def read_values(folder, label, k):
    rec = json.loads((folder / "observations" / f"{label}-{k}.json").read_bytes())
    require(rec["label"] == label and rec["cell"] == k, "wrong measurement")
    counts = {r["repeat"]: r["instructions"] for r in rec["runs"]}
    require(
        len(rec["runs"]) == 3 and set(counts) == {1, 2, 3} and min(counts.values()) > 0,
        "not a triplicate",
    )
    return sorted(counts.values())


def values(costs, mode):
    require(mode in ("median", "range"), "unknown aggregation")
    return {k: [a[1]] if mode == "median" else a for k, a in costs.items()}


def states(a, ref, bp):
    """For every actual pair, calculate change as a fraction of the named reference."""
    cutoff = Fraction(bp, 10000)
    ratios = [Fraction(x - y, y) for x, y in product(a, ref)]
    return {
        "passes": all(z <= cutoff for z in ratios),
        "miss": all(z > cutoff for z in ratios),
        "over": any(z > cutoff for z in ratios),
        "drop": all(z <= -cutoff for z in ratios),
        "some_drop": any(z <= -cutoff for z in ratios),
        "rise": all(z >= cutoff for z in ratios),
    }


def compare(row, **expected):
    for key, val in expected.items():
        target = str(int(val)) if isinstance(val, bool) else str(val)
        require(row[key] == target, (row["cell"], row["mode"], row["cap_bp"], key, row[key], target))


def check_chain(row, raw, bp):
    c = values(raw, row["mode"])
    # Definite and possible statements always refer to all three runs.
    definitely_over = states(raw["whole"], raw["parent"], bp)["miss"]
    label = row["label"]
    before = CHAIN[CHAIN.index(label) - 1]
    w, p, a = c["whole"], c["parent"], c[label]
    keep = states(a, p, bp)["passes"]
    current = states(w, p, bp)
    change = states(a, c[before], bp)
    compare(
        row,
        previous=before,
        passes=keep,
        miss_w=current["over"],
        recovered=current["over"] and keep,
        new_miss=current["passes"] and not keep,
        definite_miss_w=definitely_over,
        definite_recovery=definitely_over and states(raw[label], raw["parent"], bp)["passes"],
        step_drop=change["drop"],
        step_possible=states(raw[label], raw[before], bp)["some_drop"],
        adverse=label != "whole" and states(a, w, bp)["over"],
        over_previous=change["over"],
    )


def check_combined(row, c, bp):
    before = states(c["replacement"], c["parent"], bp)
    after = states(c["joint"], c["parent"], bp)
    direct = states(c["joint"], c["replacement"], bp)
    compare(
        row,
        rise=direct["rise"],
        drop=direct["drop"],
        gained=before["miss"] and after["passes"],
        lost=after["miss"] and before["passes"],
        replacement_pass=before["passes"],
        joint_pass=after["passes"],
    )


def check_drop(row, c, bp, matches):
    edit = row["edit"]
    a, w, p = c[DROP[edit]], c["whole"], c["parent"]
    vs_w, vs_p, base = states(a, w, bp), states(a, p, bp), states(w, p, bp)
    compare(
        row,
        relation="combined" if edit == "R-010" else "match" if edit in matches else "other",
        passes=vs_p["passes"],
        miss=vs_p["miss"],
        unresolved=not vs_p["passes"] and not vs_p["miss"],
        drop=vs_w["drop"],
        rise=vs_w["rise"],
        neither=not vs_w["drop"] and not vs_w["rise"],
        w_miss=base["miss"],
        recovered=base["miss"] and vs_p["passes"],
        new_miss=base["passes"] and vs_p["miss"],
    )


def check_rank(row, c, bp, hits):
    """Try every assignment of observed counts, keeping one W per comparison."""
    (m,) = hits
    threshold = Fraction(bp, 10000)

    def outranks(i, j):
        return all(
            Fraction(y - x, w) >= threshold for x, y, w in product(c[DROP[i]], c[DROP[j]], c["whole"])
        )

    compare(
        row,
        matched=m,
        beats_all=all(outranks(m, j) for j in PRS if j != m),
        beaten=any(outranks(j, m) for j in PRS if j != m),
        beats_a=outranks(m, "A") if m != "A" else "",
        a_better=outranks("A", m) if m != "A" else "",
        drops=states(c[DROP[m]], c["whole"], bp)["drop"],
        a_drops=states(c["drop-a"], c["whole"], bp)["drop"],
    )


def audit(root, transfer_only=False, cell=None):
    chosen = select(root)
    transfer = root / "repair/transfer"
    drop = root / "repair/removals"
    datasets = [(transfer, CHAIN)]
    if not transfer_only:
        datasets.append((drop, DROP.values()))
    raw = {
        k: {name: read_values(folder, name, k) for folder, names in datasets for name in names}
        for k in chosen
    }
    if cell is not None:
        require(cell in chosen, "choose a retained input from menu.csv")
        desc, hits = chosen[cell]
        print(
            "Cell",
            cell,
            desc["benchmark"],
            desc["profile"],
            desc["scenario"],
            "matches",
            sorted(hits),
        )
        for label, a in raw[cell].items():
            print(f"{label:<13}", *(f"{x:>13,}" for x in a))
    checks = [
        (transfer, "effects", "label", CHAIN[1:], chosen),
        (transfer, "combined", None, [""], chosen),
    ]
    if not transfer_only:
        single = {k for k, (_, hits) in chosen.items() if len(hits) == 1}
        checks.extend(
            [(drop, "effects", "edit", DROP, chosen), (drop, "singletons", None, [""], single)]
        )
    for folder, name, tag, variants, keys in checks:
        needed = set(product(keys, variants, ("median", "range"), (10, 20, 50, 100)))
        n = len(needed)
        for r in table(folder / "results" / f"{name}.csv"):
            k, mode, bp = int(r["cell"]), r["mode"], int(r["cap_bp"])
            needed.remove((k, r[tag] if tag else "", mode, bp))
            c = values(raw[k], mode)
            _, matches = chosen[k]
            if name == "combined":
                check_combined(r, c, bp)
            elif folder == transfer:
                check_chain(r, raw[k], bp)
            elif tag:
                check_drop(r, c, bp, matches)
            else:
                check_rank(r, c, bp, matches)
        require(not needed, "missing decisions")
        print(folder.name, name, n, "rows checked")
    return len(raw), sum(len(r) for r in raw.values()) * 3


def delta_states(cost, mode, bp):
    """Recompute each tested verdict from all admissible pairs of process counts."""
    c = values(cost, mode)
    states_by_name = {name: states(a, c["parent"], bp) for name, a in c.items() if name != "parent"}
    step = states(c["inline"], c["fuse"], bp)
    old, new = states_by_name["fuse"], states_by_name["inline"]
    answers = {
        "regained": old["miss"] and new["passes"],
        "lost": old["passes"] and new["miss"],
        "uncertain": new["over"] and not new["miss"],
        "saved": step["drop"],
        "added": step["rise"],
    }
    for name, record in states_by_name.items():
        answers[name + "_pass"] = record["passes"]
        answers[name + "_fail"] = record["miss"]
    return answers


def by_match(pool):
    categories = {}
    for k, (_, hits) in pool.items():
        if not hits:
            group = "unmatched"
        elif PRS["A"] not in hits:
            group = "additional"
        elif len(hits) == 1:
            group = "leader"
        else:
            group = "overlap"
        categories[k] = group
    return categories


def audit_all(root, cell=None):
    chosen, pool = select(root, include_all=True)
    follow = root / "repair/sites/early"
    labels = ("whole", "joint", "fuse", "inline")
    measured = {}
    categories = by_match(pool)
    for k, (parent, _) in pool.items():
        if parent > 1_000_000_000:
            continue
        base = "transfer" if k in chosen else "fusion"
        locations = {
            "parent": base,
            "whole": base,
            "joint": base,
            "fuse": "fusion",
            "inline": "sites/early",
        }
        measured[k] = {v: read_values(root / "repair" / s, v, k) for v, s in locations.items()}
    require(len(measured) == 58, "tested inputs")
    if cell is not None:
        require(cell in pool, "choose a flagged key")
        parent, hits = pool[cell]
        print("Cell", cell, "archived parent", parent, "matches", sorted(hits))
        if cell not in measured:
            print("Outside the cost limit for selection. No local result.")
        else:
            verdict = delta_states(measured[cell], "median", 20)
            conservative = delta_states(measured[cell], "range", 20)
            for name, runs in measured[cell].items():
                print(
                    f"{name:<8}",
                    *(f"{x:>13,}" for x in runs),
                    "reference"
                    if name == "parent"
                    else f"median {int(verdict[name + '_pass'])}   all pairs {int(conservative[name + '_pass'])}",
                )
    modes = ("median", "range")
    needed = set(product(measured, modes, (10, 20, 50, 100)))
    for row in table(follow / "results/early_effects.csv"):
        k, mode, bp = int(row["cell"]), row["mode"], int(row["cap_bp"])
        needed.remove((k, mode, bp))
        test = delta_states(measured[k], mode, bp)
        compare(
            row,
            group=categories[k],
            **{name: v for name, v in test.items() if not name.startswith("joint_")},
        )
    require(not needed, "missing verdicts")
    expected = set(product((*set(categories.values()), "all"), modes))
    summary = table(follow / "results/early_groups.csv")
    for r in summary:
        group, mode = r["group"], r["mode"]
        expected.remove((group, mode))
        keys = {k for k in pool if group == "all" or group == categories[k]}
        selected = keys & measured.keys()
        total = dict(flagged=len(keys), tested=len(selected))
        decisions = [delta_states(measured[k], mode, 20) for k in selected]
        for v in labels:
            total[v] = sum(d[v + "_pass"] for d in decisions)
        require(
            all(int(r[name]) == n for name, n in total.items()), ("mismatched group", group, mode)
        )
        if group == "all":
            print(mode, total)
    require(not expected, "missing group")
    print(
        "Verified",
        len(pool),
        "service alerts,",
        len(measured),
        "tested configurations,",
        8 * len(measured),
        "decision rows and",
        len(summary),
        "group rows from raw counts.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    scope = p.add_mutually_exclusive_group()
    scope.add_argument("--transfer-only", action="store_true")
    scope.add_argument(
        "--four-versions",
        action="store_true",
        help="check the four cumulative versions on the full 58-input panel",
    )
    p.add_argument("--cell", type=int)
    args = p.parse_args()
    if args.four_versions:
        audit_all(ROOT, args.cell)
    else:
        print("Inputs and process counts", audit(ROOT, args.transfer_only, args.cell))
