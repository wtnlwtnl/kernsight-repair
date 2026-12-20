"""Independent checks of the parity proof, its witnesses, and the unchanged pilot."""

from dataclasses import replace
from fractions import Fraction as F
from itertools import product
from math import comb, prod

import pytest

from kernsight import carryover as c
from kernsight import deadlines, minimal, pilot


@pytest.mark.parametrize(
    "n,k,witness", [(13, 12, F(5, 64)), (16, 14, F(9, 128)), (26, 21, F(235, 4096))]
)
def test_proof_and_explicit_coupling(n, k, witness):
    assert c.design(n).k == k
    cells = c.cover(n, k)
    cursor = F(n % 2, 2)
    sizes = [(n + 1) // 2, n // 2]
    for v in cells:
        assert v.left == cursor < v.right <= F(n, 2)
        total = F(0)
        for rows, mean, need in zip(
            sizes, [v.right, F(n, 2) - v.left], [v.split, k + 1 - v.split], strict=True
        ):
            assert mean <= need - 1 <= rows
            p = mean / rows
            total += sum(
                comb(rows, r) * p**r * (1 - p) ** (rows - r) for r in range(need, rows + 1)
            )
        assert v.bound == total <= F(1, 20)
        cursor = v.right
    assert cursor == F(n, 2)
    val, table = c.couple(n, k - 1)
    for parity, rows in enumerate(sizes):
        for count in range(rows + 1):
            mass = sum(m for ij, m in table.items() if ij[parity] == count)
            assert mass / comb(rows, count) == F(1, 2**rows)
    assert sum(w for (x, y), w in table.items() if x + y >= k - 1) == val == witness > F(1, 20)


def test_carryover_in_adjacent_pairs_alone_can_break_11_of_13():
    # Six duplicate pairs and one independent fair bit, with no longer memory.
    votes = [2 * sum(a[:6]) + a[6] for a in product(range(2), repeat=7)]
    assert F(sum(x >= 11 for x in votes), len(votes)) == F(1, 16)
    assert F(sum(x >= 12 for x in votes), len(votes)) == F(1, 64)


def test_heterogeneous_components_by_enumerating_vectors():
    for rates in product([F(0), F(1, 3), F(1, 2), F(1)], repeat=4):
        masses = {}
        for vector in product((0, 1), repeat=4):
            masses[vector] = prod(p if bit else 1 - p for p, bit in zip(rates, vector, strict=True))
        for k in range(6):
            probability = sum(v for a, v in masses.items() if sum(a) >= k)
            assert probability <= c.component(4, sum(rates), k)


def test_small_coupling_attains_true_maximum():
    # Exact rearrangements of four equally likely vectors in each parity.
    from itertools import permutations

    left = [0, 1, 1, 2]
    for k in range(1, 5):
        maximum = max(
            sum(x + y >= k for x, y in zip(left, r, strict=True)) for r in permutations(left)
        )
        assert c.couple(4, k)[0] == F(maximum, 4)
    for n in range(2, 10):
        for k in range(1, n + 1):
            for x in [F(n % 2, 2), F(n, 2), F(n, 4)]:
                q, table = c.couple(n, k, x)
                assert F(0) <= q <= 1 and sum(table.values()) == 1


def test_bad_coverage_and_incorrect_bounds_are_detected():
    cells = c.cover(13, 12)
    with pytest.raises(ValueError):
        c.validate(13, 12, cells[:-1])
    with pytest.raises(ValueError):
        c.validate(13, 12, cells[1:])
    with pytest.raises(ValueError):
        c.validate(13, 12, (replace(cells[0], bound=F(0)), *cells[1:]))
    for values in ((13, 11), (13, 0), (12, 13)):
        with pytest.raises(ValueError):
            c.cover(*values)
    with pytest.raises(ValueError):
        c.design(17)
    with pytest.raises(ValueError):
        c.cover(13, 12, alpha=0.05)
    with pytest.raises(TypeError):
        c.couple(13, 11, 3.5)


def test_frozen_procedure_only_changes_the_vote_threshold():
    def row(i, fast):
        t = {m: (120, 10, 80) for m in range(7)}
        if fast:
            t[1] = (10, 10, 10)
        return pilot.Block(i, tuple(t), t, dict.fromkeys(t, True))

    original = deadlines.plan(
        [row(i, True) for i in range(3)], minimal.Target((30, 30, 30), (0, 2)), (0, 2, 1)
    )
    other = c.robust(original)
    assert other.rule == original.rule and other.cost == original.cost
    assert original.design.k == 18 and other.design.k == 21
    data = [row(3 + i, i < 20).restrict(original.arms) for i in range(26)]
    assert original.confirm(data, {1: True}).level >= 1
    assert other.confirm(data, {1: True}).level == -1
    assert c.robust(other) == other
