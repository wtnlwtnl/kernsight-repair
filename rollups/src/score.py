"""Primary definitions, evidence bounds, controlled replay and diagnostics."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from bounds import gain_bounds, union_masks
from policies import budgets, replays
from records import ARCHIVE, ARM, DIMS, LATE, PILOTS, ROOT, X86, Reader, check


def write(path, rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        for row in rows:
            check(set(row) == set(rows[0]), "inconsistent columns")
            w.writerow({k: f"{v:.12g}" if isinstance(v, float) else v for k, v in row.items()})


def detail(e, keys, domain, bp=0, sign=1, by_name=False):
    hits, unknown = e.bits(keys, bp, sign)
    check(keys and not any(unknown), "incomplete panel in coverage calculation")
    if by_name:
        labels = [e.cells[k]["benchmark"] for k in keys]
        names = {name: i for i, name in enumerate(sorted(set(labels)))}
        hits = [
            union_masks(1 << names[label] for i, label in enumerate(labels) if h >> i & 1)
            for h in hits
        ]
        d = len(names)
    else:
        d = len(keys)
    union = union_masks(hits).bit_count()
    best = max(map(int.bit_count, hits))
    nonzero = sum(bool(h) for h in hits)
    return dict(
        event=e.pr,
        domain=domain,
        d=d,
        any_members=nonzero,
        best=best,
        union=union,
        gain=union - best,
        unmatched=d - union,
    )


def overview(e):
    dx = e.flags()
    hits, unknown = e.bits(dx)
    bounds = gain_bounds(hits, unknown)
    flag_count = len(dx)
    known = len(e.meta) * flag_count - sum(v.bit_count() for v in unknown)
    return dict(
        event=e.pr,
        merged=e.row["merged"],
        status=e.row["overall"],
        n=len(e.meta),
        builds=sum(m.compiled for m in e.meta),
        compared=sum(bool(row) for row in e.data),
        d=flag_count,
        arm_flags=len(e.flags(ARM)),
        known=known,
        common=len(e.common(dx)),
        complete=int(bool(dx) and not any(unknown)),
        diffstats_same=int(all(x.same_diffstat for x in e.meta)),
        pilot=int(e.pr in PILOTS),
        late=int(e.row["merged"][:10] >= LATE),
        **bounds._asdict(),
    )


def sensitivity(e, keys):
    yield detail(e, keys, "exact")
    yield detail(e, keys, "benchmark", by_name=True)
    yield detail(e, keys, "opposite", sign=-1)
    primary = e.flags(primary=True)
    if primary:
        yield detail(e, primary, "primary")
    for bp in (10, 20, 50):
        ks = e.flags(bp=bp)
        if ks:
            yield detail(e, ks, f"bp{bp}", bp)
    changed_bench = {e.cells[k]["benchmark"] for k in keys}
    control = e.common(
        k
        for k, v in e.whole.items()
        if e.cells[k]["target"] == X86 and not v.relevant and e.cells[k]["benchmark"] in changed_bench
    )
    if control:
        yield detail(e, control, "unflagged_controls")
    arm = e.flags(ARM)
    if arm and len(e.common(arm)) == len(arm):
        yield detail(e, arm, "arm_panel")
    arm_lookup = {
        tuple(row[k] for k in DIMS if k != "target"): c
        for c in e.whole
        for row in [e.cells[c]]
        if row["target"] == ARM
    }
    pairs = []
    for k in keys:
        c = arm_lookup.get(tuple(e.cells[k][d] for d in DIMS if d != "target"))
        if c is not None and all(e.observed(i, c) for i in range(len(e.meta))):
            pairs.append((k, c))
    if pairs:
        yield detail(e, [k for k, _ in pairs], "paired_x86")
        yield detail(e, [c for _, c in pairs], "arm_same_configs")
    double = [(a, b) for a, b in pairs if e.whole[b].hit()]
    if double:
        yield detail(e, [a for a, _ in double], "both_select_x86")
        yield detail(e, [b for _, b in double], "both_select_arm")


def continuous(e, keys):
    """Post-probe additive error. Keep thresholds for an alternative sparse predictor."""
    allrows = []
    for k in keys:
        whole = e.whole[k]
        diffs = [e.observed(i, k) for i in range(len(e.meta))]
        matched = [m.number for m, z in zip(e.meta, diffs) if z.hit()]
        opposite = [m.number for m, z in zip(e.meta, diffs) if z.hit(sign=-1)]
        allrows.append(
            dict(
                event=e.pr,
                cell=k,
                observed_bp=whole.shift * 10000,
                additive_bp=sum(x.b - x.a for x in diffs) * 10000 / whole.a,
                sparse_bp=sum(x.b - x.a for x in diffs if x.relevant) * 10000 / whole.a,
                barrier_bp=whole.barrier * 10000,
                matched=" ".join(map(str, matched)),
                opposite=" ".join(map(str, opposite)),
            )
        )
    return allrows


def additive_summary(e, rows):
    obs = [r["observed_bp"] for r in rows]
    methods = {label: [r[label + "_bp"] for r in rows] for label in ("additive", "sparse")}
    methods["zero"] = [0] * len(rows)
    for label, pred in methods.items():
        err = [abs(p - q) for p, q in zip(obs, pred)]
        yield dict(
            event=e.pr,
            estimator=label,
            mean_abs_bp=mean(err),
            median_abs_bp=median(err),
            median_bias_bp=median(q - p for p, q in zip(obs, pred)),
            wrong_direction=sum(q <= 0 for q in pred) / len(rows),
            over_barrier=sum(x > r["barrier_bp"] for x, r in zip(err, rows)) / len(rows),
        )


def overlap_jackknife(e, keys):
    """Delete one benchmark *name* at a time within an event."""
    names = sorted(set(e.cells[k]["benchmark"] for k in keys))
    minimum = None
    if len(names) > 1:
        minimum = min(
            detail(e, [k for k in keys if e.cells[k]["benchmark"] != name], "without_one")["gain"]
            for name in names
        )
    return dict(event=e.pr, benchmarks=len(names), min_gain=minimum)


def score(reader):
    tables = defaultdict(list)
    for e in reader.cohort():
        row = overview(e)
        tables["cohort"].append(row)
        arm_keys = e.flags(ARM)
        if arm_keys and len(e.common(arm_keys)) == len(arm_keys):
            tables["arm"].append(detail(e, arm_keys, "all_complete_arm"))
        if not row["d"]:
            continue
        keys = e.flags()
        if row["common"]:
            common = e.common(keys)
            tables["support"].append(detail(e, common, "common"))
        if not row["complete"]:
            continue
        tables["signals"].extend(sensitivity(e, keys))
        tables["stop"].extend(replays(e, keys))
        tables["prefix"].extend(budgets(e, keys))
        cont = continuous(e, keys)
        tables["cells"].extend(cont)
        tables["additive"].extend(additive_summary(e, cont))
        tables["leave_benchmark"].append(overlap_jackknife(e, keys))
    return tables


def show(tables):
    print("Frame:", len(tables["cohort"]), "x86 events:", sum(bool(r["d"]) for r in tables["cohort"]))
    for name in [
        "exact",
        "benchmark",
        "primary",
        "bp10",
        "bp20",
        "bp50",
        "opposite",
        "unflagged_controls",
    ]:
        sub = [r for r in tables["signals"] if r["domain"] == name]
        if sub:
            print(
                name,
                len(sub),
                "positive gains",
                sum(r["gain"] > 0 for r in sub),
                "mean gain",
                round(mean(r["gain"] / r["d"] for r in sub), 4),
                "mean unmatched",
                round(mean(r["unmatched"] / r["d"] for r in sub), 4),
            )
    for policy in dict.fromkeys(r["policy"] for r in tables["stop"]):
        sel = [r for r in tables["stop"] if r["policy"] == policy]
        print(
            policy,
            round(mean(r["queries"] for r in sel), 2),
            round(mean(r["matched"] / r["d"] for r in sel), 4),
            round(sum(r["missed_any"] for r in sel), 2),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    t = score(Reader(args.input))
    for name, items in t.items():
        if items:
            write(args.output / (name + ".csv"), items)
    show(t)
