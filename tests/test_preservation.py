import pytest

from kernsight.preservation import summary


def test_only_passing_current_behaviour_can_be_lost():
    current = {
        "excluded": [],
        "tests": {
            "sympy/x.py::test_a": {"seed": 3, "base": "pass", "head": "error", "narrow": "pass"},
            "sympy/x.py::test_b": {"seed": 4, "base": "error", "head": "pass", "narrow": "error"},
            "sympy/x.py::test_c": {"seed": 5, "base": "pass", "head": "pass", "narrow": "timeout"},
        },
    }
    study = {"a": {"base": current, "head": {"excluded": [], "tests": {}}}}
    chosen = {"a": {"choice": "narrow"}}
    stats = summary(study, chosen, 3)
    assert stats["head"]["all"]["witnesses"] == 0
    v = stats["base"]["all"]
    assert v["tests"] == 3 and v["witnesses"] == 2
    assert v["full_loss"] == v["policy_loss"] == 1
    assert v["policy_only"] == v["full_only"] == 1
    with pytest.raises(ValueError):
        summary(study, chosen, 1)
    current["excluded"] = ["sympy/x.py::test_a"]
    with pytest.raises(ValueError):
        summary(study, chosen, 3)
