"""Confirm one frozen rule using the fair choice between two prescribed orders."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import NamedTuple

from . import deadlines, necessity, order_game


class Column(NamedTuple):
    direction: str
    arm: int
    mask: int


def columns(rule: deadlines.Rule) -> tuple[Column, ...]:
    """The column list depends only on the nomination. No observed duplicate removal."""
    if rule.width != 3:
        raise ValueError("The calibration requires three deadlines")
    policy = necessity.Policy(rule.width, rule.default, rule.cases)
    required = [Column("hit", rule.default, rule.all)]
    required.extend(Column("hit", action, mask) for mask, action in rule.cases)
    required.extend(
        Column("miss", a, m) for m in policy.forces() for a in necessity.proper(rule.default)
    )
    return tuple(required)


@dataclass(frozen=True)
class Orientation:
    # Issued by the experimenter before reading any output in a row.
    first: tuple[int, ...]
    bit: int

    def __post_init__(self):
        if (
            type(self.first) is not tuple
            or not self.first
            or self.first[0] != 0
            or len(self.first) != len(set(self.first))
            or any(type(k) is not int or k < 0 for k in self.first)
            or type(self.bit) is not int
            or self.bit not in (0, 1)
        ):
            raise ValueError("Need a distinct control-first ordering and one bit")

    @classmethod
    def draw(cls, first):
        template = tuple(first)
        return cls(template, secrets.randbits(1))

    @property
    def order(self):
        return self.first[::-1] if self.bit else self.first


@dataclass(frozen=True)
class Report:
    rule: deadlines.Rule
    design: order_game.Design
    votes: tuple[int, ...]
    valid: bool

    @property
    def level(self):
        return self.design.level(self.votes) if self.valid else 0

    def recommend(self, protected: int, *, opposite: bool = False):
        action = self.rule.lookup(protected)
        return action if self.level >= 1 + int(opposite) else 0


def summarize(plan, rows, guards):
    """Use for a fresh order panel or a separate assessment. No order inference here."""
    panel = deadlines.Panel(plan, rows, guards)
    votes = tuple(
        (panel.hits if c.direction == "hit" else panel.misses)(c.arm, c.mask)
        for c in columns(plan.rule)
    )
    valid = all(panel.good[a] for a in plan.rule.outputs)
    return votes, valid


def confirm(plan, rows, guards, orientations):
    """Require every scheduled measurement. This cannot verify a bit's provenance."""
    if len(rows) != plan.design.n or plan.screening != 21:
        raise ValueError("Only the fixed three-candidate schedule is calibrated")
    for row, entry in zip(rows, orientations, strict=True):
        if set(entry.first) != set(plan.arms) or row.order != entry.order:
            raise ValueError("Different measurement order or action set")
    requirements = columns(plan.rule)
    d = order_game.design(len(rows), len(requirements))
    votes, valid = summarize(plan, rows, guards)
    return Report(plan.rule, d, votes, valid)
