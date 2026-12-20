"""Use only unspent binomial tail probability to try a constant policy.

The adaptive assignment keeps priority. Inputs must be the full nominal
confirmation schedule. Never use missing cells or change the pilot here.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import comb

from . import deadlines as dd


@lru_cache(maxsize=16)
def cutoff(n: int, k: int):
    """Smallest threshold whose tail together with the original costs at most 5%."""
    if type(n) is not int or type(k) is not int or not 0 < k <= n:
        raise ValueError("Invalid binomial design")
    ways = sum(comb(n, i) for i in range(k, n + 1))
    if 20 * ways > 1 << n:
        raise ValueError("Primary test already exceeds 5 percent")
    extra = 0
    for i in range(n, -1, -1):
        extra += comb(n, i)
        if 20 * (ways + extra) > 1 << n:
            return i + 1
    raise RuntimeError("No threshold")


@dataclass(frozen=True)
class Decision:
    report: dd.Report
    secondary: bool
    cutoff: int


def decide(plan, rows, checks):
    if len(rows) != plan.design.n:
        raise ValueError("Incomplete dense trial")
    k = plan.design.k
    extra = cutoff(plan.design.n, k)
    all_ok = dict.fromkeys(plan.arms, True)
    panel = dd.Panel(plan, rows, all_ok)
    timing = panel.level(k)
    actions = plan.rule.outputs if timing > 0 else ({plan.rule.default} if timing == 0 else set())
    if any(type(checks.get(a)) is not bool for a in actions):
        raise ValueError("Missing post-trial checks")
    if timing == 0 and plan.rule.cases and all(panel.misses(a, 0) >= extra for a in plan.arms[2:]):
        # At nominal values the primary anchor already certifies S at all deadlines.
        # An extension beyond nominal uses the stronger threshold on S as well.
        constant = dd.Rule(plan.rule.width, plan.rule.default)
        level = max(1, panel.level(extra, constant=True))
        if not checks[constant.default]:
            level = -1
        return Decision(dd.Report(constant, level, plan.cost), True, extra)
    # An external veto is not a reason to reconsider the other policy.
    all_ok.update(checks)
    return Decision(plan.confirm(rows, all_ok), False, extra)
