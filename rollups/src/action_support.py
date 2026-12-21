"""Audit which revert references yield on-key comparisons before and after the reversal."""

from __future__ import annotations

import argparse
from pathlib import Path

from actions import LINKS
from records import ARCHIVE, ROOT, X86, Reader, check, rows
from score import write


def funnel(archive, context):
    refs = list(rows(context / "revert_candidates.csv"))
    relevant = set()
    for x in refs:
        relevant.add(int(x["event"]))
        relevant.add(int(x["subsequent_rollup"] or x["revert_candidate"]))
    selected = {(n, m, p): label for label, n, m, p, k in LINKS if k in {"revert", "isolated"}}
    data = Reader(archive)
    subset = {n: d for n, d in data.grouped() if n in relevant}
    for r in refs:
        n, m, p = (int(r[t]) for t in ["event", "member", "revert_candidate"])
        later = int(r["subsequent_rollup"] or p)
        original = subset[n][n]
        keys = [k for k, v in original.items() if data.cells[k]["target"] == X86 and v.hit()]
        target = subset[n].get(m, {})
        reversal = subset.get(later, {}).get(p, {})
        matched = [k for k in keys if k in target and original[k].a == target[k].a]
        shared = set(matched) & set(reversal)
        chosen = bool(int(r["explicit"]) and shared)
        check(chosen == ((n, m, p) in selected), "review an additional comparison")
        yield dict(
            **r,
            flags=len(keys),
            measured_member=int(bool(target)),
            on_keys=len(matched),
            matched=sum(target[k].hit() for k in matched),
            measured_reversal=int(bool(reversal)),
            covered=sum(k in reversal for k in keys),
            overlap=len(shared),
            included=int(chosen),
            analysis=selected.get((n, m, p)),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--context", type=Path, default=ROOT / "context")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    table = list(funnel(args.archive, args.context))
    write(args.output / "action_support.csv", table)
    print("linked", len(table))
    for name in ["explicit", "flags", "on_keys", "overlap"]:
        table = [r for r in table if int(r[name])]
        print(name, len(table))
