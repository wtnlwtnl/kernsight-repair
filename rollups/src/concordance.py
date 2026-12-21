"""Bound the gap if each member-level disagreement can be resolved either way."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

import cycles
from bounds import gain_bounds, union_masks
from records import ARCHIVE, ARM, DIMS, ROOT, Reader, check, rows
from score import write


def rank(hits):
    return union_masks(hits).bit_count() - max(x.bit_count() for x in hits)


def pair_stats(x, y):
    both = [a & b for a, b in zip(x, y, strict=True)]
    uncertain = [a ^ b for a, b in zip(x, y, strict=True)]
    bound = gain_bounds(both, uncertain)
    gains = [rank(z) for z in (x, y, both)]
    check(bound.gain_low <= min(gains) and max(gains) <= bound.gain_high, "completion")

    def total(values):
        return sum(v.bit_count() for v in values)

    return dict(
        left=total(x),
        right=total(y),
        joint=total(both),
        disputed=total(uncertain),
        common_keys=bound.covered_low,
        possible_keys=bound.covered_high,
        left_gain=gains[0],
        right_gain=gains[1],
        joint_gain=gains[2],
        min_gain=bound.gain_low,
        max_gain=bound.gain_high,
    )


def evaluate(reader, cycle_root, fits):
    corroborated = defaultdict(set)
    for r in rows(fits):
        if (
            r["w"] == "5"
            and r["kind"] == "flag"
            and r["complete"] == "1"
            and r["status"] == "ok"
            and r["l1"] == r["l2"] == "5"
            and r["l1_sign"] == r["l2_sign"] == "1"
        ):
            corroborated[int(r["event"])].add(int(r["cell"]))
    meta, counters = cycles.load(cycle_root)
    detail = []
    panels = []
    dims = [k for k in DIMS if k != "target"]
    for e in reader.cohort():
        keys = e.flags()
        if not keys or len(keys) != len(e.common(keys)):
            continue
        versions = [e.pr] + [v.number for v in e.meta]
        cycle = []
        for pr in versions:
            ref = (e.pr, pr)
            check(
                all(meta[ref][h] == reader.variants[ref][h] for h in ("base", "version")),
                "wrong cycle build",
            )
            cycle.append(counters[ref])

        def identifier(k, event=e):
            return tuple(event.cells[k][d] for d in dims)

        arm = {identifier(j): j for j in e.flags(ARM)}
        good = {k: arm[identifier(k)] for k in keys if identifier(k) in arm}
        good = {k: h for k, h in good.items() if all(e.observed(i, h) for i in range(len(e.meta)))}
        joint = {
            k: k
            for k in keys
            if k in cycle[0]
            and cycle[0][k].hit()
            and all(k in row and row[k].a == cycle[0][k].a for row in cycle[1:])
        }
        subsets = {
            "architecture": good,
            "arch_step": {k: h for k, h in good.items() if k in corroborated[e.pr]},
            "counter": joint,
        }
        for bp in (20, 50):
            subsets[f"arch_bp{bp}"] = {
                k: h for k, h in good.items() if e.whole[k].hit(bp) and e.whole[h].hit(bp)
            }
        for mode, mapping in subsets.items():
            if not mapping:
                continue
            bp = int(mode[7:]) if mode.startswith("arch_bp") else 0
            x = []
            y = []
            for i, m in enumerate(e.meta):
                left = right = 0
                for j, (k, h) in enumerate(mapping.items()):
                    a = e.observed(i, k)
                    b = cycle[i + 1][h] if mode == "counter" else e.observed(i, h)
                    check(a is not None and b is not None, "missing pair")
                    left |= int(a.hit(bp)) << j
                    right |= int(b.hit(bp)) << j
                    if a.hit(bp) or b.hit(bp):
                        detail.append(
                            dict(
                                mode=mode,
                                event=e.pr,
                                member=m.number,
                                cell=k,
                                other_cell=h,
                                x86_bp=a.shift * 10000,
                                other_bp=b.shift * 10000,
                                x86_match=int(a.hit(bp)),
                                other_match=int(b.hit(bp)),
                            )
                        )
                x.append(left)
                y.append(right)
            panels.append(dict(mode=mode, event=e.pr, n=len(x), d=len(mapping), **pair_stats(x, y)))
    return panels, detail


def summarize(panels):
    groups = defaultdict(list)
    for row in panels:
        groups[row["mode"]].append(row)
    for mode, group in sorted(groups.items()):
        result = {"mode": mode, "n": len(group)}
        for k in ("d", "left", "right", "joint", "disputed", "common_keys", "possible_keys"):
            result[k] = sum(row[k] for row in group)
        for k in ("left_gain", "right_gain", "joint_gain", "min_gain", "max_gain"):
            result[k] = sum(row[k] > 0 for row in group)
        result["both_gain"] = sum(min(r["left_gain"], r["right_gain"]) > 0 for r in group)
        result["low"] = mean(r["min_gain"] / r["d"] for r in group)
        result["high"] = mean(r["max_gain"] / r["d"] for r in group)
        yield result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--cycles", type=Path, default=ROOT / "cycles")
    p.add_argument("--out", type=Path, default=ROOT / "results")
    args = p.parse_args()
    panels, details = evaluate(Reader(args.archive), args.cycles, args.out / "trace_fits.csv")
    write(args.out / "agreement.csv", panels)
    write(args.out / "agreement_matches.csv", details)
    summary = list(summarize(panels))
    write(args.out / "agreement_summary.csv", summary)
    for r in summary:
        print(r["mode"], r["min_gain"], r["max_gain"], "of", r["n"])
