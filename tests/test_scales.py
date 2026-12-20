from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from kernsight import component_rules as rules
from kernsight import monitor, pilot
from kernsight.scales import Scale


def block(token, a=(100, 100), control=(105, 105)):
    return rules.Row(token, {0: control, 1: a})


def test_strict_threshold_in_matching_denominators():
    s = Scale(20)
    limits = (110, 110)
    check = [block(0), block(1, control=(106, 105)), block(2, None)]
    table = s.votes(check, limits, 1)
    assert not table.valid
    assert table.hard == (-1, 3, -1)
    assert table.nonmiss == (-1, 3, 3)
    assert s.votes([block(3, (111, 109), (200, 200))], limits, 1).hard == (2,)
    assert s.votes([block(4, (111, 110), (200, 200))], limits, 1).hard == (-1,)
    assert s.votes([block(5, (110, 110), (200, 200))], limits, 1).hard == (3,)


def test_observed_alarms_use_same_channel_and_no_backdating():
    timings = np.array(
        [(100, 100)] * 16 + [(112, 75), (75, 112), (75, 113), (130, 130), (131, 131)]
    )
    base = np.full(timings.shape, 100)
    chart = monitor.Stream(timings, base, {})
    assert Scale(20).first(chart) == 18
    assert Scale(4).first(chart) == 20
    chart.times[19:] = 6000
    assert Scale(20).first(chart) == 18
    chart.times[16:] = (105, 105)
    assert Scale(20).first(chart) is None


@pytest.mark.parametrize("seed", range(4))
def test_ordinary_scale_agrees_on_noisy_channels(seed):
    rng = np.random.default_rng(seed)
    for _ in range(30):
        table = rng.lognormal(0.1, 0.22, size=(40, 4))
        table[31:37] *= 2
        expected = np.ones_like(table)
        values = np.column_stack((table.mean(axis=1), table))
        st = monitor.Stream(table, expected, monitor.scores(values))
        assert Scale(4).first(st) == st.first("combined", "contract", 1)


def test_equal_primary_policy_all_subset_sizes_and_distinct_samples():
    for n in (1, 2, 3):
        values = {i: (201, 201) for i in range(1 << n)}
        values[(1 << n) - 1] = (100, 100)
        screen = [rules.Row(j, values) for j in range(3)]
        rank = tuple(reversed(range(n)))
        old = rules.plan(screen, (150, 150), rank)
        scaled = Scale(4).propose(screen, (100, 100), rank, width=n)
        assert scaled.policy == old.policy
        assert scaled.horizon == old.horizon
        assert scaled.cost == old.cost <= 80
        guard = dict.fromkeys(pilot.subsets(scaled.policy.default), True)
        fresh = [rules.Row(j + 3, values) for j in range(scaled.horizon.n)]
        assert all(scaled.confirm(fresh, guard).values())
        with pytest.raises(ValueError, match="horizon"):
            scaled.confirm(fresh[:-1], guard)
        with pytest.raises(ValueError, match="Pilot"):
            scaled.confirm(screen[:1] + fresh[1:], guard)
        with pytest.raises(ValueError, match="reused"):
            scaled.assess(fresh, guard, used={3})
        with pytest.raises(FrozenInstanceError):
            scaled.scale = Scale(20)


def test_no_triple_on_the_routine_family():
    data = dict.fromkeys(range(8), (200, 200, 200))
    data[7] = (100, 100, 100)
    inputs = [rules.Row(k, data) for k in range(3)]
    assert Scale(4).propose(inputs, (100,) * 3, [1, 0, 2], width=2) is None
    assert Scale(4).propose(inputs, (100,) * 3, [1, 0, 2], width=3).policy.default == 7
    for bad in [0, 4.0, False, 100]:
        with pytest.raises(ValueError):
            Scale(bad)


def test_tighter_ceiling_and_smaller_saving_are_different_changes():
    rank = [0]
    base = (100, 100)
    a = [block(i, (120, 100), (200, 200)) for i in range(3)]
    b = [block(i, (102, 103), (112, 109)) for i in range(3)]
    assert Scale(4).propose(a, base, rank, width=1) is not None
    assert Scale(20).propose(a, base, rank, width=1) is None
    assert Scale(4).propose(b, base, rank, width=1) is None
    assert Scale(20).propose(b, base, rank, width=1) is not None
