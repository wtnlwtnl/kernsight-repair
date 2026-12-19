"""Read a four-arm trial with two measured stages. No code is imported from the trial."""

from __future__ import annotations

import csv
from collections import Counter
from itertools import groupby

from .minimal import MASKS, PROPER, WINS, N, Row, Target, counts, replay, validate

ARM = ("current", "A", "B", "AB")
HEADER = ("phase", "request", "arm", "first_ns", "second_ns", "same_result")
CHECKS = ("check", "arm", "current_pass", "candidate_pass")


def records(path, columns):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, strict=True)
        if tuple(next(rows, ())) != columns:
            raise ValueError(f"Expected header {','.join(columns)}")
        for row in rows:
            if len(row) != len(columns) or any(not s.strip() for s in row):
                raise ValueError(f"Incomplete input on line {rows.line_num}")
            yield row


def flag(text):
    if text not in ("0", "1"):
        raise ValueError("Use 0 or 1 for the result columns")
    return text == "1"


def number(text):
    if not text.isascii() or not text.isdecimal():
        raise ValueError("Use unsigned integer nanoseconds and numeric request identifiers")
    return int(text)


def read(path):
    screen, audit = [], []
    seen = set()
    for (phase, request), group in groupby(records(path, HEADER), key=lambda r: r[:2]):
        if phase not in ("screen", "audit") or (phase == "screen" and audit):
            raise ValueError("Expected screen followed by an optional audit")
        token = number(request)
        if token in seen:
            raise ValueError("Duplicate or non-contiguous request")
        seen.add(token)
        order, elapsed, valid = [], {}, {}
        for _, _, arm, first, second, ok in group:
            m = ARM.index(arm)
            order.append(m)
            elapsed[m] = number(first), number(second)
            valid[m] = flag(ok)
        dest = screen if phase == "screen" else audit
        dest.append(Row(token, tuple(order), elapsed, valid))
        if len(dest) > N:
            raise ValueError("Too many blocks in a phase")
    validate(screen, N, (0, *MASKS))
    return screen, audit


def panel(path, mask):
    seen = set()
    losses = []
    for key, arm, current, candidate in records(path, CHECKS):
        if key in seen or arm != ARM[mask] or not flag(current):
            raise ValueError("Provide distinct passing reference checks for the chosen arm")
        seen.add(key)
        if not flag(candidate):
            losses.append(key)
    if not seen:
        raise ValueError("Empty functional panel")
    return {"tested": len(seen), "lost": losses}


def report(rows, target, mask):
    c = counts(rows, target, mask)
    return {
        "output_valid": c.valid,
        "meets_target_and_valid": c.passes,
        "valid_proper_subset_misses": dict(
            zip((ARM[k] for k in PROPER[mask]), c.misses, strict=True)
        ),
        "joint_support": c.joint,
        "passes": c.accepts("joint"),
    }


def review(path, limits, *, local=True, checks=None):
    """Inspect complete data. Never search the audit for an alternative or inspect the panel early."""
    if len(limits) != 2:
        raise ValueError("Need exactly two predeclared time limits")
    target = Target(tuple(limits), (0, 1), local=local)
    screen, audit = read(path)
    selected, cost = replay(screen, target)
    result = {
        "criterion": {
            "limits_ns": limits,
            "per_stage": local,
            "blocks": N,
            "required": WINS,
            "strict_gain_percent": target.percent,
        },
        "screen": {ARM[m]: report(screen, target, m) for m in MASKS},
        "selected": ARM[selected] if selected else None,
        "audit": None,
        "checks": None,
        "status": "needs_audit" if selected else "abstain",
        "execution_order_counts": {
            k: dict(Counter("/".join(ARM[m] for m in r.order) for r in data))
            for k, data in (("screen", screen), ("audit", audit))
        },
        "observed_executions": sum(len(r.order) for r in screen + audit),
        "pruned_replay_executions": cost,
    }
    if audit:
        if not selected:
            raise ValueError("No selected candidate for audit")
        validate(audit, N, (0, selected, *PROPER[selected]))
        if len({frozenset(r.order) for r in audit}) > 1 or len(audit[0].order) not in (2, 4):
            raise ValueError("Use the required arms or all four consistently in audit")
        kept, cost = replay(audit, target, audit=selected)
        result["pruned_replay_executions"] += cost
        result["audit"] = report(audit, target, selected)
        result["status"] = "timing_confirmed" if kept else "audit_failed"
    if checks is not None:
        if result["status"] != "timing_confirmed":
            raise ValueError("Separate checks require a timing-confirmed candidate")
        result["checks"] = panel(checks, selected)
        result["status"] = "behavior_loss" if result["checks"]["lost"] else "observed_checks_pass"
    return result
