from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from kernsight import rcaeval, shift
from kernsight.replay import monitor, propose
from kernsight.verification import Gate, Pair, check, choose
from kernsight.workload import (
    PREVIOUS,
    RELEASE,
    ExportService,
    Measurement,
    make_request,
    patch,
    rollback_edit,
)


def pair(a=100, b=70, valid=True):
    return Pair(a, b, valid, False)


def test_binomial_gate_and_fixed_size():
    e = check([pair()] * 9 + [pair(b=90)], 80)
    assert e.p == 11 / 1024 and e.wins == 9 and e.accepted
    assert not check([pair()] * 8 + [pair(b=80)] * 2, 80).accepted
    assert not check([pair()] * 10, 60).accepted
    assert not check([pair(b=80)] * 10, 90).accepted
    with pytest.raises(ValueError):
        check([pair()] * 9, 80)
    with pytest.raises(ValueError):
        Pair(0, 100, True, True)
    with pytest.raises(ValueError):
        Gate(gain=0.0)
    with pytest.raises(ValueError):
        choose("verified", [e] * 3)


def test_false_recovery_semantic_error_and_secondary_probe():
    burst = check([pair(a=50, b=50)] * 10, 60)
    assert burst.healthy and not burst.accepted and burst.reason == "unattributed_recovery"
    broken = check([pair(valid=False)] + [pair()] * 9, 90)
    assert broken.improvement and not broken.accepted
    good = check([pair()] * 10, 90)
    assert choose("health", [burst, good]) == 0
    assert choose("paired", [broken, good]) == 0
    assert choose("verified", [broken, good]) == 1
    assert choose("verified", [burst, broken]) is None
    assert choose("top1", [burst, good]) is None


def test_service_rollback_on_failure_exception_and_stale_state():
    service = ExportService()
    try:
        service.config = RELEASE

        def fails():
            raise RuntimeError("measurement failed")

        assert not service.guarded_commit(RELEASE, "catalog.key", lambda: False)
        assert service.config == RELEASE
        with pytest.raises(RuntimeError):
            service.guarded_commit(RELEASE, "catalog.key", fails)
        assert service.config == RELEASE
        with pytest.raises(RuntimeError):
            service.guarded_commit(PREVIOUS, "catalog.key", lambda: True)
        assert service.guarded_commit(RELEASE, "catalog.key", lambda: True)
        assert service.config == RELEASE - {"catalog.key"}
        assert "catalog.key" in patch(RELEASE, service.config)
        with pytest.raises(ValueError):
            rollback_edit(RELEASE, "untrusted-command")
    finally:
        service.close()


def test_real_equivalence_and_distinct_input_contracts():
    service = ExportService()
    try:
        for a in RELEASE:
            for edge in (False, True):
                req = make_request((a,), 314, edge=edge)
                same = service.measure(req, RELEASE)[1] == service.measure(req, PREVIOUS)[1]
                assert same == (not (edge and a in {"catalog.key", "render.space"}))
    finally:
        service.close()


def test_first_observed_change_only():
    fast = Measurement(100, 30, 30, 40, 100, 0, 0, 0)
    slow = replace(fast, elapsed=300, catalog=230, thread_cpu=300)
    first, ranks, limit = monitor([fast] * 20 + [slow] * 3)
    assert first == 21 and ranks[0] == "catalog" and limit == 150
    assert propose(ranks, RELEASE, PREVIOUS) == ["catalog.key", "catalog.top"]
    assert not propose(ranks, PREVIOUS, PREVIOUS)
    assert monitor([fast] * 20 + [slow] * 3 + [fast] * 10) == (first, ranks, limit)
    assert monitor([fast] * 36)[0] is None


def test_shift_invariance_and_calibration_family_isolation():
    rng = np.random.default_rng(7)
    raw = pd.DataFrame({"time": np.arange(301), "a_cpu": rng.random(301), "b_cpu": np.zeros(301)})
    clean = shift.scaled(rcaeval.transform(raw))
    raw.loc[220:, "a_cpu"] = 1e6
    changed = shift.scaled(rcaeval.transform(raw))
    np.testing.assert_allclose(clean.design[:44], changed.design[:44])
    for name in clean.baselines:
        np.testing.assert_allclose(clean.baselines[name][:44], changed.baselines[name][:44])
    folds = pd.DataFrame(
        {
            "system": ["a"] * 12 + ["b"] * 12,
            "dataset": ["a"] * 12 + ["b"] * 12,
            "family": [str(i // 2) for i in range(24)],
        }
    )
    train, cal = rcaeval.split_other(folds, "b")
    assert set(train.system) == set(cal.system) == {"a"}
    assert not set(train.family) & set(cal.family)


def test_futility_matches_fixed_acceptance_for_all_binary_paths():
    from itertools import product

    from kernsight.verification import required_wins, screen

    assert required_wins() == 9
    for path in product((pair(), pair(b=80)), repeat=10):
        early = screen(iter(path), 90)
        assert early.accepted == check(path, 90).accepted
        assert early.count == 10 or (
            not early.accepted and path[: early.count].count(pair(b=80)) == 2
        )
    sampled = []

    def source():
        for i in range(10):
            sampled.append(i)
            yield pair(valid=i < 2)

    assert screen(source(), 90).reason == "output_changed"
    assert len(sampled) == 3
    assert screen([pair(a=200, b=130)] * 10, 60).count == 5
    assert screen([], 90, Gate(samples=3)).count == 0
    with pytest.raises(ValueError):
        screen([pair()], 90)
