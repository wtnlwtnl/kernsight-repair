"""Resolve a verified rollback when only some deadline decisions are known.

A clause tests whether *none* of its stages are protected. Stop at the
first true test. The final clause has the empty mask and is unconditional.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from . import experiment
from .deadlines import Rule, within


@dataclass(frozen=True)
class Branch:
    absent: int
    action: int
    witness: int


def bit(bits: int) -> int:
    if not bits:
        raise ValueError("No available stage")
    return bits & -bits


def compile_rule(rule: Rule, protected: int = 0, waived: int = 0) -> tuple[Branch, ...]:
    """Simplify the ordered labels on a subcube, preserving their priority.

    Called only on the at-most-two distinct singleton labels possible at
    the confirmation thresholds. A projected later test can be unreachable.
    """
    if (
        any(type(x) is not int or x < 0 or x > rule.all for x in (protected, waived))
        or protected & waived
    ):
        raise ValueError("Use disjoint, in-range deadline masks")
    if len({a for _, a in rule.cases}) != len(rule.cases) or len(rule.cases) > 2:
        raise ValueError("A confirmed two-thirds rule needs distinct singletons")
    pending = rule.all ^ (protected | waived)
    route = []
    for cover, action in (*rule.cases, (rule.all, rule.default)):
        if not within(protected, cover):
            continue
        absent = pending & ~cover
        # Earlier test succeeds whenever this one would succeed.
        if any(within(old.absent, absent) for old in route):
            continue
        witness = protected
        for old in route:
            if not witness & old.absent:
                witness |= bit(old.absent & ~absent)
        if rule.lookup(witness) != action or witness & waived:
            raise ValueError("Unreachable action")
        route.append(Branch(absent, action, witness))
        if not absent:
            return tuple(route)
    raise ValueError("No unconditional branch")


def essential(route: tuple[Branch, ...]) -> int:
    mask = 0
    for step in route:
        mask |= step.absent
    return mask


def _selection(fields, inventory):
    if isinstance(fields, str):
        raise TypeError("Pass a list of distinct names")
    selected = tuple(fields)
    if any(not isinstance(s, str) or s not in inventory for s in selected) or len(selected) != len(
        set(selected)
    ):
        raise ValueError("Unknown or repeated name")
    return sum(1 << inventory.index(s) for s in selected)


def _labels(names, mask):
    return [name for i, name in enumerate(names) if mask >> i & 1]


def review(receipt, *, protect=(), waive=(), radius_bp: int = 0):
    """Replay checks first. Undecided means every completion, never implicit waiver."""
    data = experiment.replay(receipt)
    names = data["stages"]
    actions = [name for name, _ in data["sites"]]
    required = _selection(protect, names)
    dropped = _selection(waive, names)
    if required & dropped:
        raise ValueError("Conflicting instructions for a stage")
    if type(radius_bp) is not int or not 0 <= radius_bp <= 2000:
        raise ValueError("Expected an integer radius from 0 to 2000 basis points")
    if data["level"] < 1 + radius_bp:
        return {"status": "outside_complete_report", "level": data["level"]}
    pilot = data["pilot"]
    default = _selection(pilot["primary"], actions)
    cases = tuple(
        (_selection(x["covers"], names), _selection(x["edits"], actions))
        for x in pilot["exceptions"]
    )
    rule = Rule(len(names), default, cases)
    route = compile_rule(rule, required, dropped)
    todo = essential(route)
    return {
        "status": "decided" if not todo else "needs_deadlines",
        "radius_bp": radius_bp,
        "protected": _labels(names, required),
        "waived": _labels(names, dropped),
        "relevant_pending": _labels(names, todo),
        "worst_individual_questions": todo.bit_count(),
        "worst_group_questions": len(route) - 1,
        "recommendation": _labels(actions, route[0].action) if not todo else None,
        "first_match": [
            {
                "if_none_protected": _labels(names, b.absent),
                "edits": _labels(actions, b.action),
                "example_protected": _labels(names, b.witness),
            }
            for b in route
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--protect", action="append", default=[])
    parser.add_argument("--waive", action="append", default=[])
    parser.add_argument("--radius-bp", type=int, default=0)
    args = parser.parse_args()
    try:
        result = review(
            json.loads(args.receipt.read_text(encoding="utf8")),
            protect=args.protect,
            waive=args.waive,
            radius_bp=args.radius_bp,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
