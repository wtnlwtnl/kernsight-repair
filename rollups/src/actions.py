"""Align member reports and subsequent revert or forward-change comparisons."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from statistics import median

from records import ARCHIVE, ROOT, X86, Reader, check
from recovery import analyze
from score import write

# label, initial bundle, targeted member, later comparison, role
LINKS = [
    ("solver_revert", 162487, 161423, 162523, "revert"),
    ("solver_rework", 162487, 161423, 163936, "restore"),
    ("abi_revert", 165760, 165458, 165856, "revert"),
    ("abi_trial", 165760, 165458, 165881, "restore"),
    ("abi_later_rollup", 165760, 165458, 166059, "later"),
    ("pilot_try", 166230, 165934, 166248, "candidate"),
    ("tool_revert_probe", 164894, 164869, 164929, "isolated"),
]


def relevant(v):
    return None if v is None else int(v.hit()) - int(v.hit(sign=-1))


def change(v):
    return None if v is None else 10000 * v.shift


def score(archive):
    reader = Reader(archive)
    lookup = {m: n for n, data in reader.members.items() for m in data}
    base_set = {n for _, n, _, _, _ in LINKS}
    wanted = base_set | {lookup[p] if kind == "isolated" else p for _, _, _, p, kind in LINKS}
    dataset = {n: v for n, v in reader.grouped() if n in wanted}
    rows = []
    summary = []
    for label, n, m, p, kind in LINKS:
        whole = dataset[n][n]
        ref = dataset[n][m]
        holder = lookup.get(p, p) if kind == "isolated" else p
        action = dataset[holder][p]
        tag = reader.variants[holder, p]
        if label == "pilot_try":
            check(reader.events[n]["version"] == tag["base"], "pilot try not on rollup")
        if label == "abi_trial":
            check(reader.variants[165856, 165856]["version"] == tag["base"], "trial base")
        keys = [k for k, v in whole.items() if v.hit() and reader.cells[k]["target"] == X86]
        local = []
        for k in keys:
            base = whole[k]
            info = ref.get(k)
            if info and info.a != base.a:
                info = None
            obs = action.get(k)
            others = [r.get(k) for i, r in dataset[n].items() if i not in (n, m)]
            positive_others = sum(v is not None and v.a == base.a and v.hit() for v in others)
            others_complete = len(others) == len(reader.members[n]) - 1 and all(
                v is not None and v.a == base.a for v in others
            )
            if info is None:
                group = "missing_probe"
            elif info.hit():
                group = "target"
            elif positive_others:
                group = "other"
            elif others_complete:
                group = "unmatched"
            else:
                group = "no_observed_match"
            local.append(
                dict(
                    label=label,
                    rollup=n,
                    member=m,
                    action=p,
                    kind=kind,
                    cell=k,
                    group=group,
                    other_hits=positive_others,
                    others_complete=int(others_complete),
                    initial_parent=base.a,
                    initial_whole=base.b,
                    initial_member=info.b if info else None,
                    whole_bp=change(base),
                    member_bp=change(info),
                    member_sign=relevant(info),
                    action_base=obs.a if obs else None,
                    action_value=obs.b if obs else None,
                    action_bp=change(obs),
                    action_sign=relevant(obs),
                    drift_bp=10000 * (obs.a - base.b) / base.b if obs else None,
                    end_vs_original_bp=10000 * (obs.b - base.a) / base.a if obs else None,
                )
            )
        rows.extend(local)
        counts = Counter(relevant(v) for k, v in action.items() if reader.cells[k]["target"] == X86)
        for group in ("all", *sorted({r["group"] for r in local})):
            subset = [r for r in local if group == "all" or r["group"] == group]
            visible = [r for r in subset if r["action_bp"] is not None]
            summary.append(
                dict(
                    label=label,
                    group=group,
                    original=len(subset),
                    observed=len(visible),
                    up=sum(r["action_bp"] > 0 for r in visible),
                    down=sum(r["action_bp"] < 0 for r in visible),
                    up_flag=sum(r["action_sign"] == 1 for r in visible),
                    down_flag=sum(r["action_sign"] == -1 for r in visible),
                    median_bp=median(r["action_bp"] for r in visible) if visible else None,
                    all_configurations=sum(counts.values()),
                    all_up=counts[1],
                    all_down=counts[-1],
                )
            )
    return rows, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    observations, summary = score(args.input)
    write(args.output / "actions.csv", observations)
    write(args.output / "action_groups.csv", summary)
    ratios, recovery = analyze(observations)
    write(args.output / "recovery.csv", ratios)
    write(args.output / "recovery_summary.csv", recovery)
