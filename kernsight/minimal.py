"""Matched tests of sufficiency and inclusion minimality for two reversible changes.

Mask 0 is the installed program. Bits 0, 1 refer to positions in the frozen
shortlist, never to labels. A changed result is a veto. A mismatching subset
cannot witness its own timing failure in favor of a larger intervention.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from .verification import Gate, required_wins

GATE = Gate(budget=3)
N = GATE.samples
WINS = required_wins(GATE)
MASKS = (1, 2, 3)
PROPER = {1: (), 2: (), 3: (1, 2)}
POLICIES = ("joint", "separate", "smallest", "total", "median", "marginal", "deletion", "reduce")


@dataclass(frozen=True)
class Target:
    limits: tuple[float, ...]
    slots: tuple[int, int]
    percent: int = 20
    local: bool = True

    def __post_init__(self):
        if (
            len(self.slots) != 2
            or len(set(self.slots)) != 2
            or any(type(i) is not int or not 0 <= i < len(self.limits) for i in self.slots)
            or not all(math.isfinite(v) and v > 0 for v in self.limits)
            or type(self.percent) is not int
            or not 0 < self.percent < 100
            or type(self.local) is not bool
        ):
            raise ValueError("Specify two distinct slots, finite limits and a positive percentage")

    def members(self, mask: int):
        if mask not in MASKS:
            raise ValueError("Expected a nonempty intervention")
        return tuple((1 << i, slot) for i, slot in enumerate(self.slots) if mask & (1 << i))

    def timely(self, control, arm, *, total_only=False):
        if len(control) != len(self.limits) or len(arm) != len(self.limits):
            raise ValueError("Arm does not match the timing contract")
        elapsed = sum(arm)
        if elapsed * 100 >= (100 - self.percent) * sum(control) or elapsed > sum(self.limits):
            return False
        return (
            total_only
            or not self.local
            or all(x <= c for x, c in zip(arm, self.limits, strict=True))
        )


@dataclass(frozen=True)
class Row:
    """One request replayed once under every needed arm, in recorded order."""

    seed: int
    order: tuple[int, ...]
    elapsed: dict[int, tuple[int, ...]]
    valid: dict[int, bool]

    def __post_init__(self):
        if (
            type(self.seed) is not int
            or len(self.order) < 2
            or len(set(self.order)) != len(self.order)
            or set(self.order) != set(self.elapsed)
            or set(self.valid) != set(self.elapsed)
            or any(type(m) is not int or m not in (0, 1, 2, 3) for m in self.order)
            or not self.valid.get(0)
            or any(type(x) is not bool for x in self.valid.values())
            or not self.elapsed[0]
            or any(
                len(t) != len(self.elapsed[0]) or any(type(v) is not int or v <= 0 for v in t)
                for t in self.elapsed.values()
            )
        ):
            raise ValueError("Incomplete block, invalid results or nonpositive durations")

    def restrict(self, arms):
        want = set(arms)
        if not want <= set(self.order):
            raise ValueError("Missing required arm")
        return Row(
            self.seed,
            tuple(m for m in self.order if m in want),
            {m: self.elapsed[m] for m in want},
            {m: self.valid[m] for m in want},
        )


def support(row: Row, target: Target, mask: int):
    """One observable event, no assertion about a different request."""
    good = row.valid[mask] and target.timely(row.elapsed[0], row.elapsed[mask])
    return bool(
        good
        and all(
            row.valid[s] and not target.timely(row.elapsed[0], row.elapsed[s]) for s in PROPER[mask]
        )
    )


def validate(rows: Sequence[Row], n: int, arms):
    if (
        len(rows) != n
        or len({r.seed for r in rows}) != n
        or any(not set(arms).issubset(r.order) for r in rows)
    ):
        raise ValueError("Need distinct matched requests and every prespecified arm")


@dataclass(frozen=True)
class Counts:
    valid: bool
    passes: int
    overall: int
    joint: int
    misses: tuple[int, ...]
    marginal: tuple[int, ...]
    deletion: tuple[int, ...]
    median: bool

    def accepts(self, policy: str):
        if policy not in POLICIES:
            raise ValueError("Unknown matched rule")
        if not self.valid:
            return False
        if policy == "median":
            return self.median
        if policy == "total":
            return self.overall >= WINS
        if self.passes < WINS:
            return False
        if policy == "joint":
            return self.joint >= WINS
        if policy in ("smallest", "reduce"):
            return True
        checks = {"separate": self.misses, "marginal": self.marginal, "deletion": self.deletion}
        return all(v >= WINS for v in checks[policy])


def counts(rows: Sequence[Row], target: Target, mask: int):
    """Descriptive counts. Requires all contrasts, even for ablations."""
    members = target.members(mask)
    validate(rows, N, (0, mask, *PROPER[mask]))
    ratios = [sum(r.elapsed[mask]) / sum(r.elapsed[0]) for r in rows]
    median_ok = statistics.median(ratios) < (100 - target.percent) / 100 and statistics.median(
        sum(r.elapsed[mask]) for r in rows
    ) <= sum(target.limits)
    if target.local:
        median_ok &= all(
            statistics.median(r.elapsed[mask][i] for r in rows) <= limit
            for i, limit in enumerate(target.limits)
        )

    def local_gain(s, i):
        return sum(
            r.valid[mask]
            and r.valid[s]
            and 100 * r.elapsed[mask][i] < (100 - target.percent) * r.elapsed[s][i]
            for r in rows
        )

    return Counts(
        all(r.valid[mask] for r in rows),
        sum(r.valid[mask] and target.timely(r.elapsed[0], r.elapsed[mask]) for r in rows),
        sum(
            r.valid[mask] and target.timely(r.elapsed[0], r.elapsed[mask], total_only=True)
            for r in rows
        ),
        sum(support(r, target, mask) for r in rows),
        tuple(
            sum(r.valid[s] and not target.timely(r.elapsed[0], r.elapsed[s]) for r in rows)
            for s in PROPER[mask]
        ),
        tuple(local_gain(0, i) for _, i in members),
        tuple(local_gain(mask ^ b, i) for b, i in members),
        bool(median_ok),
    )


def compare(screen: Sequence[Row], audit: Sequence[Row], target: Target):
    """Same complete blocks for every comparator, with no fallback after audit."""
    validate(screen, N, (0, *MASKS))
    validate(audit, N, (0, *MASKS))
    if {r.seed for r in screen} & {r.seed for r in audit}:
        raise ValueError("Screen and confirmation reuse the same request")
    first = {m: counts(screen, target, m) for m in MASKS}
    chosen = {}
    for p in POLICIES:
        eligible = not (p == "reduce" and not first[3].accepts(p))
        chosen[p] = next((m for m in MASKS if eligible and first[m].accepts(p)), 0)
    confirm = {m: counts(audit, target, m) for m in set(chosen.values()) if m}
    return {
        p: (
            m,
            m if m and confirm[m].accepts(p) else 0,
            4 * N
            + (0 if not m else N * (4 if m == 3 and p in ("joint", "separate", "deletion") else 2)),
        )
        for p, m in chosen.items()
    }


class Screen:
    """Sequentially remove impossible claims. Never accept before the last block.

    Keeping a pair alive also keeps both singleton arms as comparisons, even
    if it would already be impossible to choose either as the final action.
    """

    def __init__(self, target: Target, *, audit: int | None = None, prune=True):
        if audit is not None and audit not in MASKS:
            raise ValueError("Confirm exactly one nonempty proposal")
        self.target = target
        self.claims = MASKS if audit is None else (audit,)
        self.prune = prune
        self.rows = []
        self.hits = dict.fromkeys(self.claims, 0)
        self.valid = dict.fromkeys(self.claims, True)
        self.live = self.claims

    def required(self):
        if len(self.rows) == N:
            return ()
        needed = self.live if self.prune else self.claims
        if not needed:
            return ()
        return (0, *MASKS) if 3 in needed else (0, *needed)

    def add(self, row: Row):
        if (
            not self.required()
            or set(self.required()) != set(row.order)
            or any(r.seed == row.seed for r in self.rows)
        ):
            raise ValueError("Unexpected arms, duplicate request or finished test")
        if any(len(x) != len(self.target.limits) for x in row.elapsed.values()):
            raise ValueError("Block does not match the target")
        self.rows.append(row)
        for m in self.live:
            self.hits[m] += int(support(row, self.target, m))
            self.valid[m] &= row.valid[m]
        remaining = N - len(self.rows)
        self.live = tuple(
            m for m in self.live if self.valid[m] and self.hits[m] + remaining >= WINS
        )

    def decision(self):
        if self.required():
            raise ValueError("Screen not complete")
        return self.live[0] if self.live else 0

    @property
    def cost(self):
        return sum(len(row.order) for row in self.rows)


def replay(rows: Sequence[Row], target: Target, *, audit: int | None = None):
    """Simulate exact evidence pruning in the recorded block order."""
    validate(rows, N, (0, *MASKS) if audit is None else (0, audit, *PROPER[audit]))
    trial = Screen(target, audit=audit)
    for r in rows:
        required = trial.required()
        if not required:
            break
        trial.add(r.restrict(required))
    return trial.decision(), trial.cost
