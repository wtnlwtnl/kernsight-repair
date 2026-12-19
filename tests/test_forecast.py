import pytest

from kernsight import forecast as fc
from kernsight import grades, mixed
from kernsight.jobs import Observation, detect
from kernsight.minimal import Target
from kernsight.pilot import Block

RANK = (2, 0, 1)


def snapshot(cost=(17, 3, 40), other=None, warm=(10, 10, 10)):
    return fc.Snapshot((cost, other or cost), (warm, warm))


def test_substitute_obeys_the_declared_contract_without_counting_a_trial():
    shot = snapshot()
    assert shot.direct("first", RANK, True) == 4
    assert shot.direct("threshold", RANK, True) == 5
    assert shot.direct("substitute", RANK, True) == 5
    assert shot.direct("substitute", RANK, False) == 4
    assert shot.direct("hybrid", RANK, False) == 4
    assert shot.direct("substitute", RANK, True) == 5


def test_insufficient_savings_and_changing_slot_last_two():
    assert snapshot((10, 10, 10)).direct("substitute", RANK, False) == 0
    assert snapshot(other=(17, 3, 14)).direct("threshold", RANK, True) == 1
    assert snapshot(other=(10, 12, 14)).direct("threshold", RANK, True) == 4
    assert snapshot(other=(10, 12, 14)).direct("substitute", RANK, True) == 0
    # Saving exactly twenty percent on either request fails.
    assert snapshot(cost=(10, 10, 20), other=(10, 10, 17.5)).direct("hybrid", RANK, False) == 0


def test_forecast_uses_call_counts_and_agrees_with_historical_rule():
    baseline = Observation((4, 8, 12), (1, 1, 1))
    x = Observation((8, 24, 48), (1, 3, 2))
    y = Observation((16, 8, 22), (2, 1, 1))
    trace = [baseline] * 16 + [x, y]
    alarm = detect(trace, monitor_components=True)
    snap = fc.Snapshot((x.durations, y.durations), ((4, 24, 24), (8, 8, 12)))
    assert alarm is not None
    assert (
        snap.direct("threshold", alarm.order["projection"], True)
        == (mixed.plan("threshold", alarm, trace))
        == 5
    )


def test_a_forecast_is_not_a_confirmation():
    goal = Target((15, 15, 15), RANK[:2])
    pick = fc.direct_choice(5, goal, RANK)
    assert not pick.tokens and not pick.counts and not pick.executions
    assert grades.Trial(pick, 30).design == grades.Design(18, 13)
    cost = {i: (17, 3, 40) for i in (0, 1, 4, 5)}
    rows = [Block(j, tuple(cost), cost, dict.fromkeys(cost, True)) for j in range(18)]
    result = grades.decide(pick, rows, 30)
    assert not result.eligible and not result.claim and result.blocks == 6
    single = fc.direct_choice(4, goal, RANK)
    assert grades.Trial(single, 30).design == grades.Design(30, 20)
    with pytest.raises(ValueError):
        fc.direct_choice(7, goal, RANK)


@pytest.mark.parametrize("cost", [(0, 2, 3), (float("inf"), 1, 2), (14, 21), (-1, 2, 3)])
def test_malformed_snapshot(cost):
    with pytest.raises(ValueError):
        snapshot(cost)


def test_refuse_ambiguous_ranking_or_policy():
    with pytest.raises(ValueError):
        snapshot().direct("threshold", (0, 1, 0), True)
    with pytest.raises(ValueError):
        snapshot().direct("oracle", RANK, True)
