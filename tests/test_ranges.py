from __future__ import annotations

from itertools import product
from math import comb
from random import Random

import pytest

from kernsight import grades, minimal, pilot
from kernsight import ranges as r
from kernsight.resources import EncodingTarget


def test_closed_form_matches_strict_gain_and_closed_ceiling():
    rng = Random(311090)
    for local in (False, True):
        caps = (150.5, 200.25, 10.0)
        target = minimal.Target(caps, (1, 0), local=local)
        geometry = r.Geometry.from_target(target)
        for _ in range(1800):
            before = (rng.randint(1, 250), rng.randint(1, 250), rng.randint(1, 50))
            after = (rng.randint(1, 180), rng.randint(1, 190), rng.randint(1, 20))
            h, f, b = geometry.score(before, after)
            assert (h >= 0) == target.timely(before, after) == (f < 0) == (b > 2000)
            for radius in [0, 1, 100, 500, 1000, 1999, 2000, rng.randrange(2001)]:
                total_ok = 15000 * sum(after) <= sum(caps) * (15000 - radius)
                local_ok = all(
                    15000 * x <= c * (15000 - radius) for x, c in zip(after, caps, strict=True)
                )
                hard = 10000 * sum(after) < (8000 - radius) * sum(before) and total_ok and local_ok
                easy = 10000 * sum(after) < (8000 + radius) * sum(before) and 15000 * sum(
                    after
                ) <= sum(caps) * (15000 + radius)
                assert (h >= 1 + radius) == hard
                assert (f >= 1 + radius) == (not easy)
            for g in (0, 1, 9999, max(0, b - 1), b):
                good = 10000 * sum(after) < (10000 - g) * sum(before) and sum(after) <= sum(caps)
                assert (b > g) == (
                    good and (not local or all(x <= c for x, c in zip(after, caps, strict=True)))
                )
    geom = r.Geometry(80.0)
    assert geom.score((100,), (80,)) == (-1, 1, 2000)
    assert geom.score((100,), (79,))[0] == 100
    assert geom.score((1000,), (80,))[0] == 1


def test_bytes_are_part_of_the_vote():
    target = EncodingTarget(750.5)
    geom = r.Geometry.from_target(target)
    ctrl = (1000, 100)
    for t, c in product((500, 700, 750, 751, 800, 1000), (10, 90, 95, 100, 104, 105, 106, 120)):
        m = (t, c)
        h, f, b = geom.score(ctrl, m)
        assert (h >= 0) == target.timely(ctrl, m) == (f < 0) == (b > 2000)
        for a in range(r.GAIN + 1):
            assert (h > a) == (
                t * 10000 < (8000 - a) * 1000
                and 15000 * t <= 750.5 * (15000 - a)
                and c * 10000 <= (10500 - a) * 100
            )
            assert (f > a) == (t * 10000 >= (8000 + a) * 1000 or 15000 * t > 750.5 * (15000 + a))


def test_two_disjoint_error_tails_are_attainable():
    # The very same pilot always selects the pair at a 20% reduction.
    geom = r.Geometry(150.0)
    types = [(25, 5, 0), (35, 15, 0)]
    values = [tuple(geom.score((100,), (100 - s,))[2] for s in row) for row in types]
    for mult in (1, 2, 3):
        k = r.threshold(13, mult)
        wrong = 0
        for i in range(14):
            a, b = r.free([values[0]] * i + [values[1]] * (13 - i), k)
            assert a <= 2000 <= b
            wrong += comb(13, i) * int(a < 1500 or b >= 2500)
        assert wrong == 2 * sum(comb(13, j) for j in range(k, 14))
        assert (wrong / 8192 > 0.05) == (mult == 1)
    assert r.threshold(13) == 10 and r.threshold(13, 2) == 11
    assert r.threshold(13, 2002) == 14
    assert r.free(values, 3) is None


def test_anchor_order_and_matched_witness_are_distinct():
    votes = [(-1, 999, 1499), (499, -1, 1999), (99, 1999, -1)]
    assert r.level(votes, 2) == 99
    assert r.level(votes, 2, matched=True) == -1
    margins = [(3100, 0, 3010), (5231, 3002, 19), (2890, 2988, 105)]
    assert r.free(margins, 2) == (2988, 3099)
    assert r.free(margins, 3) is None


def block(i, rng, mask, noise):
    keys = tuple(range(mask + 1))
    times = {}
    valid = {}
    for m in keys:
        t = 100 if not m else rng.randint(15, 89) if m == mask else rng.randint(62, 135)
        times[m] = (t, t)
        valid[m] = not m or rng.random() >= noise
    return pilot.Block(i, keys, times, valid)


@pytest.mark.parametrize("mask", [1, 3, 7])
def test_sparse_result_unaffected_by_adversarial_missing_entries(mask):
    gen = Random(71)
    target = minimal.Target((120, 130), (0, 1))
    geometry = r.Geometry.from_target(target)
    omitted = 0
    for j in range(115):
        sample = pilot.Nominee(mask, frozenset(), target, "separate", 0, (0, 1, 2), 3, {}, ())
        trial = r.Trial(sample, 30)
        n, k = trial.design.n, trial.design.k
        dense = [block(t, gen, mask, j % 3 * 0.015) for t in range(n)]
        completions = [[], []]
        for row in dense:
            need = trial.needed
            if need:
                trial.add(row.restrict(need))
            for mode, extra in enumerate(completions):
                alt = {**row.elapsed}
                ok = {**row.valid}
                for m in row.order:
                    if m and m not in need:
                        alt[m] = (10, 10) if (m == mask) == bool(mode) else (100, 100)
                        ok[m] = True
                extra.append(pilot.Block(row.token, row.order, alt, ok))
        result = trial.result()
        assert result.cost <= result.full_cost <= 80
        omitted += result.full_cost - result.cost
        for complete in [dense, *completions]:
            assert result.level == r.dense(geometry, mask, complete, k)
        if mask != 7:
            assert result.confirmed == grades.decide(sample, dense, 30).eligible
    assert omitted > 0


def test_invalid_is_not_a_negative_witness_and_no_pilot_reuse():
    m = 3
    t = minimal.Target((120, 120), (0, 1))
    g = r.Geometry.from_target(t)
    arms = tuple(range(4))
    costs = {0: (100, 100), 1: (100, 100), 2: (100, 100), 3: (31, 31)}
    valid = dict.fromkeys(arms, True)
    sample = pilot.Nominee(m, frozenset([4]), t, "separate", 12, (0, 1), 2, {}, ())
    trial = r.Trial(sample, 16)
    with pytest.raises(ValueError):
        trial.add(pilot.Block(4, arms, costs, valid))
    trial.add(pilot.Block(1, arms, costs, valid))
    with pytest.raises(ValueError):
        trial.add(pilot.Block(1, arms, costs, valid))
    valid[1] = False
    v, b = g.votes(pilot.Block(2, arms, costs, valid), m)
    assert min(v) == -1 and max(b) == 10000
    with pytest.raises(ValueError):
        trial.result()


def test_range_and_nomination_cannot_use_unseen_requests(monkeypatch):
    import importlib
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    study = importlib.import_module("range_study")

    def create(i, change):
        times = {0: (40, 40), 1: (40, 39), 2: (38, 40), 3: (10, 10)}
        valid = dict.fromkeys(times, True)
        if change:
            times[1] = (10, 10)
            times[3] = (40, 40)
        return pilot.Block(i, tuple(times), times, valid)

    target = minimal.Target((25, 25), (0, 1))
    pick = pilot.nominate([create(i, False) for i in range(3)], target, (0, 1), rule="separate")
    fresh = [create(i, False) for i in range(10, 26)]
    results = []
    for altered in (False, True):
        later = [create(i, altered) for i in range(33, 53)]
        results.append(study.evaluate(pick, fresh, 16, later, {m: True for m in range(4)}))
    a, b = results
    assert a["scope11"] == r.LAST and b["scope11"] == -1
    assert a["nominee"] == 3
    assert a["scope"] == r.LAST
    for key in study.compare(pick, fresh, 16):
        assert a[key] == b[key]
    assert study.changed([a], 501)["proper_pass"] == 0
    assert study.changed([b], 501)["attested_at_anchor"] == 0
