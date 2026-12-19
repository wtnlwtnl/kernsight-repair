"""Pick one reversible set on a pilot, then test just that claim in a replica.

All action masks refer to physical bit positions, independent of the ranking.
The public pilot and audit methods take disjoint batches. A pilot never
authorizes a production change. See docs/pilot.md for the assumptions.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from typing import Protocol


class TimingTarget(Protocol):
    @property
    def limits(self) -> tuple[float, ...]: ...

    def timely(self, control, arm) -> bool: ...


PILOT = 3
RULES = ("joint", "pass", "separate")
REQUIRED = {13: 10, 10: 9}


def tail(blocks: int):
    """Conditional upper bound for a low-support action at the fixed horizon."""
    k = REQUIRED[blocks]
    return sum(math.comb(blocks, j) for j in range(k, blocks + 1)) / 2**blocks


def family(rank: Sequence[int], width=2):
    """Order restorations by size then by positions in the alarm ranking."""
    if (
        not rank
        or type(width) is not int
        or not 1 <= width <= len(rank)
        or len(set(rank)) != len(rank)
        or any(type(k) is not int or k < 0 for k in rank)
    ):
        raise ValueError("Expected distinct nonnegative slot numbers and a feasible width")
    return tuple(
        sum(1 << j for j in subset) for i in range(1, width + 1) for subset in combinations(rank, i)
    )


def subsets(mask: int):
    if type(mask) is not int or mask <= 0:
        raise ValueError("Choose a nonempty set")
    s = mask
    while s:
        yield s
        s = (s - 1) & mask


def contrasts(mask, rule):
    if rule not in RULES:
        raise ValueError("Unknown support rule")
    return (0, mask) if rule == "pass" else (0, *subsets(mask))


@dataclass(frozen=True)
class Block:
    token: int
    order: tuple[int, ...]
    elapsed: Mapping[int, tuple[int, ...]]
    valid: Mapping[int, bool]

    def __post_init__(self):
        if (
            type(self.token) is not int
            or len(self.order) < 2
            or len(self.order) != len(set(self.order))
            or set(self.elapsed) != set(self.order)
            or set(self.valid) != set(self.order)
            or not self.valid.get(0)
            or not self.elapsed[0]
        ):
            raise ValueError("Incomplete matched request")
        for k in self.order:
            if (
                type(k) is not int
                or k < 0
                or type(self.valid[k]) is not bool
                or len(self.elapsed[k]) != len(self.elapsed[0])
                or any(type(v) is not int or v <= 0 for v in self.elapsed[k])
            ):
                raise ValueError("Invalid arm, verdict or timing")

    def restrict(self, required):
        keep = set(required)
        if not keep <= self.valid.keys():
            raise ValueError("Missing required arm")
        return Block(
            self.token,
            tuple(k for k in self.order if k in keep),
            {k: self.elapsed[k] for k in keep},
            {k: self.valid[k] for k in keep},
        )

    def witness(self, action: int, target: TimingTarget, rule: str):
        """One conjunction for joint, or one coordinate per condition for separate."""
        _, first, *others = contrasts(action, rule)
        if not all(k in self.valid for k in (first, *others)):
            raise ValueError("Cannot infer a missing contrast")
        ok = self.valid[action] and target.timely(self.elapsed[0], self.elapsed[action])
        parts = (
            ok,
            *(
                self.valid[k] and not target.timely(self.elapsed[0], self.elapsed[k])
                for k in others
            ),
        )
        return parts if rule == "separate" else (all(parts),)


@dataclass(frozen=True)
class Nominee:
    mask: int
    tokens: frozenset[int]
    target: TimingTarget
    rule: str
    executions: int
    ranking: tuple[int, ...]
    width: int
    counts: dict[int, tuple[int, ...]]
    invalid: tuple[int, ...]


def nominate(
    pilot: Sequence[Block], target: TimingTarget, rank: Sequence[int], *, width=2, rule="joint"
):
    """Return the first qualifying set. No audit or label can enter this call."""
    if max(rank, default=-1) >= len(target.limits):
        raise ValueError("Ranked slot outside job")
    choices = family(rank, width)
    tokens = frozenset(b.token for b in pilot)
    if len(pilot) != PILOT or len(tokens) != PILOT:
        raise ValueError("Supply three distinct pilot requests")
    required = (0, *choices)
    observations = [b.restrict(required) for b in pilot]
    tally = {}
    invalid = []
    candidate = 0
    for m in choices:
        results = [b.witness(m, target, rule) for b in observations]
        tally[m] = tuple(sum(part) for part in zip(*results, strict=True))
        if not all(b.valid[m] for b in observations):
            invalid.append(m)
        elif not candidate and min(tally[m]) > PILOT // 2:
            candidate = m
    return Nominee(
        candidate,
        tokens,
        target,
        rule,
        PILOT * len(required),
        tuple(rank),
        width,
        tally,
        tuple(invalid),
    )


@dataclass
class Confirmation:
    """State machine for fresh requests. The only early terminal state is rejection."""

    choice: Nominee
    blocks: int = 13
    seen: set[int] = field(default_factory=set, init=False)
    hits: list[int] = field(default_factory=list, init=False)
    failed_output: bool = field(default=False, init=False)
    stop_at: int | None = field(default=None, init=False)

    def __post_init__(self):
        if self.blocks not in REQUIRED or self.choice.mask <= 0:
            raise ValueError("Need a selected action and a fixed supported horizon")
        self.hits = [0] * (len(self.arms) - 1 if self.choice.rule == "separate" else 1)

    @property
    def arms(self):
        return contrasts(self.choice.mask, self.choice.rule)

    @property
    def status(self):
        if self.stop_at is not None:
            return "reject"
        return "confirmed" if len(self.seen) == self.blocks else "pending"

    def add(self, b: Block):
        if self.status != "pending":
            raise ValueError("Trial is closed")
        if b.token in self.seen or b.token in self.choice.tokens:
            raise ValueError("Request reused across or within batches")
        z = b.witness(self.choice.mask, self.choice.target, self.choice.rule)
        self.seen.add(b.token)
        for j, val in enumerate(z):
            self.hits[j] += int(val)
        self.failed_output |= not b.valid[self.choice.mask]
        if (
            self.failed_output
            or min(self.hits) + self.blocks - len(self.seen) < REQUIRED[self.blocks]
        ):
            self.stop_at = len(self.seen)

    @property
    def executions(self):
        return self.choice.executions + len(self.seen) * len(self.arms)


@dataclass(frozen=True)
class Decision:
    nominee: int
    confirmed: int
    executions: int
    complete_cost: int


def finish(choice: Nominee, fresh: Iterable[Block], *, blocks=13):
    """Consume just the required requests and drop all other contrasts."""
    if not choice.mask:
        return Decision(0, 0, choice.executions, choice.executions)
    t = Confirmation(choice, blocks)
    for b in fresh:
        t.add(b.restrict(t.arms))
        if t.status != "pending":
            return Decision(
                choice.mask,
                choice.mask if t.status == "confirmed" else 0,
                t.executions,
                choice.executions + blocks * len(t.arms),
            )
    raise ValueError("Incomplete confirmation")
