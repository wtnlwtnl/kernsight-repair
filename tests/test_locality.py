"""Witness threshold and single-switch sharpness on complete timing decisions."""

from fractions import Fraction
from itertools import combinations, combinations_with_replacement, product

import pytest

from kernsight import balance, grades, locality, pilot
from kernsight import deadlines as dd


def table(samples, labels=((1, 1),), guard=True, limits=(150.0,) * 3):
    plan = dd.Plan(
        dd.Rule(3, 3, labels), limits, frozenset((-1, -2, -3)), 21, grades.Design(13, 10)
    )
    rows = []
    for i, case in enumerate(samples):
        rows.append(
            pilot.Block(i, (0, 1, 2, 3), dict(enumerate(case)), dict.fromkeys(range(4), True))
        )
    return dd.Panel(plan, rows, {1: guard, 2: True, 3: True})


def additive(installed):
    a, b, c = installed
    return (installed, (100, b, c), (a, 100, 100), (100, 100, 100))


def test_seven_rows_and_two_independently_sufficient_deadlines():
    cases = list(
        map(additive, [(300, 160, 160)] * 7 + [(300, 100, 100)] * 3 + [(300, 230, 230)] * 3)
    )
    for row in cases:
        i, a, b, w = map(sum, row)
        assert a + b == i + w and w == 300
    p = table(cases)
    report = locality.screen(p, 10, 10, 500)
    assert p.complete(10, 500) and not report.one_switch_suffices
    assert not report.excluded and not report.misplaced
    assert not balance.crossing_pairs(p.rule)
    assert report.threshold == 7 and report.possible == report.required == 6
    assert sum(s.active for s in report.singles) == 1
    assert next(s for s in report.singles if s.active).late == (0, 7, 7)
    # Stage 3 now ties its inclusive easy cap on one otherwise decisive input.
    cases[0] = additive((300, 160, 155))
    p = table(cases)
    report = locality.screen(p, 10, 10, 500)
    assert not p.complete(10, 500) and report.excluded == 4 and report.possible == 2


def test_two_active_with_an_improvement_or_a_negative_residual():
    r = (100,) * 3
    for row in (
        ((250, 250, 60), (100, 250, 60), (250, 100, 60), (100, 100, 60)),
        ((240, 240, 100), (100, 230, 100), (230, 100, 100), r),
    ):
        i, a, b, w = map(sum, row)
        assert (w < 300) != (a + b < i + w)
        assert balance.Totals(i, a, b, w, Fraction(300)).direct(500)
        p = table([row] * 13, ((5, 1), (6, 2)))
        screen = locality.screen(p, 10, 10, 500)
        assert p.complete(10, 500) and screen.possible == 3
        assert all(t.possible.bit_count() == 1 for t in screen.singles)
        assert not screen.misplaced
        # The other singleton cannot take over either maximal label.
        inverted = table([row] * 13, ((5, 2), (6, 1)))
        bad = locality.screen(inverted, 10, 10, 500)
        assert not bad.excluded and bad.misplaced == 3 and not inverted.complete(10, 500)


def test_sharp_width_for_local_stage_restoration():
    row = ((6604, 6604, 6000), (2000, 6604, 6000), (6604, 2000, 6000), (2000, 2000, 6000))
    p = table([row] * 13, ((5, 1), (6, 2)), limits=(3000.0, 3000.0, 9000.0))
    assert p.complete(10, 396) and locality.screen(p, 10, 10, 396).possible == 3
    assert not p.complete(10, 397) and not locality.screen(p, 10, 10, 397).possible


def test_guard_and_cutoffs():
    p = table([additive((300, 160, 160))] * 13, guard=False)
    assert not locality.screen(p, 10, 10, 500).possible
    assert not p.complete(10, 500)
    for args in [(10, 3, 0), (True, 13, 0), (14, 12, 0), (10, 10, -1), (10, 10, 2001)]:
        with pytest.raises(ValueError):
            locality.screen(p, *args)
    with pytest.raises(ValueError):
        locality.required(dd.Rule(3, 1))


def test_every_bit_of_every_antichain_in_three_dimensions():
    seen = 0
    for count in range(4):
        for keys in combinations(range(7), count):
            if any(x & y in (x, y) for x, y in combinations(keys, 2)):
                continue
            for labels in product((1, 2), repeat=count):
                rule = dd.Rule(3, 3, tuple(zip(keys, labels)))
                essential = sum(
                    t
                    for t in (1, 2, 4)
                    if any(rule.lookup(j) != 3 and rule.lookup(j | t) == 3 for j in range(8))
                )
                assert locality.required(rule) == essential
                seen += 1
    assert seen > 30


def test_all_three_row_panels_including_weak_majorities():
    # Separate losses of job eligibility and of either individual local goal.
    choices = [(100, 100, 100), (100, 160, 100), (100, 100, 160), (100, 160, 160), (100, 250, 180)]
    n = 3
    base = (300, 160, 160)
    hits = (2, 2, 3, 1)
    misses = (2, 3, 1, 3)
    seen = [0] * 4
    for pairs in combinations_with_replacement(product(choices, repeat=2), n):
        rows = [(base, x, y, (100, 100, 100)) for x, y in pairs]
        p = table(rows, ())
        for idx, (h, m) in enumerate(zip(hits, misses)):
            admissible = []
            for mask in range(8):
                singles = {a for a in (1, 2) if p.hits(a, mask, 500) >= h}
                needs_pair = all(p.misses(a, mask, 500) >= m for a in (1, 2))
                assert not (needs_pair and singles)
                admissible.append(singles | ({3} if needs_pair else set()))
            if not all(admissible) or 3 not in admissible[7]:
                continue
            mask = locality.screen(p, h, m, 500).possible
            for d in range(8):
                lifted = d | (7 ^ mask)
                assert (3 in admissible[lifted]) == (3 in admissible[d])
                assert admissible[lifted] <= admissible[d]
            seen[idx] += 1
    assert min(seen) > 0
