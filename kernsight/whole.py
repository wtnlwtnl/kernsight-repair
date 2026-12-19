"""Matched interventions on an isolated whole program with no local service budgets.

Missing measurements are explicit. They can never count as evidence that
the slower alternative was unnecessary, or that the larger set was needed.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

from .minimal import WINS, N

LIVE = "installed"
FULL = "previous"
SMALL = ("focus", "rest")
POLICIES = ("joint", "separate", "smallest", "reduce", "focus", "release")


@dataclass(frozen=True)
class Evidence:
    n: int
    observed: int
    timely: int
    joint: int
    misses: tuple[int, ...]
    median_gain: float | None
    median_ns: float | None
    control_ns: float | None

    @property
    def complete(self):
        return self.n == self.observed

    @property
    def feasible(self):
        return self.complete and 2 * self.timely > self.n

    def accepts(self, policy):
        if self.n != N or policy not in POLICIES:
            raise ValueError("Need a prespecified 10-block test and known policy")
        if not self.complete or self.timely < WINS:
            return False
        if policy == "joint":
            return self.joint >= WINS
        if policy == "separate":
            return all(x >= WINS for x in self.misses)
        return True


def contrasts(rows, limit):
    """One control, one or three restoration choices. The full release is last."""
    if (
        len(rows) not in (N, 20)
        or not math.isfinite(limit)
        or limit <= 0
        or set(rows[0]) not in ({LIVE, FULL}, {LIVE, FULL, *SMALL})
    ):
        raise ValueError("Unexpected experiment or missing limit")
    roles = (*SMALL, FULL) if len(rows[0]) == 4 else (FULL,)
    timely = []
    for r in rows:
        if set(r) != {LIVE, *roles} or any(
            v is not None and (type(v) is not int or v <= 0) for v in r.values()
        ):
            raise ValueError("Use positive integer durations or explicit unknowns")
        timely.append(
            {
                k: None
                if r[LIVE] is None or r[k] is None
                else (r[k] <= limit and 5 * r[k] < 4 * r[LIVE])
                for k in roles
            }
        )
    result = {}
    for role in roles:
        alternatives = SMALL if role == FULL and len(roles) > 1 else ()
        matched = [(r[role], r[LIVE]) for r in rows if r[role] is not None and r[LIVE] is not None]
        result[role] = Evidence(
            len(rows),
            len(matched),
            sum(q[role] is True for q in timely),
            sum(q[role] is True and all(q[s] is False for s in alternatives) for q in timely),
            tuple(sum(q[s] is False for q in timely) for s in alternatives),
            statistics.median(1 - x / y for x, y in matched) if matched else None,
            statistics.median(x for x, _ in matched) if matched else None,
            statistics.median(y for _, y in matched) if matched else None,
        )
    return result


def choose(evidence, policy="joint"):
    if policy not in POLICIES:
        raise ValueError("Unknown rule")
    candidates = (*SMALL, FULL) if "focus" in evidence else (FULL,)
    if set(evidence) != set(candidates):
        raise ValueError("Cannot omit an alternative")
    if policy == "release":
        candidates = (FULL,)
    elif policy == "focus":
        candidates = candidates[:1]
    elif policy == "reduce" and not evidence[FULL].accepts(policy):
        return None
    return next((k for k in candidates if evidence[k].accepts(policy)), None)


def decision(policy, chosen, audit, witnesses, losses):
    confirmed = bool(chosen and audit[chosen].accepts(policy))
    preserved = bool(confirmed and witnesses and not losses[chosen])
    return {
        "choice": chosen,
        "confirmed": confirmed,
        "kept": preserved,
        "no_witness": confirmed and not witnesses,
        "veto": bool(confirmed and witnesses and losses[chosen]),
    }


def assess(outcome, reference):
    valid = {k for k, h in reference.items() if h.feasible}
    minimal = valid - {FULL} if valid.intersection(SMALL) else valid
    role = outcome["choice"]
    held = outcome["kept"]
    return {
        **outcome,
        "timely_only": outcome["confirmed"] and role in valid,
        "attains": held and role in valid,
        "minimal": held and role in minimal,
        "overreach": held and role in valid and role not in minimal,
        "uncertain": bool(
            held
            and role == FULL
            and any(not reference[k].complete for k in SMALL if k in reference)
        ),
        "late_or_invalid": held and role not in valid,
    }
