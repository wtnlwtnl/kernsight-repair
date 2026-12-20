"""Exhaustive checks for the number of protected stages needed to justify all edits."""

from __future__ import annotations

import argparse
import json
import math
from itertools import combinations_with_replacement, islice
from pathlib import Path

import numpy as np

from kernsight import minimal, pilot
from kernsight import necessity as ns


def profiles(d, n):
    """Enumerate valid hard and easy masks, with -1 for no job support.

    Counting all choices of d measured stages at their full mask suffices.
    Restricting the masks to a subset gives a row type in the smaller width.
    """
    all_stages = (1 << d) - 1
    pairs = [
        (x, y) for y in range(-1, all_stages + 1) for x in range(-1, y + 1) if x < 0 or x & y == x
    ]
    # Compute a separate hit count after deleting each possible single deadline.
    hit = np.array(
        [[x >= 0 and x | (1 << j) == all_stages for j in range(d)] for x, _ in pairs],
        dtype=np.int8,
    )
    miss = np.asarray([y != all_stages for _, y in pairs], dtype=np.int8)
    cutoffs = [(h, m) for h in range(1, n + 1) for m in range(n - h + 1, n + 1)]
    observed = {key: 0 for key in cutoffs}
    tables = compared = 0
    stream = combinations_with_replacement(range(len(pairs)), n)
    while batch := list(islice(stream, 16_384)):
        indices = np.asarray(batch, dtype=np.int32)
        tables += len(batch)
        counts = hit[indices].sum(axis=1)
        t = miss[indices].sum(axis=1)
        for h in range(1, n + 1):
            z = (counts >= h).sum(axis=1)
            for m in range(n - h + 1, n + 1):
                selected = z[t >= m]
                compared += selected.size
                observed[h, m] = max(observed[h, m], int(selected.max(initial=0)))
    if tables != math.comb(len(pairs) + n - 1, n):
        raise ValueError("Incomplete enumeration")
    if any(v != min(d, ns.per_alternative(n, h, m)) for (h, m), v in observed.items()):
        raise ValueError("Bound exceeded or missing equality case")
    return {
        "d": d,
        "n": n,
        "symbols": len(pairs),
        "multisets": tables,
        "eligible": compared,
        "maxima": [[h, m, z] for (h, m), z in observed.items()],
    }


def construction(edits, n, h, m):
    """Realize every bound with positive integer stage durations and correct outputs."""
    b = ns.per_alternative(n, h, m)
    if type(edits) is not int or not 1 <= edits <= 5:
        raise ValueError("Choose one to five edits for this example")
    full = (1 << edits) - 1
    actions = tuple(sorted(ns.proper(full), key=lambda a: (a.bit_count(), a)))
    required = b * len(actions)
    width = max(2, required)
    labels = tuple(
        (((1 << width) - 1) ^ (1 << (j * b + i)), a)
        for j, a in enumerate(actions)
        for i in range(b)
    )
    policy = ns.Policy(width, full, labels)
    goal = minimal.Target((150,) * width, (0, 1))
    samples = []
    for i in range(n):
        elapsed = {0: (300,) * width, full: (20,) * width}
        for j, a in enumerate(actions):
            values = [20] * width
            if i < m:
                values[j * b + i % b] = 180
            elapsed[a] = tuple(values)
        samples.append(pilot.Block(i, tuple(elapsed), elapsed, dict.fromkeys(elapsed, True)))
    table = {a: ns.votes(samples, goal, a) for a in (*actions, full)}
    return policy, goal, samples, table


def equality(edits, n, h, m):
    rule, goal, samples, table = construction(edits, n, h, m)
    gates = dict.fromkeys(table, True)
    if ns.violation(rule, table, h, m, gates) is not None:
        raise ValueError("Constructed rule did not pass")
    required = (2**edits - 2) * ns.per_alternative(n, h, m)
    selected = (1 << required) - 1
    if rule.forces() != (selected,) or rule.explain(rule.all) != selected:
        raise ValueError("Unexpected smaller explanation")
    evidence = ns.pivotal(rule, table, h, m, selected)
    if len(evidence) != required:
        raise ValueError("Missing removal proof")
    # Direct timing checks on every subset, independently of intersection pruning.
    checked = 0
    if rule.width <= 12:
        for mask in range(rule.all + 1):
            a = rule.choose(mask)
            for t in pilot.subsets(a):
                total = 0
                for sample in samples:
                    values = sample.elapsed[t]
                    total += int(
                        sum(values) * 5 < sum(sample.elapsed[0]) * 4
                        and sum(values) <= sum(goal.limits)
                        and all(not mask & (1 << j) or v <= 150 for j, v in enumerate(values))
                    )
                if (t == a and total < h) or (t != a and n - total < m):
                    raise ValueError("Invalid choice in direct check")
            checked += 1
    return {
        "edits": edits,
        "n": n,
        "hits": h,
        "misses": m,
        "required": required,
        "direct_choices": checked,
        "removals": [[i, a, list(proof)] for i, (a, proof) in evidence.items()],
    }


def study():
    cases = [profiles(d, n) for d in range(1, 4) for n in range(1, 6)]
    bounds = [
        (1, 1, 1),
        (3, 2, 2),
        (13, 10, 10),
        (16, 12, 12),
        (20, 11, 11),
        (5, 4, 2),
        (9, 7, 3),
        (9, 3, 7),
        (29, 29, 7),
    ]
    return {
        "symbols": "hard hit, easy nonmiss",
        "multisets": sum(x["multisets"] for x in cases),
        "eligible_cutoffs": sum(x["eligible"] for x in cases),
        "cases": cases,
        "sharp": [equality(s, *design) for s in (1, 2, 3) for design in bounds],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/wide"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    answer = study()
    path = args.out / "bound.json"
    if args.verify:
        if answer != json.loads(path.read_text()):
            raise ValueError("Combinatorial checks changed")
    else:
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(answer, indent=2) + "\n")
    print(answer["multisets"], answer["eligible_cutoffs"], len(answer["sharp"]))


if __name__ == "__main__":
    main()
