"""Tight worst-case remaining detail budgets with possibly inaccurate summary counts.

Use with triage.py in the same directory. Read context/BUDGET.md for
the proof and assumptions. The optional error allowances are global across all rows.
"""

from __future__ import annotations

import argparse
import json
import runpy
import sys
from pathlib import Path

READER = runpy.run_path(str(Path(__file__).with_name("triage.py")))


def valid(total, seen, largest, bounds):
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


def reserves(total, seen, largest, bounds, remaining="verified"):
    """Worst-case rows while a shared allowance, if any, is still available."""
    if remaining == "verified":
        return valid(total, seen, largest, bounds)
    if remaining not in ("one-count", "one-row"):
        raise ValueError("unknown error allowance")
    rows = set(bounds)
    size = sum(seen)
    target = sum(total)
    union = rows if size < target else set()
    if size == 0:
        # Two different singletons, of which at least one must be legal as is.
        can_gain = target > 1 and len(rows) > 1 and any(map(sum, bounds.values()))
        gain = amount = rows if can_gain else set()
    elif size == largest:
        # Every unread row could still supply a new singleton unless V is full.
        gain = amount = union
    elif remaining == "one-row":
        # Every row could match all of V. Empty answers force a full scan.
        gain = amount = rows
    else:
        # Here 0 < m < |V|. One additional match is available globally.
        inside = {i: sum(min(x, y) for x, y in zip(seen, b, strict=True)) for i, b in bounds.items()}
        contenders = {i for i, c in inside.items() if c >= size - 1}
        amount = union | {i for i, c in inside.items() if c >= largest}
        if not contenders or size == target:
            gain = contenders
        elif size in inside.values():
            # A tie can be restored without using the allowance. It can then be
            # broken by even a nominally empty row.
            gain = rows
        else:
            # Every tie spends the allowance. Only a valid extension can matter afterwards.
            gain = contenders | valid(total, seen, largest, bounds)["union"]
    return dict(gain=gain, amount=amount, union=union)


def budget(doc, trust="verified"):
    groups, opened, pending, violations = READER["inputs"](doc)
    if trust not in READER["TRUST"]:
        raise ValueError("unknown error allowance")
    spent = len(violations) if trust == "one-row" else sum(violations.values())
    if spent > int(trust != "verified"):
        raise ValueError("observed undercount exceeds the assumed allowance")
    remaining = "verified" if spent else trust
    total = tuple(map(len, groups))
    known = set().union(*opened.values())
    counts = tuple(len(g & known) for g in groups)
    largest = max(map(len, opened.values()), default=0)
    bounds = {name: b for name, _, b in pending}
    needed = reserves(total, counts, largest, bounds, remaining)
    choices = {}
    for goal, ids in needed.items():
        decision = READER["advise"](doc, goal, trust)
        if decision["stop"] != (not ids):
            raise ValueError("inconsistent stopping and reserve")
        choices[goal] = dict(guaranteed_views=len(ids), rows=[i for i in bounds if i in ids])
    return dict(
        assumptions={
            "verified": "valid upper bounds",
            "one-count": "at most one excess match",
            "one-row": "at most one erroneous row",
        }[trust]
        + ", complete replies, one view per row",
        trust=trust,
        remaining=remaining,
        observed_excess=violations,
        opened=len(opened),
        unread=len(pending),
        budgets=choices,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path, nargs="?", help="triage JSON state (default stdin)")
    p.add_argument("--trust", choices=READER["TRUST"], default="verified")
    args = p.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.file is None else args.file.read_bytes()
        job = json.loads(raw.decode("utf8"), object_pairs_hook=READER["unique_object"])
        out = budget(job, args.trust)
    except (ValueError, OSError) as e:
        p.error(str(e))
    print(json.dumps(out, indent=2, allow_nan=False, ensure_ascii=True))


if __name__ == "__main__":
    main()
