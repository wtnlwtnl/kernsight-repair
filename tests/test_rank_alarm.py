"""Small exact permutations, overlapping masks, tied values and vectorized agreement."""

from __future__ import annotations

from fractions import Fraction
from itertools import permutations
from math import factorial

import numpy as np
import pytest

from kernsight import monitor, rank_null
from kernsight import rank_alarm as ra
from scripts import rank_noise


def fired(items, patterns, warm):
    for i in range(warm + 1, len(items) + 1):
        for w, s in patterns:
            if i - w >= warm:
                limit = sorted(items[: i - w], reverse=True)[s]
                if min(items[i - w : i]) > limit:
                    return True
    return False


@pytest.mark.parametrize("windows", [(ra.A,), (ra.B,), (ra.A, ra.B), ((2, 0),), ((2, 0), (3, 1))])
@pytest.mark.parametrize("warm,horizon", [(2, 4), (3, 4), (3, 5)])
def test_exact(windows, warm, horizon):
    n = warm + horizon
    score = sum(fired(x, windows, warm) for x in permutations(range(n)))
    actual = rank_null.probability(windows, warm=warm, horizon=horizon)
    assert actual == Fraction(score, factorial(n))
    if windows == (ra.A, ra.B):
        assert actual <= ra.union_bound(warm=warm, horizon=horizon)


def test_joint():
    counts = [0] * 4
    # Index zero denotes the one earlier observation among the top five.
    for x, a, b, c, d in permutations(range(5)):
        left = min(a, b, c) > x
        right = min(b, c, d) > max(x, a)
        counts[int(left) + 2 * int(right)] += 1
    assert counts == [84, 24, 6, 6]
    exact = rank_null.probability((ra.A, ra.B))
    assert 4 * exact < 4 * ra.union_bound() < ra.LIMIT
    assert 4 * (ra.single_bound(ra.A) + ra.single_bound(ra.B)) > ra.LIMIT


def test_width():
    assert max(d for d in range(1, 20) if ra.design(d)[0] == (ra.A, ra.B)) == 4
    assert ra.design(5)[0] == ra.design(6)[0] == (ra.A,)
    assert ra.design(7)[0] == ra.design(8)[0] == (ra.B,)
    for d in [1, 2, 3, 4, 6, 8, 9, 17, 101, 500, 1000000]:
        assert 0 < ra.design(d)[1] <= ra.LIMIT
    for bad in [0, True, 0.3, -2, 10**18]:
        with pytest.raises(ValueError):
            ra.design(bad)


def test_no_peek_ties_and_channel():
    m = ra.Monitor([(3, 5)] * 16)
    assert not m.add((6, 5), (True, False))
    assert m.add((6, 5), (True, False)) == {"two"}
    assert m.add((6, 5), (False, True)) == {"rank_only"}
    # The rank belongs to channel 0 and the two high readings to channel 1.
    x = m.add((6, 5), (False, True))
    assert "rank" not in x and "rank_only" in x and "two" in x
    for _ in range(20):
        assert m.add((3, 5), (False, False)) == frozenset()
    with pytest.raises(ValueError):
        m.add((9, 9), (True, True))


def test_one_outlier():
    m = ra.Monitor([(10,)] * 15 + [(900,)])
    for _ in range(3):
        assert "rank" not in m.add((16,), (True,))
    assert m.add((16,), (True,)) == {"three", "two", "trim", "rank_only", "rank"}


def test_vectorized():
    rng = np.random.default_rng(800)
    # Include ties and a persistent injected second shift in one channel.
    for x in [rng.integers(1, 6, (18, 40, 4)).astype(float), rng.lognormal(size=(18, 40, 4))]:
        x[::2, 18:25, 2] *= 8
        x[:, :, 0] = x[:, :, 1:].sum(2)
        hits = rank_noise.signals(x)
        for i, job in enumerate(x):
            base = np.median(job[:16, 1:], axis=0)
            ratios = job / np.r_[base.sum(), base]
            noise = np.median(abs(ratios[:16] - np.median(ratios[:16], axis=0)), axis=0)
            gates = np.maximum([1.25, 1.5, 1.5, 1.5], 1 + 4 * 1.4826 * noise)
            chart = ra.Monitor(job[:16])
            assert np.array_equal(
                hits["two"][i], np.any(monitor.scores(ratios)["contract"] > 1, axis=1)
            )
            for t in range(24):
                got = chart.add(job[t + 16], (ratios[t + 16] / gates > 1).tolist())
                assert got == {key for key in ra.SIGNALS if hits[key][i, t]}


def test_errors():
    with pytest.raises(ValueError):
        ra.Monitor([(1,)] * 15)
    m = ra.Monitor([(1,)] * 16)
    for r, h in [((0,), (True,)), ((float("nan"),), (True,)), ((1,), (1,)), ((1, 2), (False,))]:
        with pytest.raises(ValueError):
            m.add(r, h)
    assert not m.times
