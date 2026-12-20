"""Exact checks against enumeration, dense assignment and the matched verifier."""

from itertools import combinations, combinations_with_replacement, permutations, product
from random import Random

import pytest

from kernsight import deadlines as dd
from kernsight import grades, pairing, pilot
from scripts.pairing_reference import Checked


def test_all_binary_statuses_ties_and_strict_boundaries():
    for n in (1, 2, 3):
        orders = tuple(permutations(range(n)))
        for controls in combinations_with_replacement((5, 6, 10), n):
            for alts in product((3, 4, 8, 9), repeat=n):
                for states in product(range(3), repeat=n):
                    eligible = [s != 0 for s in states]
                    valid = [s != 1 for s in states]
                    got = pairing.bounds(controls, alts, eligible, valid)
                    hits = {
                        p: sum(
                            states[i] == 2 and 5 * alts[i] < 4 * controls[j]
                            for i, j in enumerate(p)
                        )
                        for p in orders
                    }
                    assert min(hits.values()) == hits[got.low_order] == got.low
                    assert max(hits.values()) == hits[got.high_order] == got.high
                    assert sum(valid) - got.high == got.least_misses
                    assert sum(valid) - got.low == got.most_misses


def test_ambiguous_matches_and_strata():
    dur = 10**30
    a, b = [dur * i for i in (5, 10, 15)], [dur * i for i in (3, 7, 10)]
    flags = [True] * 3
    pooled = pairing.bounds(a, b, flags, flags)
    assert (pooled.low, pooled.high) == (1, 3)
    groups = ["a", "b", "a"]
    blocks = pairing.bounds(a, b, flags, flags, groups=groups)
    assert blocks.low == 2 and blocks.high == 3
    assert blocks.low_order[1] == blocks.high_order[1] == 1
    assert pairing.bounds(a, b, flags, flags, groups=list("abc")).low == 3


def test_obligations_equal_brute_force_for_all_small_antichains():
    for width in (2, 3, 4):
        for count in range(7):
            for cases in combinations(range((1 << width) - 1), count):
                if any(dd.within(a, b) for a, b in combinations(cases, 2)):
                    continue
                rule = dd.Rule(width, 3, tuple((m, 1) for m in cases))
                masks = [m for m in range(1 << width) if rule.lookup(m) == 3]
                assert sorted(pairing.forces(rule)) == [
                    m for m in masks if not any(t != m and dd.within(t, m) for t in masks)
                ]


def test_crossing_labels_at_large_width():
    width = 1000
    all_bits = (1 << width) - 1
    cases = tuple((all_bits ^ (3 << (150 * i)), 1) for i in range(6))
    assert len(set(pairing.forces(dd.Rule(width, 3, cases)))) == 64


def setup(cases=((5, 2),), default=3):
    return dd.Plan(
        dd.Rule(3, default, cases), (30, 27.75, 31), frozenset(range(3)), 12, grades.Design(16, 12)
    )


def shuffle(rows, arm, order):
    return [
        pilot.Block(
            r.token,
            r.order,
            {**r.elapsed, arm: rows[j].elapsed[arm]},
            {**r.valid, arm: rows[j].valid[arm]},
        )
        for r, j in zip(rows, order, strict=True)
    ]


def draw(rng, n):
    result = []
    for i in range(3, 3 + n):
        elapsed = {
            a: tuple(rng.randint(5, lim) for lim in caps)
            for a, caps in enumerate(((70, 70, 70), (50, 60, 44), (32, 44, 27), (29, 28, 33)))
        }
        result.append(
            pilot.Block(
                i, tuple(elapsed), elapsed, {a: not a or rng.random() > 0.04 for a in elapsed}
            )
        )
    return result


def test_every_joint_pairing_with_invalid_outputs_and_guard():
    rng = Random(212)
    for cases, action in (((), 1), ((), 3), (((5, 2),), 3), (((5, 2), (1 << 1, 1)), 3)):
        p = setup(cases, action)
        for groups in (None, ("x", "y", "x")):
            allowed = [
                pmt
                for pmt in permutations(range(3))
                if groups is None or tuple(groups[i] for i in pmt) == groups
            ]
            for _ in range(6):
                rows = draw(rng, 3)
                good = {a: rng.random() > 0.07 for a in p.arms}
                k = rng.choice((1, 2, 3))
                robust = Checked(p, rows, good, groups=groups)
                direct = []
                for perms in product(allowed, repeat=len(robust.arms)):
                    other = rows
                    for a, perm in zip(robust.arms, perms, strict=True):
                        other = shuffle(other, a, perm)
                    direct.append(dd.Panel(p, other, good))
                for const in (False, True):
                    got = robust.level(k, constant=const)
                    assert got == min(d.level(k, constant=const) for d in direct)
                    if got < 2001:
                        failure = robust.failure(got + 1, k, constant=const)
                        assert not failure.passed(k)
                        remap = [failure.witness.index(i) for i in range(3)]
                        other = shuffle(rows, failure.arm, remap)
                        assert dd.Panel(p, other, good).level(k, constant=const) <= got


def test_point_misses_consume_invalid_rows_and_boundaries_relax():
    elapsed = {0: (40, 20, 40), 1: (30, 25, 25), 2: (40, 25, 14), 3: (26, 26, 26)}
    rows = [
        pilot.Block(i, tuple(elapsed), elapsed, {0: True, 1: i != 5, 2: True, 3: True})
        for i in range(3, 19)
    ]
    panel = Checked(setup(()), rows, {1: False, 2: False, 3: True})
    assert panel.interval(1, 0).least_misses == 15
    assert panel.interval(1, 0, signed=-1).least_misses == 0
    assert panel.level(12) == 0
    assert panel.level(16) < 0
    assert panel.interval(2, 0).low == 16 and panel.interval(2, 1).high == 0
    assert panel.conditions > 0


@pytest.mark.parametrize(
    "args",
    [
        ([], [], [], []),
        ([1], [1], [True], [0]),
        ([0], [1], [True], [True]),
        ([9.5], [1], [True], [True]),
        ([6], [1], [], [False]),
    ],
)
def test_malformed(args):
    with pytest.raises(ValueError):
        pairing.bounds(*args)


def test_bad_queries():
    rows = draw(Random(97), 3)
    p = setup()
    guard = dict.fromkeys(p.arms, True)
    for groups in ((), "123", [None] * 3, ["1", "", "j"]):
        with pytest.raises(ValueError):
            pairing.Panel(p, rows, guard, groups=groups)
    with pytest.raises(ValueError):
        pairing.Panel(p, rows, {3: True})
    with pytest.raises(ValueError):
        pairing.Panel(p, rows + rows, guard)
    panel = pairing.Panel(p, rows, guard)
    for a, m, s in ((0, 1, 0), (1, 8, 0), (2, 7, 2001), (False, 1, 0), (2, 3, -2001)):
        with pytest.raises(ValueError):
            panel.interval(a, m, signed=s)
    for level, votes in ((-1, 1), (1, -1), (2002, 1)):
        with pytest.raises(ValueError):
            panel.failure(level, votes)


def test_action_comparison_matches_exhaustive_relabelled_projections():
    from kernsight.agreement import disagreement

    rng = Random(203)

    def rule(d):
        if rng.randrange(7) == 0:
            return dd.Rule(d, rng.choice([1, 2]))
        size = rng.randrange(d)
        masks = list(combinations(range(d), size))
        labels = rng.sample(masks, rng.randint(0, min(len(masks), 6)))
        return dd.Rule(d, 3, tuple((sum(1 << i for i in x), rng.choice([1, 2])) for x in labels))

    for _ in range(450):
        d = rng.randint(2, 9)
        p = rng.randint(2, d)
        left, right = rule(d), rule(p)
        keep = tuple(rng.sample(range(d), p))
        got = disagreement(left, right, keep)
        bad = set()
        for mask in range(1 << p):
            other = sum(1 << keep[i] for i in range(p) if mask & (1 << i))
            if left.lookup(other) != right.lookup(mask):
                bad.add(other)
        assert (got in bad) if bad else got is None
        assert disagreement(left, left) is None
    a = dd.Rule(1000, 3, (((1 << 1000) - 2, 1),))
    assert disagreement(a, dd.Rule(999, 1), tuple(range(1, 1000))) is None
    assert disagreement(a, dd.Rule(1000, 3)) == (1 << 1000) - 2
    with pytest.raises(ValueError):
        disagreement(a, dd.Rule(2, 3), (2, 2))
