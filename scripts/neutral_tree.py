"""Build an explicit adaptive counterexample, then replay all of its paths.

The output is a breadth-first binary tree with one byte per internal node.
The low and high nibbles are four votes for bit zero and bit one respectively.
Each nibble is realizable by three integer stage durations per binding.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import groupby, product
from pathlib import Path

from kernsight import deadlines, minimal, order_game, order_rule, pilot, serial

ROOT = ((2, 13),) * 4
HORIZON = 13
LEAVES = 1 << HORIZON
ALL = 15


def play(state, mask, other):
    for j, (a, b) in enumerate(state):
        missed = int(not mask & (1 << j))
        yield a - missed, b - missed - int(not other & (1 << j))


def reduce_node(r, state, strong):
    if any(a < 0 for a, _ in state):
        return False, (), None
    strong = strong and all(a == 2 for a, _ in state)
    keep = []
    for j, (a, b) in enumerate(state):
        h = b - 4 - a
        # Give both faces a known number of failures, then only successes.
        if b <= 2 * min(a, r):
            return strong, (), (j, max(0, (b + 1) // 2))
        if strong and h <= 0:
            return strong, (), (j, 0)
        if b <= r + min(a, r) or strong and h <= r:
            keep.append(j)
    return strong, tuple(sorted(keep, key=state.__getitem__)), None


@cache
def choice(r, s, strong):
    best = -1
    answer = None
    for labels in order_game._transitions(tuple(len(tuple(g)) for _, g in groupby(s))):
        if any(a == 0 and x == 1 for (a, _), x in zip(s, labels, strict=True)):
            continue
        l = sum(1 << j for j, x in enumerate(labels) if x in (0, 2))
        u = sum(1 << j for j, x in enumerate(labels) if x in (0, 3))
        score = 0
        for mask, other in ((l, u), (u, l)):
            child = tuple(play(s, mask, other))
            ok, kept, won = reduce_node(r - 1, child, strong)
            if won is not None:
                score += 1 << (r - 1)
            elif kept:
                score += choice(r - 1, tuple(child[j] for j in kept), ok)[0]
        if score > best:
            best = score
            answer = l, u
            if best == 1 << r:
                break
    return best, answer


def tree():
    buf = bytearray([255]) * (LEAVES - 1)

    def visit(i, r, state):
        if r == 0:
            return
        ok, ids, win = reduce_node(r, state, True)
        if win is not None:
            j, steps = win
            if not steps:
                return
            x = ALL ^ (1 << j)
            for depth in range(steps):
                width = 1 << depth
                buf[i * width - 1 : (i + 1) * width - 1] = bytes([17 * x]) * width
            return
        if not ids:
            return
        _, faces = choice(r, tuple(state[j] for j in ids), ok)

        def restore(f):
            return ALL ^ sum(1 << label for rank, label in enumerate(ids) if not f & (1 << rank))

        left, right = map(restore, faces)
        buf[i - 1] = left | (right << 4)
        visit(2 * i, r - 1, tuple(play(state, left, right)))
        visit(2 * i + 1, r - 1, tuple(play(state, right, left)))

    visit(1, HORIZON, ROOT)
    value = choice(HORIZON, ROOT, True)[0]
    choice.cache_clear()
    return bytes(buf), value


def plan():
    rows = []
    for i in range(3):
        times = {0: (300, 300, 300), 1: (170, 100, 100), 2: (300, 300, 300), 3: (100, 100, 100)}
        rows.append(pilot.Block(i, tuple(times), times, dict.fromkeys(times, True)))
    p = deadlines.plan(rows, minimal.Target((150, 150, 150), (0, 1)), (0, 1))
    p = serial.prepare(p, 15)
    if p.rule != deadlines.Rule(3, 3, ((6, 1),)) or (p.design.n, p.design.k) != (13, 11):
        raise ValueError("Incorrect planning example")
    return p


def timing(mask):
    if type(mask) is not int or not 0 <= mask < 16:
        raise ValueError("Expected a vote mask")
    return {
        0: (300, 300, 300),
        3: (100 if mask & 1 else 170, 100, 100),
        1: (170 if mask & 8 else 100, 100 if mask & 2 else 170, 100),
        2: (170 if mask & 4 else 100, 100, 100),
    }


def realize():
    p = plan()
    columns = order_rule.columns(p.rule)
    a = {}
    for mask in range(16):
        times = timing(mask)
        guard = dict.fromkeys(p.arms, True)
        for bit in (0, 1):
            order = order_rule.Orientation(p.arms, bit)
            obs = pilot.Block(3, order.order, times, guard)
            row = deadlines.Panel(p, (obs,), guard)
            values = tuple(
                (row.hits if d.direction == "hit" else row.misses)(d.arm, d.mask) for d in columns
            )
            if not all(row.good.values()) or sum(v << j for j, v in enumerate(values)) != mask:
                raise ValueError("Cannot realize this vote vector")
            a[mask] = values
    return a


def replay(buf):
    if len(buf) != LEAVES - 1:
        raise ValueError("Wrong tree size")
    votes = realize()
    counts = Counter()
    for end in range(LEAVES):
        path = 1
        s = [0] * 4
        o = [0] * 4
        for j in reversed(range(HORIZON)):
            b = (end >> j) & 1
            q = buf[path - 1]
            u, v = votes[(q >> (4 * b)) & 15], votes[(q >> (4 * (1 - b))) & 15]
            for k in range(4):
                s[k] += u[k]
                o[k] += v[k]
            path = 2 * path + b
        if min(s) < 11:
            counts["rejected"] += 1
        elif any(x + y <= 13 for x, y in zip(s, o, strict=True)):
            counts["false_average"] += 1
        elif min(s) == 13 and min(o) <= 6:
            counts["false_opposite_only"] += 1
        else:
            counts["no_false_report"] += 1
    return counts


def prefix():
    """Before change give informative fair signs up to the first plus after a minus."""
    counts = Counter()
    for bits in product((-1, 1), repeat=8):
        directions = []
        stop = False
        for symbol in bits:
            directions.append(0 if stop else symbol)
            if symbol == 1 and -1 in directions:
                stop = True
        signed = serial.Watch()
        for t, x in enumerate(directions + [1] * 16, 1):
            if x and signed.add(x == 1):
                break
        if t <= 8:
            counts["early"] += 1
        elif stop and t <= 15:
            counts["timely_by_15"] += 1
        else:
            counts["ignored"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    a = parser.parse_args()
    buf, best = tree()
    totals = replay(buf)
    head = prefix()
    failures = totals["false_average"] + totals["false_opposite_only"]
    lower = (head["early"] + head["timely_by_15"] * Fraction(failures, LEAVES)) / 256
    if failures != best or failures != 392 or lower <= Fraction(1, 20):
        raise ValueError("Witness disagrees with enumeration")
    summary = {
        "paths": LEAVES,
        "votes": {i: timing(i) for i in range(16)},
        "counts": dict(totals),
        "prefix": dict(head),
        "strategy_sha256": hashlib.sha256(buf).hexdigest(),
        "lower": [lower.numerator, lower.denominator],
    }
    a.out.mkdir(exist_ok=True, parents=True)
    for path, data in (
        ("tree.hex", buf.hex().encode() + b"\n"),
        ("witness.json", (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()),
    ):
        if a.verify:
            if (a.out / path).read_bytes() != data:
                raise ValueError("Different witness")
        else:
            with (a.out / path).open("xb") as f:
                f.write(data)
    print(totals, head, "lower bound", lower, float(lower))


if __name__ == "__main__":
    main()
