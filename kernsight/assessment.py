"""Independent assessment of the restoration family on 20 unused complete blocks."""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from .minimal import Row, Target, compare, replay


@dataclass(frozen=True)
class Held:
    valid: bool
    timely: int
    support: int
    feasible: bool
    smaller: tuple[int, ...]
    unknown: bool
    gain: float

    @property
    def minimal(self):
        return self.feasible and not self.smaller


def evaluate(rows, target: Target):
    """Rows expose physical arm IDs, possibly all eight of a three-slot release."""
    if len(rows) != 20 or len({r.seed for r in rows}) != 20:
        raise ValueError("Require 20 distinct, untouched assessment requests")
    arms = set(
        rows[0].elapsed if isinstance(rows[0].elapsed, dict) else range(len(rows[0].elapsed))
    )
    if arms not in (set(range(4)), set(range(8))) or any(set(r.order) != arms for r in rows):
        raise ValueError("Assessment requires every arm")
    valid = {}
    hits = {}
    feasible = {}
    for m in sorted(arms):
        valid[m] = all(r.valid[m] for r in rows)
        hits[m] = [r.valid[m] and target.timely(r.elapsed[0], r.elapsed[m]) for r in rows]
        feasible[m] = valid[m] and sum(hits[m]) > len(rows) // 2
    answer = {}
    for m in sorted(arms):
        proper = [k for k in range(1, m) if k & m == k]
        witnesses = [
            ok and all(r.valid[k] and not hits[k][j] for k in proper)
            for j, (r, ok) in enumerate(zip(rows, hits[m], strict=True))
        ]
        answer[m] = Held(
            valid[m],
            sum(hits[m]),
            sum(witnesses),
            feasible[m],
            tuple(k for k in proper if feasible[k]),
            any(not valid[k] for k in proper),
            statistics.median(1 - sum(r.elapsed[m]) / sum(r.elapsed[0]) for r in rows),
        )
    return answer


def decide(first: Sequence[Row], audit: Sequence[Row], target: Target):
    """No assessment request enters this function."""
    choices = compare(first, audit, target)
    chosen, cost = replay(first, target)
    active = 0
    if chosen:
        active, n = replay(audit, target, audit=chosen)
        cost += n
    proposal, kept, n = choices["joint"]
    if (chosen, active) != (proposal, kept) or cost > n:
        raise ValueError("Futility stopping changed a decision or increased cost")
    choices["pruned"] = (chosen, active, cost)
    return choices


def score(stats, proposal, mask, executions):
    value = stats[mask]
    held = bool(mask)
    if held and mask != proposal or value.feasible and not held:
        raise ValueError("Assessment arm does not match the retained arm")
    return {
        "chosen": bool(proposal),
        "undo": bool(proposal) and not held,
        "kept": held,
        "members": mask.bit_count(),
        "executions": executions,
        "minimal": value.minimal,
        "feasible": value.feasible,
        "overreach": value.feasible and bool(value.smaller),
        "invalid": held and not value.valid,
        "late": held and value.valid and not value.feasible,
        "uncertain": held and value.unknown,
        "joint_majority": held and value.valid and value.support > 10,
        "paired_gain": value.gain,
    }


def summary(table):
    if table.empty:
        raise ValueError("No decisions to summarize")
    meta = (
        "index",
        "monitor",
        "policy",
        "kind",
        "case",
        "gain",
        "paired_gain",
        "contract",
        "scenario",
        "selected_mask",
        "held_mask",
        "scope",
        "family",
        "class_id",
    )
    keys = [k for k in table if k not in meta]
    s = {k: int(table[k].sum()) for k in keys}
    if (
        s["kept"] != s["minimal"] + s["overreach"] + s["late"] + s["invalid"]
        or s["chosen"] != s["kept"] + s["undo"]
    ):
        raise ValueError("Unaccounted decisions")
    return {
        "n": len(table),
        **s,
        "mean_gain": float(table.paired_gain.mean()),
        "median_gain": float(table.paired_gain.median()),
    }


def matched(table, baseline="smallest"):
    keys = ["minimal", "overreach", "late", "invalid", "kept"]
    a = table.loc[table.policy == "joint"].sort_values("index")
    b = table.loc[table.policy == baseline].sort_values("index")
    if a.empty or a["index"].duplicated().any() or list(a["index"]) != list(b["index"]):
        raise ValueError("Need aligned observations")
    out = {}
    for k in keys:
        x, y = a[k].to_numpy(bool), b[k].to_numpy(bool)
        out[k] = {
            "both": int((x & y).sum()),
            "joint_only": int((x & ~y).sum()),
            "baseline_only": int((~x & y).sum()),
            "neither": int((~x & ~y).sum()),
        }
    return out
