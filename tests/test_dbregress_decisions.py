"""A veto precludes all retention labels, and absence is never a passing check."""

from itertools import product

import pytest

from scripts.dbregress_decisions import assess, classify


def test_intersection():
    choices = ["untested", "preserved", "inconclusive", "veto"]
    for q, t in product(choices, repeat=2):
        out = classify(q, t)
        assert (out == "veto") == ("veto" in (q, t))
        assert (out == "both") == (q == t == "preserved")
        assert (out == "no-checks") == (q == t == "untested")
    with pytest.raises(ValueError):
        classify("failed", "veto")


def test_preexisting_failure_is_inconclusive():
    q = {
        "tests": 3,
        "arms": {"1": {"status": {"pass": 2}, "veto": []}, "candidate": {"status": {"pass": 2}}},
    }
    assert assess(q, None, "1")["result"] == "inconclusive"
    q["arms"]["1"]["veto"].append(["extreme", "min"])
    assert assess(q, None, "1")["result"] == "veto"
    q["arms"]["candidate"]["status"]["pass"] = 3
    q["arms"]["1"] = {"status": {"pass": 3}, "veto": []}
    assert assess(q, None, "1")["result"] == "sql-only"


def test_no_query_does_not_hide_a_test_failure():
    q = {"tests": 0}
    suite = {
        "1": {
            "veto": True,
            "all_preserved": False,
            "tests": {"x": {"failed": ["a"]}},
            "comparisons": {"x": "new-failure"},
        }
    }
    result = assess(q, suite, "1")
    assert result["result"] == "veto"
    assert result["files"][0]["new_failures"] == ["a"]
