"""A necessary row count for each stage that can force the second edit.

A screen can refute a proposed rule, never authorize it. All counts refer
to one common set of measurements. See docs/locality.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import deadlines


@dataclass(frozen=True)
class Single:
    arm: int
    valid: bool
    job_hits: int
    late: tuple[int, ...]
    active: bool
    possible: int


@dataclass(frozen=True)
class Screen:
    singles: tuple[Single, Single]
    threshold: int
    possible: int
    required: int
    excluded: int
    misplaced: int

    @property
    def one_switch_suffices(self):
        """Conditional on some complete approval. Silence confers no approval."""
        return self.possible.bit_count() <= 1


def required(rule: deadlines.Rule):
    """Exact bit dependence of the pair-vs-single decision, ignoring ties."""
    if not isinstance(rule, deadlines.Rule) or rule.default.bit_count() != 2:
        raise ValueError("Expected a pair at all deadlines")
    result = 0
    for label, _ in rule.cases:
        # Adding any missing bit to this maximal label forces the pair.
        result |= rule.all ^ label
    return result


def screen(panel: deadlines.Panel, hits: int, misses: int, radius: int = 0) -> Screen:
    """O(n d) row-stage checks, no enumeration of the 2**d protected sets.

    possible includes all stages that could ever force a second edit.
    excluded flags required stages with too few qualifying joint witnesses
    for every arm. misplaced also checks the specific singleton of each label.
    Neither field is a sufficient condition for passing confirmation.
    """
    if not isinstance(panel, deadlines.Panel):
        raise TypeError("Use a fresh measured panel")
    rule = panel.rule
    need = required(rule)
    if (
        any(type(k) is not int or not 1 <= k <= panel.n for k in (hits, misses))
        or hits + misses <= panel.n
        or type(radius) is not int
        or not 0 <= radius <= 2000
    ):
        raise ValueError("Incompatible cutoffs or radius")
    threshold = hits + misses - panel.n
    stats = {}
    possible = 0
    for arm in panel.arms:
        if arm == rule.default:
            continue
        rows = [x for x in panel.observed[arm] if x is not None and x.job >= radius]
        active = panel.good[arm] and len(rows) >= hits
        late = tuple(sum(x.stages[i] < -radius for x in rows) for i in range(rule.width))
        mask = sum(1 << i for i, t in enumerate(late) if active and t >= threshold)
        stats[arm] = Single(arm, panel.good[arm], len(rows), late, active, mask)
        possible |= mask
    misplaced = 0
    for label, arm in rule.cases:
        misplaced |= (rule.all ^ label) & ~stats[arm].possible
    left, right = stats.values()
    return Screen((left, right), threshold, possible, need, need & ~possible, misplaced)
