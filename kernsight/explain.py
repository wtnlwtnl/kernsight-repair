"""Explain a certified deadline rule using at most 64 states, regardless of stage count.

A stage *blocks* a singleton label when it is not in that label's
maximal deadline set. A pair is necessary within the nominee exactly
when all labels are blocked. These operations run after confirmation.
"""

from __future__ import annotations

from collections import Counter
from typing import NamedTuple

from .deadlines import Report, Rule, within


class Minimum(NamedTuple):
    mask: int
    size: int
    ties: int


def _indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def blockers(rule: Rule):
    """One bit per label, one mask per stage, in physical order."""
    return tuple(
        sum(1 << k for k, (cover, _) in enumerate(rule.cases) if not cover & (1 << j))
        for j in range(rule.width)
    )


def _action(rule, state):
    return next(
        (edit for k, (_, edit) in enumerate(rule.cases) if not state & (1 << k)), rule.default
    )


def _minimum(codes, goal, allowed, initial=0):
    """Count all minimum additional witnesses. Return the lowest mask on ties."""
    best = {initial: Minimum(0, 0, 1)}
    for j in _indices(allowed):
        x = codes[j]
        if not x:
            continue
        new = best.copy()
        for old, (mask, size, ties) in best.items():
            dest = old | x
            if dest == old:
                continue
            prev = new.get(dest)
            nxt = mask | (1 << j)
            if prev is None or size + 1 < prev.size:
                new[dest] = Minimum(nxt, size + 1, ties)
            elif size + 1 == prev.size:
                new[dest] = Minimum(min(nxt, prev.mask), prev.size, prev.ties + ties)
        best = new
    if goal not in best:
        raise ValueError("The available deadlines do not force this pair")
    return best[goal]


def counts(rule: Rule):
    """Count assignments per edit and directed changes on adding each stage.

    Values count sets, without any probability model on maintainer preferences.
    A transition which changes an action must start from a state in which
    that stage was not selected. Thus all sets at its origin count once.
    """
    codes = blockers(rule)
    freq = {0: 1}
    for x, multiplicity in Counter(codes).items():
        choices = (1 << multiplicity) - 1
        new = freq.copy()
        for old, n in freq.items():
            dest = old | x
            new[dest] = new.get(dest, 0) + choices * n
        freq = new
    by_edit = Counter()
    action = {state: _action(rule, state) for state in freq}
    for state, n in freq.items():
        by_edit[action[state]] += n
    by_type = {}
    for x in set(codes):
        changes = larger = 0
        for state, n in freq.items():
            a, b = action[state], action[state | x]
            if a != b:
                changes += n
                if b.bit_count() > a.bit_count():
                    larger += n
        by_type[x] = (changes, larger)
    return dict(sorted(by_edit.items())), tuple(by_type[x] for x in codes)


def waivers(rule: Rule, selected: int):
    """Every inclusion-minimal set to remove to get a singleton, with its action."""
    if rule.lookup(selected).bit_count() != 2:
        return ()
    changes = {selected & ~mask for mask, _ in rule.cases}
    minimal = [v for v in changes if not any(w != v and within(w, v) for w in changes)]
    return tuple(
        (v, rule.lookup(selected ^ v)) for v in sorted(minimal, key=lambda m: (m.bit_count(), m))
    )


def explain(report: Report, selected: int, *, stages, edits, radius_bp=0):
    """Describe the already confirmed branches. Never extrapolate beyond a report."""
    rule = report.rule
    if (
        len(stages) != rule.width
        or len(edits) < rule.default.bit_length()
        or len(set(stages)) != len(stages)
        or len(set(edits)) != len(edits)
        or any(not isinstance(x, str) or not x for x in (*stages, *edits))
    ):
        raise ValueError("Expected distinct stage and edit names in physical order")
    if type(radius_bp) is not int or not 0 <= radius_bp <= 2000:
        raise ValueError("Expected a tolerance of 0 to 2000 basis points")
    action = report.recommend(selected, radius_bp)
    if not action or report.level < 1:
        return None

    def names(mask):
        return [stages[j] for j in _indices(mask)]

    def actions(mask):
        return [edits[j] for j in _indices(mask)]

    by_edit, edges = counts(rule)
    out = {
        "within_edits": actions(rule.default),
        "sets_by_recommendation": [{"edits": actions(m), "sets": n} for m, n in by_edit.items()],
        "edges_per_stage": 1 << (rule.width - 1),
        "adding_stage": [
            {"stage": stage, "changes_choice": n, "forces_pair": f}
            for stage, (n, f) in zip(stages, edges, strict=True)
        ],
    }
    if rule.default.bit_count() == 1:
        return {**out, "case": "one_edit_always"}
    codes = blockers(rule)
    goal = (1 << len(rule.cases)) - 1
    if action == rule.default:
        witness = _minimum(codes, goal, selected)
        return {
            **out,
            "case": "two_edits",
            "smallest_forcing_set": names(witness.mask),
            "equally_small_sets": witness.ties,
            "minimal_waivers": [
                {"drop": names(m), "remaining_edits": actions(a)}
                for m, a in waivers(rule, selected)
            ],
        }
    initial = 0
    for j in _indices(selected):
        initial |= codes[j]
    witness = _minimum(codes, goal, rule.all ^ selected, initial)
    return {
        **out,
        "case": "one_edit_now",
        "smallest_addition_for_pair": names(witness.mask),
        "equally_small_additions": witness.ties,
    }


def receipt(data, protected, *, radius_bp=0):
    """Recompute a named experiment and answer only for a certified complete policy."""
    from . import experiment

    if isinstance(protected, str):
        raise TypeError("Provide a list of stage names")
    selected = tuple(protected)
    # Replays the episode including every behavior check and skip before using any label.
    chosen = experiment.recommend(data, selected, radius_bp=radius_bp)
    if not chosen or data["level"] < 1:
        return None
    stages = data["stages"]
    edits = [name for name, _ in data["sites"]]
    frozen = data["pilot"]

    def mask(fields, lookup):
        positions = {name: j for j, name in enumerate(lookup)}
        return sum(1 << positions[name] for name in fields)

    pair = mask(frozen["primary"], edits)
    cases = tuple(
        (mask(x["covers"], stages), mask(x["edits"], edits)) for x in frozen["exceptions"]
    )
    rule = Rule(len(stages), pair, cases)
    result = Report(rule, data["level"], data["observed"])
    requested = mask(selected, stages)
    if result.recommend(requested, radius_bp) != mask(chosen, edits):
        raise ValueError("Inconsistent choice")
    return explain(result, requested, stages=stages, edits=edits, radius_bp=radius_bp)
