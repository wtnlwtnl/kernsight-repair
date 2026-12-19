import dataclasses

import pytest

from kernsight.jobs import Comparison, Job, Observation, assess, detect, fallback


def test_volume_normalization_and_causal_order():
    hist = [Observation((1_000, 100, 80), (1, 1, 1))] * 16
    loaded = Observation((3_000, 100, 80), (3, 1, 1))
    degraded = Observation((3_000, 1_300, 80), (3, 1, 1))
    assert detect(hist + [loaded] * 5) is None
    alarm = detect(hist + [degraded] * 2)
    assert alarm.index == 17 and alarm.order["projection"][0] == 1
    assert alarm.order["time"][0] == alarm.order["excess"][0] == 0
    assert detect(hist + [degraded] * 2 + [loaded] * 25) == alarm
    assert alarm.limits == (4500, 150, 120)


def test_phase_contract_and_composite_fallback():
    case = Comparison((120, 90, 10), (40, 90, 10), True, False)
    assessment = assess([case] * 10, (65, 75, 30))
    assert assessment.total.accepted and not assessment.accepted
    assert fallback((0, 1, 2), assessment) == (0, 1)
    assert fallback(
        (0, 1, 2), assess([dataclasses.replace(case, same_result=False)] * 10, (65, 75, 30))
    ) == (1,)
    assert fallback(
        (0, 1, 2), assess([dataclasses.replace(case, edited=case.control)] * 10, (65, 75, 30))
    ) == (1,)


def test_dispatch_rollback_on_failure_or_exception():
    old = (str, int)
    current = (float, bool)
    job = Job(current)
    new = job.restore(old, [0])
    assert new == (str, bool)
    assert not job.commit(current, new, lambda: False)
    assert job.live is current

    def audit():
        assert job.live is new
        raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError):
        job.commit(current, new, audit)
    assert job.live is current
    assert job.commit(current, new, lambda: True)
    assert job.live is new
    with pytest.raises(RuntimeError):
        job.commit(current, old, lambda: True)
    with pytest.raises(ValueError):
        job.restore(old, [2])
