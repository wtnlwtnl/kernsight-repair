"""Precommit a whole group of matched requests before looking at their outcomes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from . import pilot, ranges


@dataclass(frozen=True)
class Batch:
    tickets: tuple[int, ...]
    versions: tuple[int, ...]

    @property
    def calls(self):
        return len(self.tickets) * len(self.versions)


@dataclass(frozen=True)
class Verdict:
    decision: ranges.Outcome
    calls: int
    extra: int
    groups: int
    any_veto: bool


class Grouped:
    """A common horizon with a constant set of bindings for each whole group.

    Inspect next and collect the entire indicated cross product in any fixed
    order. Return one Block per input, in input order. No adaptation within
    a group. The cost includes every measured cell, including those whose
    value would already be immaterial to a rowwise implementation.
    """

    def __init__(self, pick: pilot.Nominee, tickets: Sequence[int], span=8, *, budget=80):
        tokens = tuple(tickets)
        if (
            type(span) is not int
            or span < 1
            or any(type(t) is not int for t in tokens)
            or len(set(tokens)) != len(tokens)
            or pick.tokens.intersection(tokens)
        ):
            raise ValueError("Invalid group width or repeated request ticket")
        self._trial = ranges.Trial(pick, len(tokens), budget=budget)
        self.tickets = tokens[: self._trial.design.n]
        self.span = span
        self.measured = 0
        self.calls = pick.executions
        self.groups = 0
        self.any_veto = False

    @property
    def next(self):
        required = self._trial.needed
        if not required:
            return None
        return Batch(self.tickets[self.measured : self.measured + self.span], required)

    def add(self, rows: Sequence[pilot.Block]):
        rows = tuple(rows)
        group = self.next
        if (
            not group
            or tuple(r.token for r in rows) != group.tickets
            or any(set(row.order) != set(group.versions) for row in rows)
        ):
            raise ValueError("Return every planned binding and request exactly once")
        shape = len(self._trial.pick.target.limits)
        if any(len(v) != shape for r in rows for v in r.elapsed.values()):
            raise ValueError("Different job shape")
        for row in rows:
            if not row.valid[self._trial.pick.mask]:
                self.any_veto = True
            if self._trial.needed:
                self._trial.add(row)
        self.measured += len(rows)
        self.calls += group.calls
        self.groups += 1

    def result(self):
        d = self._trial.result()
        extra = self.calls - d.cost
        if not 0 <= extra <= min(
            d.full_cost - d.cost, (len(self._trial.arms) + 1) * (self.span - 1)
        ) or (d.confirmed and self.any_veto):
            raise RuntimeError("Inconsistent grouping cost or veto")
        return Verdict(d, self.calls, extra, self.groups, self.any_veto)
