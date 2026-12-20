"""Exhaust all small label orders, partial answers, completions and decision trees."""

import itertools
import json
from functools import cache
from pathlib import Path

import pytest

from kernsight import questions as q
from kernsight.deadlines import Rule

ROOT = Path(__file__).resolve().parents[1]


def test_complete_enumeration():
    n = 4
    full = (1 << n) - 1
    rules = [Rule(n, 1), Rule(n, 3)]
    rules.extend(Rule(n, 3, ((a, 1),)) for a in range(full))
    rules.extend(
        Rule(n, 3, ((a, 1), (b, 2)))
        for a, b in itertools.permutations(range(full), 2)
        if a & b not in (a, b)
    )
    for rule in rules:
        votes = tuple(rule.lookup(mask) for mask in range(full + 1))

        @cache
        def depth(options, votes=votes):
            if len({votes[j] for j in options}) == 1:
                return 0
            depths = []
            for i in range(n):
                a = tuple(j for j in options if (1 << i) & j)
                b = tuple(j for j in options if not (1 << i) & j)
                if a and b:
                    depths.append(1 + max(depth(a), depth(b)))
            return min(depths)

        for states in itertools.product(range(3), repeat=n):
            p, w = (sum(1 << i for i, v in enumerate(states) if v == s) for s in (1, 2))
            route = q.compile_rule(rule, p, w)
            ids = tuple(x for x in range(full + 1) if x & p == p and not x & w)
            assert route[-1].absent == 0
            assert {r.action for r in route} == {votes[x] for x in ids}
            assert all(r.witness in ids and votes[r.witness] == r.action for r in route)
            for x in ids:
                assert next(r.action for r in route if not r.absent & x) == votes[x]
            target = sum(
                1 << i
                for i in range(n)
                if any(x ^ (1 << i) in ids and votes[x] != votes[x ^ (1 << i)] for x in ids)
            )
            assert q.essential(route) == target
            assert depth(ids) == target.bit_count()
            assert (len({votes[j] for j in ids}) - 1).bit_length() == len(route) - 1


def test_lab_receipt():
    data = json.loads((ROOT / "examples/lab/receipt.json").read_text())
    v = q.review(data)
    assert v["worst_individual_questions"] == 2
    assert v["worst_group_questions"] == 1
    assert v["relevant_pending"] == ["refunds", "returns"] and v["recommendation"] is None
    assert q.review(data, protect=["refunds"])["recommendation"] == ["order_index", "return_index"]
    assert q.review(data, waive=["refunds", "returns"])["recommendation"] == ["order_index"]
    assert q.review(data, waive=["returns"])["relevant_pending"] == ["refunds"]
    with pytest.raises(ValueError):
        q.review(data, waive=["returns"], protect=["returns"])
    with pytest.raises(ValueError):
        q.review(data, protect=["absent"])
    with pytest.raises(ValueError):
        q.review(data, waive=["tax", "tax"])
    with pytest.raises(TypeError):
        q.review(data, protect="tax")
    with pytest.raises(ValueError):
        q.review(data, radius_bp=True)
    data["level"] -= 1
    with pytest.raises(ValueError):
        q.review(data, waive=["returns"])


def test_beyond_report(monkeypatch):
    monkeypatch.setattr(
        q.experiment, "replay", lambda _: {"level": 1, "stages": ["p", "q"], "sites": []}
    )
    assert q.review({}, radius_bp=1)["status"] == "outside_complete_report"


def test_no_unchecked_label_assumptions():
    bad = Rule(3, 3, ((1, 1), (2, 1)))
    with pytest.raises(ValueError):
        q.compile_rule(bad)
    with pytest.raises(ValueError):
        q.compile_rule(Rule(2, 1), 1, 1)
    with pytest.raises(ValueError):
        q.compile_rule(Rule(2, 1), False, 0)


def test_many_pending_without_enumeration():
    n = 4000
    rule = Rule(n, 3, ((1, 1), (2, 2)))
    answer = q.compile_rule(rule)
    assert q.essential(answer).bit_count() == n
    assert q.compile_rule(rule, 4) == (q.Branch(0, 3, 4),)


def test_oracle_gate_scores_actions_not_just_identity(monkeypatch):
    import importlib

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    study = importlib.import_module("question_study")
    # Either singleton can pass the empty set. Legal alternatives count as successes.
    table = [{1, 2}, {1}, {2}, {3}]
    assert study.best(3, table)["loss"] == 1
    assert study.best(3, [{1, 2}, {3}, {2}, {3}])["loss"] == 0
    assert study.best(3, [{3}] * 4)["loss"] == 0
    assert study.best(3, [{1}, {1}, {1}, {1}])["loss"] == 2
    assert study.best(3, [{1}, {3}, {3}, {3}])["loss"] == 1
    assert study.best(1, [{1}] * 4)["loss"] == 0
    with pytest.raises(ValueError):
        study.best(1, [{1}] * 5)
