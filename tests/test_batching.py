import copy

import pytest

from kernsight import batching as b


def trial(arms, before=5, after=1, compatible=True, change=21):
    counts = b.Batches(before, after)
    prefix = [100 * before] * change + [arms[0] * after] * 12
    saved = [[[m, v * counts.calls(m)] for m, v in arms.items()] for _ in range(b.HORIZON)]
    return b.analyze(counts, change, prefix, saved, compatible=compatible)


def test_restoring_measurement_only_is_never_a_code_candidate():
    t = trial({0: 200, 1: 198, 2: 100, 3: 98}, compatible=False)
    assert t["alarm"] == 22 and t["eligible"]
    assert t["methods"]["joint"]["retained"] == b.N
    assert t["methods"]["joint"]["strong_minimal"]
    assert not t["methods"]["code"]["confirmed"]
    assert t["methods"]["bundle"]["excess"] and t["methods"]["bundle"]["veto"]
    assert t["observed_ratio"] == 2
    assert t["assessment"]["code_at_old_number"]["hits"] == 0


def test_code_restoration_and_independent_guard():
    t = trial({0: 200, 2: 195, 3: 101, 1: 100}, before=3, after=9)
    assert t["methods"]["joint"]["retained"] == b.C
    assert t["assessment"]["cells"]["code"]["median_ratio"] == 0.5
    s = trial({0: 200, 2: 195, 3: 101, 1: 100}, before=3, after=9, compatible=False)
    assert s["methods"]["joint"]["confirmed"] == b.C
    assert s["methods"]["joint"]["retained"] == 0
    assert t["assessment"] == s["assessment"]


def test_both_changes_needed_and_joint_confirmation_budget():
    t = trial({0: 200, 1: 180, 2: 170, 3: 100}, before=6, after=11)
    assert t["methods"]["joint"]["retained"] == b.C | b.N
    assert t["methods"]["joint"]["executions"] == 64
    assert t["methods"]["joint"]["strong_minimal"]
    assert t["methods"]["bundle"]["retained"] == b.C | b.N
    assert t["assessment"]["code_at_old_number"]["hits"] == 20


def test_unchanged_count_has_no_measurement_action():
    t = trial({0: 200, 1: 125}, before=2, after=2)
    assert set(t["assessment"]["cells"]) == {"code"}
    for v in t["methods"].values():
        assert v["confirmed"] == 1 and v["executions"] == 32
    silent = trial({0: 115, 1: 86}, before=2, after=2)
    assert not silent["eligible"] and silent["assessment"]["cells"]["code"]["minimal"]
    assert not any(v["executions"] for v in silent["methods"].values())


def test_invalid_cases_guards_and_reservations():
    with pytest.raises(ValueError):
        b.Batches(0, 4)
    with pytest.raises(ValueError):
        b.Batches(1, 1).calls(2)
    with pytest.raises(ValueError):
        b.Batches(1, 1).observation(0, ((0, 36), (1, 0)))
    with pytest.raises(ValueError):
        b.Batches(1, 1).observation(0, ((0, 36), (0, 44)))
    assert not b.PerCall(200).timely((100,), (80,))
    assert b.PerCall(200).timely((200,), (150,))
    assert not b.PerCall(200).timely((300,), (151,))


def test_held_observations_cannot_rescue_or_rerank():
    s = b.Batches(1, 2)
    prefix = [100] * 20 + [400] * 12
    good = [[3, 100], [1, 200], [2, 200], [0, 400]]
    bad = [[3, 100], [1, 380], [2, 190], [0, 400]]
    x = b.analyze(s, 20, prefix, [good] * 16 + [bad] * 20, compatible=True)
    y = b.analyze(s, 20, prefix, [good] * 36, compatible=True)
    for k, decision in x["methods"].items():
        for col in ("retained", "confirmed", "executions", "nominee"):
            assert decision[col] == y["methods"][k][col]
    assert x["methods"]["joint"]["late"] and y["methods"]["joint"]["minimal"]
    drifting = copy.copy(prefix)
    drifting[16:18] = [130, 130]
    z = b.analyze(s, 20, drifting, [good] * 36, compatible=True)
    assert z["early"] and not z["methods"]["joint"]["nominee"]
