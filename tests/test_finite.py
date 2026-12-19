import itertools
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from kernsight import finite, pilot


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import workload_trial

    return workload_trial


def test_all_pilot_triples_against_public_interface():
    family = pilot.family((0, 1, 2))

    class Target:
        limits = (50, 50, 50)

        def timely(self, control, arm):
            return arm[0] <= 50 and 5 * arm[0] < 4 * control[0]

    target = Target()
    values = (0, 3, 9, 18, 24, 36, 42, 60, 63)

    def sample(i, v):
        elapsed = {0: 100}
        for j, k in enumerate(family):
            elapsed[k] = 40 if v & (1 << j) else 90
        return pilot.Block(
            i, tuple(elapsed), {k: (t,) for k, t in elapsed.items()}, dict.fromkeys(elapsed, True)
        )

    stats = finite.selection(tuple(sorted(Counter(values).items())), 3)
    for rule in finite.RULES:
        actual = Counter()
        for combo in itertools.product(values, repeat=3):
            rows = [sample(i, v) for i, v in enumerate(combo)]
            s = pilot.nominate(rows, target, (0, 1, 2), rule=rule)
            actual[(0, *family).index(s.mask)] += 1
        assert stats[rule] == [actual[i] for i in range(7)]


def test_all_confirmation_paths_cost_and_joint_distribution():
    dist = [0] * 8
    dist[0] = dist[3] = 1
    count = cost = 0
    for series in itertools.product((0, 3), repeat=13):
        failures = 0
        for z in series:
            cost += 1
            failures += z == 3
            if failures == 4:
                break
        count += failures < 4
    assert count == 378
    assert finite.propagate(tuple(dist)) == finite.Law(count, cost)
    assert finite.propagate((1, 1)) == finite.Law(count, cost)
    assert finite.propagate((0, 2)).cost == 4 * 2**13
    assert finite.propagate((2, 0)).cost == 13 * 2**13
    separate = (1, 1, 1, 0, 0, 0, 0, 0)
    assert finite.propagate(separate).accepts == sum(
        math.comb(13, i) * math.comb(13 - i, j) for i in range(4) for j in range(4)
    )
    with pytest.raises(ValueError):
        finite.propagate((-1, 4))


def test_integrated_cost_and_prevalence():
    always = finite.expectation((4, 4), 2)
    assert [z[0] for z in always] == [2**16] * 3
    assert [z[5] for z in always] == [64 * 2**16, 38 * 2**16, 64 * 2**16]
    assert finite.expectation((0, 0), 2)[0] == (0, 0, 0, 2**16, 0, 12 * 2**16)
    # A and B never win a majority. The pair always wins but has no joint support.
    joint, direct, separate = finite.expectation((5, 6), 2)
    assert joint[0] == direct[0] == separate[0] == 0
    assert direct[2] == joint[2] == 378 * 8
    assert joint[4] == 378 * 8
    assert 0 < finite.expectation((4, 5, 6), 2)[0][0] < finite.expectation((4, 5, 6), 2)[1][0]
    with pytest.raises(ValueError):
        finite.expectation((32,), 2)


def test_all_faces_and_rank_ties(study):
    configs = list(itertools.product((0, 1), repeat=3))
    cols = ["f", "g", "h"]
    _, cubes = study.db.faces(cols, configs, set())
    assert [len(t) for t in cubes.values()] == [12, 6, 1]
    assert cubes[3] == [[0, 4, 2, 6, 1, 5, 3, 7]]
    keys, smaller = study.db.faces(cols, configs, {"g"})
    assert keys == ["f", "h"] and len(smaller[2]) == 2 and 3 not in smaller
    arr = study.oriented(np.array(cubes[3]))
    for i, q in enumerate(arr):
        assert all(q[j] == cubes[3][0][i ^ j] for j in range(8))
    ranks, limits = study.db.thresholds(
        [["100", "100"], ["80", "75"], ["79.99999999999", "76"], ["100", "50"]]
    )
    bits = study.bitsets(np.array([[0, 1, 2, 3]]), ranks, limits, 20, True)
    assert bits.tolist() == [[0, 2, 1, 2]]
    assert study.ballots(bits, 2, 2, False) == {(2, 5): 1}
    assert study.ballots(bits, 2, 2, True) == {(1, 6): 1}


def test_exact_census_against_enumerating_subsets(study):
    rng = np.random.default_rng(4006)
    for d in range(2, 8):
        k = 1 << d
        n = 9
        data = rng.integers(0, 1 << n, size=(90, k), dtype=np.uint16)
        data[:, 0] = 0
        x, _ = study.census(data, d, n)
        minimal = one = joint = weak = 0
        for values in data.tolist():
            targets = [m for m, v in enumerate(values) if 2 * v.bit_count() > n]
            trial = [m for m in targets if not any(u != m and (u & m) == u for u in targets)]
            pairs = [m for m in trial if m.bit_count() == 2]
            minimal += len(pairs)
            for m in pairs:
                u, v = [k for k in pilot.subsets(m) if k != m]
                joint += 2 * (values[m] & ~(values[u] | values[v])).bit_count() > n
            if k - 1 in targets and not any(m.bit_count() == d - 1 for m in targets):
                one += 1
                weak += k - 1 not in trial
        assert x["minimal_pairs"] == minimal and x["joint_pairs"] == joint
        assert x["one_deletion"] == one and x["excess"] == weak
    empty = study.census(np.zeros((0, 4), dtype=np.uint16), 2, 11)[0]
    assert all(v == 0 for v in empty.values())
