"""Fixed-budget repair decisions. The policy never sees the injected incident type.

A trial represents two executions of the same request batch on isolated states,
one under the unchanged release and one with a proposed edit. Trial order is
randomized outside this module, independently for every pair.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Pair:
    control_ns: int
    edited_ns: int
    same_result: bool
    edited_first: bool

    def __post_init__(self):
        if any(not math.isfinite(v) or v <= 0 for v in (self.control_ns, self.edited_ns)):
            raise ValueError("Both executions require finite positive durations")

    @property
    def gain(self):
        return 1 - self.edited_ns / self.control_ns


@dataclass(frozen=True)
class Gate:
    alpha: float = 0.05
    gain: float = 0.20
    samples: int = 10
    budget: int = 2

    def __post_init__(self):
        if not (0 < self.alpha < 1 and 0 < self.gain < 1):
            raise ValueError("Expected probabilities and a positive fractional speed improvement")
        if not (1 <= self.samples <= 1000 and 1 <= self.budget <= 100):
            raise ValueError("Invalid trial budget")


@dataclass(frozen=True)
class Evidence:
    wins: int
    p: float
    median_gain: float
    median_control_ns: float
    median_edited_ns: float
    valid: bool
    healthy: bool
    improvement: bool

    @property
    def accepted(self):
        return self.valid and self.healthy and self.improvement

    @property
    def reason(self):
        if not self.valid:
            return "output_changed"
        if not self.healthy:
            return "still_slow"
        if not self.improvement:
            return "unattributed_recovery"
        return "verified"


@lru_cache(maxsize=128)
def required_wins(gate: Gate = Gate()) -> int:
    """Smallest acceptable win count. A value of n+1 means rejection is certain."""
    total = 0
    for k in range(gate.samples, -1, -1):
        total += math.comb(gate.samples, k)
        if total / (1 << gate.samples) > gate.alpha / gate.budget:
            return k + 1
    raise ArithmeticError("Invalid probability threshold")


def check(trials: Sequence[Pair], limit_ns: float, gate: Gate = Gate()) -> Evidence:
    if len(trials) != gate.samples or not math.isfinite(limit_ns) or limit_ns <= 0:
        raise ValueError("The fixed sample size and healthy limit must be specified before probing")
    # Under H0, Pr(next pair beats the margin | past) <= 1/2. Ties count against an edit.
    wins = sum(1 for r in trials if r.edited_ns < (1 - gate.gain) * r.control_ns)
    tail = sum(math.comb(gate.samples, k) for k in range(wins, gate.samples + 1)) / (
        1 << gate.samples
    )
    median = statistics.median(p.edited_ns for p in trials)
    return Evidence(
        wins,
        tail,
        statistics.median(p.gain for p in trials),
        statistics.median(p.control_ns for p in trials),
        median,
        all(p.same_result for p in trials),
        median <= limit_ns,
        tail <= gate.alpha / gate.budget,
    )


POLICIES = ("blind", "health", "health+output", "paired", "top1", "verified")


def choose(policy: str, evidence: Sequence[Evidence], gate: Gate = Gate()) -> int | None:
    """Return a probe index or abstain. Never pick an untested action."""
    if policy not in POLICIES or len(evidence) > gate.budget:
        raise ValueError("Unknown policy or too many probes")
    for i, e in enumerate(evidence):
        if policy == "blind":
            return i
        if policy == "top1" and i:
            break
        if policy == "health" and e.healthy:
            return i
        if policy == "health+output" and e.healthy and e.valid:
            return i
        if policy == "paired" and e.healthy and e.improvement:
            return i
        if policy in {"verified", "top1"} and e.accepted:
            return i
    return None


@dataclass(frozen=True)
class Screen:
    count: int
    reason: str
    evidence: Evidence | None

    @property
    def accepted(self):
        return self.evidence is not None and self.evidence.accepted


def screen(trials: Iterable[Pair], limit_ns: float, gate: Gate = Gate()) -> Screen:
    """Stop on impossibility only. A positive decision still requires every pair.

    The input iterator is lazy, so omitted calls need not execute. The equivalence
    guarantee concerns a fixed stream. Skipping a call on a stateful machine can
    alter the timings of all remaining candidates.
    """
    if not math.isfinite(limit_ns) or limit_ns <= 0:
        raise ValueError("A finite positive latency limit must be fixed up front")
    need = required_wins(gate)
    if need > gate.samples:
        return Screen(0, "insufficient_budget", None)
    observed = []
    wins = 0
    for p in trials:
        observed.append(p)
        remaining = gate.samples - len(observed)
        if remaining == 0:
            ev = check(observed, limit_ns, gate)
            return Screen(gate.samples, ev.reason, ev)
        if not p.same_result:
            return Screen(len(observed), "output_changed", None)
        wins += int(p.edited_ns < (1 - gate.gain) * p.control_ns)
        if wins + remaining < need:
            return Screen(len(observed), "unattributed_recovery", None)
        # Optimistic lower bound on the final median, even for even sample counts.
        if statistics.median([x.edited_ns for x in observed] + [0] * remaining) > limit_ns:
            return Screen(len(observed), "still_slow", None)
    raise ValueError("Trace ended without a decision")
