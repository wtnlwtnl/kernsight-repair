"""Exploratory co-occurrence of opposite signed member flags, by whole-build state.

No masking oracle is assumed. We enumerate the common x86 instruction
support within each of the original complete rollups, including the keys
with no whole-merge flag and the ones with a whole-merge decrease.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

from records import ARCHIVE, ROOT, X86, Reader, check
from score import write


def direction(obs, bp):
    return int(obs.hit(bp)) - int(obs.hit(bp, -1))


def describe(whole, probes, bp):
    a = direction(whole, bp)
    b = [direction(x, bp) for x in probes]
    return dict(
        aggregate=a,
        up=int(1 in b),
        down=int(-1 in b),
        mixed=int(1 in b and -1 in b),
        n_up=b.count(1),
        n_down=b.count(-1),
    )


def analyze(reader):
    group = defaultdict(list)
    opposed = []
    for e in reader.cohort():
        flags = e.flags()
        if not flags or len(flags) != len(e.common(flags)):
            continue
        keys = e.common(k for k in e.whole if e.cells[k]["target"] == X86)
        for k in keys:
            whole = e.whole[k]
            probes = [e.observed(i, k) for i in range(len(e.meta))]
            for bp in (0, 20, 50):
                evidence = describe(whole, probes, bp)
                group[bp, e.pr, evidence["aggregate"]].append(evidence)
                if evidence["mixed"]:
                    cand = {
                        s: " ".join(
                            str(m.number)
                            for m, v in zip(e.meta, probes, strict=True)
                            if v.hit(bp, sign)
                        )
                        for s, sign in [("increase", 1), ("decrease", -1)]
                    }
                    opposed.append(
                        dict(
                            event=e.pr,
                            cell=k,
                            floor_bp=bp,
                            whole_bp=whole.shift * 10000,
                            **evidence,
                            **cand,
                        )
                    )
    panel = []
    for (bp, event, state), g in sorted(group.items()):
        panel.append(
            dict(
                floor_bp=bp,
                event=event,
                aggregate=state,
                d=len(g),
                **{k: sum(i[k] for i in g) for k in ("up", "down", "mixed", "n_up", "n_down")},
            )
        )
    return panel, opposed


def summarize(panel):
    groups = defaultdict(list)
    for r in panel:
        groups[r["floor_bp"], r["aggregate"]].append(r)
    for (bp, state), group in sorted(groups.items()):
        result = dict(floor_bp=bp, aggregate=state, n=len(group), d=sum(r["d"] for r in group))
        for k in ("up", "down", "mixed"):
            result["cells_" + k] = sum(r[k] for r in group)
            result["events_" + k] = sum(r[k] > 0 for r in group)
            result["mean_" + k] = mean(r[k] / r["d"] for r in group)
        check(result["cells_mixed"] <= min(result["cells_up"], result["cells_down"]), "bad overlap")
        yield result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--out", type=Path, default=ROOT / "results")
    args = p.parse_args()
    panels, cells = analyze(Reader(args.archive))
    write(args.out / "opposition.csv", panels)
    write(args.out / "opposing_members.csv", cells)
    write(args.out / "opposition_summary.csv", list(summarize(panels)))
