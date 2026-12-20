"""Figures for decisions under optional stage deadlines and for repeated measurements."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
from rollbacks import (
    DATA,
    FULL,
    GRAY,
    LINE,
    NAVY,
    RUST,
    SOFT,
    STEEL,
    TEAL,
    WHITE,
    Plate,
    font,
    packed,
)
from source_rows import record

from kernsight import deadlines, minimal, pilot
from kernsight.jobs import Observation
from kernsight.monitor import Stream

HERE = Path(__file__).resolve().parent
NAMES = ("∅", "A", "B", "AB", "C", "AC", "BC", "ABC")
COLORS = {1: STEEL, 4: TEAL, 5: RUST}


def measured_rule():
    case = 147
    with gzip.open(DATA / "mixed/mixed.jsonl.gz", "rt") as stream:
        doc = next(x for x in map(json.loads, stream) if x["spec"]["index"] == case)
    record = next(x for x in packed("deadlines/discovery") if x["index"] == case)
    history = [Observation(tuple(x), tuple(doc["spec"]["counts"])) for x in doc["trace"]]
    s = Stream.from_records(history)
    t = s.first("combined", "contract", 1)
    assert t >= doc["spec"]["change"]
    rank = s.rank(t)
    target = minimal.Target(tuple(1.5 * s.expected[t]), rank[:2])

    def convert(data):
        return [
            pilot.Block(
                ticket, tuple(order), dict(enumerate(map(tuple, times))), dict(enumerate(ok))
            )
            for ticket, order, times, ok in data
        ]

    first, _, audit, held = map(convert, doc["trials"])
    p = deadlines.plan(first[:3], target, rank)
    assert p.rule.default == 5 and p.rule.cases == ((6, 4), (3, 1))
    guards = dict.fromkeys(p.arms, True)
    check = deadlines.Panel(p, first[-3:] + audit, guards)
    assessment = deadlines.Panel(p, held, guards)
    assert check.level(10) == record["level"] == 300
    assert assessment.level(11) == record["held_level"] >= check.level(10)
    return p.rule, check, assessment, record["level"] - 1


def lattice(out):
    rule, check, independent, r = measured_rule()
    plate = Plate(FULL, 139)
    p = plate
    p.text(1, 6, "(a)   Deadlines and recommended edits", 7.65, bold=True)
    p.line(1, 15, 211, 15, NAVY)
    p.text(225, 6, "(b)   Five conditions cover the eight assignments", 7.65, bold=True)
    p.line(225, 15, 512, 15, NAVY)
    da, db, dc = np.array([109, 0]), np.array([54, -30]), np.array([0, -53])
    xy = [
        np.array([24, 112]) + int(m & 1 > 0) * da + int(m & 2 > 0) * db + int(m & 4 > 0) * dc
        for m in range(8)
    ]
    for mask, (x, y) in enumerate(xy):
        for bit in (1, 2, 4):
            if mask & bit:
                continue
            xx, yy = xy[mask | bit]
            hidden = mask == 2 or mask == 0 and bit == 2
            p.line(
                x,
                y,
                xx,
                yy,
                GRAY if not hidden else "#91a5b4",
                0.85,
                (0, (3, 1.8)) if hidden else "-",
            )
    for m, (x, y) in enumerate(xy):
        a = rule.lookup(m)
        record("f3a_rule", protected=NAMES[m], action=NAMES[a], radius_pp=r / 100)
        c = COLORS[a]
        p.box(x - 23, y - 7.6, 46, 15.2, WHITE, edge=c, lw=0.85, r=2, z=4)
        p.box(x + 2, y - 7.45, 21, 14.9, c, r=1.7, z=5)
        p.box(x + 2, y - 7.45, 4, 14.9, c, z=5)
        p.mid(x - 10.5, y, NAMES[m], 7.35, NAVY, bold=m in (3, 6, 5, 7))
        p.mid(x + 12.5, y, NAMES[a], 7.4, WHITE, bold=True)
    p.box(2, 127, 12, 10, WHITE, edge=GRAY, r=1)
    p.text(18, 132, "Protected stages", 7.1)
    p.box(108, 127, 12, 10, STEEL, r=1)
    p.text(124, 132, "Edits to revert", 7.1)
    p.line(218, 1, 218, 137, LINE, 0.55)
    p.text(225, 25, "Test", 7.2, bold=True)
    p.mid(305, 25, "Protect", 7.2, bold=True)
    p.mid(375, 25, "Confirm / 13", 7.2, bold=True)
    p.mid(468, 25, "Held out / 20", 7.2, bold=True)
    for i, (label, action, mask, is_hit) in enumerate(
        (
            ("AC hits", 5, 7, True),
            ("C hits", 4, 6, True),
            ("A hits", 1, 3, True),
            ("C misses", 4, 5, False),
            ("A misses", 1, 5, False),
        )
    ):
        y = 40 + i * 16.4
        if i == 3:
            p.line(225, y - 8.2, 512, y - 8.2, LINE, 0.5)
        p.text(225, y, label, 7.45, COLORS[action], bold=True)
        p.mid(305, y, NAMES[mask], 7.4)
        for j, (panel, k, width) in enumerate(((check, 10, 13), (independent, 11, 20))):
            x = 334 + 95 * j
            hits = (panel.hits if is_hit else panel.misses)(action, mask, r)
            record(
                "f3b_tests",
                action=NAMES[action],
                vote="hit" if is_hit else "miss",
                protected=NAMES[mask],
                sample="assessment" if j else "confirmation",
                votes=hits,
                required=k,
                requests=width,
                radius_pp=r / 100,
            )
            p.box(x, y - 3.7, 58, 7.4, SOFT)
            p.box(x, y - 3.7, 58 * hits / width, 7.4, COLORS[action])
            p.line(x + 58 * k / width, y - 5.2, x + 58 * k / width, y + 5.2, NAVY, 0.82, z=5)
            p.text(x + 77, y, hits, 7.45, NAVY, bold=True, align="right")
    p.line(225, 116, 512, 116, LINE, 0.6)
    p.text(225, 129, f"Radius  {r / 100:.2f} points", 7.25, TEAL, bold=True)
    p.line(349, 124, 349, 134, NAVY, 0.82)
    p.text(356, 129, "Minimum votes   10 and 11", 7.1, GRAY)
    p.save(out, "lattice")


def make(out):
    font()
    lattice(out)


if __name__ == "__main__":
    make(HERE / "build")
