"""Tight worst-case remaining detail budgets under valid upper bounds.

Use with triage.py in the same directory. Read context/BUDGET.md for
the proof and assumptions. This does not support faulty or stale counts.
"""

from __future__ import annotations

import argparse
import json
import runpy
import sys
from pathlib import Path

READER = runpy.run_path(str(Path(__file__).with_name("triage.py")))


def reserves(total, seen, largest, bounds):
    """Return forced-view sets for sign, amount, and union from visible information."""
    size = sum(seen)
    external = set()
    raising = set()
    covering = set()
    support = set()
    for i, b in bounds.items():
        if any(b[t] and total[t] > seen[t] for t in range(2)):
            external.add(i)
            if not size:
                support.update(t for t in range(2) if b[t])
        inside = sum(min(a, c) for a, c in zip(b, seen, strict=True))
        if inside > largest:
            raising.add(i)
        if inside == size:
            covering.add(i)
    if not size:
        # A positive gain requires two different keys from two different rows.
        open_question = len(external) >= 2 and sum(total[t] for t in support) >= 2
        gain = amount = external if open_question else set()
    else:
        amount = external | raising
        if largest == size:
            gain = external
        else:
            gain = external | covering if covering else set()
    return {"gain": gain, "amount": amount, "union": external}


def budget(doc):
    groups, opened, pending, violations = READER["inputs"](doc)
    if violations:
        raise ValueError("observed undercount, valid-cap budget inapplicable")
    total = tuple(map(len, groups))
    known = set().union(*opened.values())
    counts = tuple(len(g & known) for g in groups)
    largest = max(map(len, opened.values()), default=0)
    bounds = {name: b for name, _, b in pending}
    needed = reserves(total, counts, largest, bounds)
    choices = {}
    for goal, ids in needed.items():
        decision = READER["advise"](doc, goal)
        if decision["stop"] != (not ids):
            raise ValueError("inconsistent stopping and reserve")
        choices[goal] = dict(guaranteed_views=len(ids), rows=[i for i in bounds if i in ids])
    return dict(
        assumptions="valid upper bounds, complete replies, one view per row",
        opened=len(opened),
        unread=len(pending),
        budgets=choices,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path, nargs="?", help="triage JSON state (default stdin)")
    args = p.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.file is None else args.file.read_bytes()
        job = json.loads(raw.decode("utf8"), object_pairs_hook=READER["unique_object"])
        out = budget(job)
    except (ValueError, OSError) as e:
        p.error(str(e))
    print(json.dumps(out, indent=2, allow_nan=False, ensure_ascii=True))


if __name__ == "__main__":
    main()
