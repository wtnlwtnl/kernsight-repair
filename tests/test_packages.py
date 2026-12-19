from dataclasses import asdict

import pytest

from kernsight.packages import accepted, rankings, select, threshold
from kernsight.verification import Pair


def test_profile_rank_uses_function_matched_inclusive_contrasts():
    old = [("big", "worker", 1.0, 21.0, 2), ("small", "run", 1.0, 2.0, 1)]
    new = [
        ("big", "worker", 6.0, 22.0, 2),
        ("small", "run", 1.0, 6.0, 1),
        ("other", "none", 2.0, 150.0, 1),
    ]
    order, ties = rankings({"big": 120, "small": 3, "zero": 0}, old, new)
    assert order["cumulative"] == ["small", "big", "zero"] and ties["cumulative"] == 1
    assert all(order[k][0] == "big" for k in ("hot", "self", "churn"))
    a, t = rankings({"c": 1, "b": 1}, [], [])
    assert a["cumulative"] == ["b", "c"] and t["hot"] == 2


def test_positive_prefix_and_fixed_threshold():
    with pytest.raises(ValueError):
        threshold([100] * 15)
    trail = [100] * 16 + [130, 100, 130, 160]
    r = threshold(trail)
    assert r.alarm == 19 and r.limit_ns == 150 and r.ratio == 1.25
    assert r == threshold(trail + [1] * 100)
    assert threshold(trail[:-1]).alarm is None
    assert threshold([60, 140] * 8 + [160, 160]).alarm is None


def test_release_chooses_one_verified_edit_or_abstains():
    success = {"trials": [{"pair": asdict(Pair(100, 55, True, False))}] * 10}
    failure = {"failure": {"kind": "AssertionError"}, "trials": []}
    assert accepted(success, 70) and not accepted(failure, 70)
    assert select({"head": success}, 70, False) == "head"
    assert select({"narrow": failure, "head": success}, 70, True) == "head"
    assert select({"narrow": success}, 70, True) == "narrow"
    assert select({"narrow": success, "head": success}, 40, True) is None
    with pytest.raises(ValueError):
        select({"head": success}, 70, True)
