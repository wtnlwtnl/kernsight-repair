from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

from kernsight import fixture_names as patch


@pytest.fixture
def analyze(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("fixture_study")


def specimen():
    return f"""def {patch.SYMBOL}(obj, setup_name, teardown_name, scope, pass_self):
    {patch.MARK}
    def fixture(self, request):
        yield
    return fixture
"""


def test_edit_is_inert_and_local():
    before = specimen() + "\nraise AssertionError('read, never execute')\n"
    edited = patch.propose(before.encode()).decode()
    assert edited.replace(patch.PATCH, patch.MARK) == before
    func = ast.parse(edited).body[0]
    kws = func.body[0].decorator_list[0].keywords
    assert [x.arg for x in kws] == ["scope", "autouse", "name"]
    with pytest.raises(ValueError):
        patch.propose(edited.encode())
    assert b"\r\n" in patch.propose(specimen().replace("\n", "\r\n").encode())


@pytest.mark.parametrize(
    "value",
    [
        specimen() * 2,
        specimen().replace("pass_self", "other"),
        specimen().replace(patch.MARK, "@pytest.fixture()"),
        "",
    ],
)
def test_no_ambiguous_edits(value):
    with pytest.raises(ValueError):
        patch.propose(value.encode())


def test_reject_partial_or_ambiguous_tests(analyze):
    record = {
        "exit": 1,
        "collection_errors": 0,
        "collected": ["a", "b", "c", "c", "d"],
        "reports": {
            "a": analyze.SUCCESS,
            "b": analyze.SUCCESS[:2],
            "c": analyze.SUCCESS,
            "d": [["setup", "passed"], ["call", "passed"], ["teardown", "failed"]],
        },
    }
    assert analyze.passing(record) == {"a"}
    assert not analyze.passing(dict(record, collection_errors=1))
    assert not analyze.passing({"failure": "timeout"})
    assert not analyze.stable_interface("testing/test_nodes.py::test_ischildnode[foo-,False]")
    assert analyze.stable_interface("testing/test_nodes.py::test_ischildnode_other")
    assert analyze.stable_interface(
        "testing/python/fixtures.py::TestFixtureManagerParseFactories::test_parsefactories_conftest"
    )


def cube(succeeds):
    return [
        (
            1000,
            j,
            {
                k: {
                    "exit": 0,
                    "n": 3000,
                    "order": "x",
                    "ns": 40 if k in succeeds else 100,
                    "ran": 0,
                    "collection_errors": 0,
                }
                for k in range(8)
            },
        )
        for j in range(49)
    ]


def test_cube_keeps_pilot_fresh_and_checks_outputs(analyze):
    for mask in range(1, 7):
        cases = cube({mask})
        choice = analyze.choose(cases[:29], 80)
        assert choice["eligible"] == mask and choice["full_cost"] == 73
        cases[3][2][7] = {"failure": "timeout"}
        assert analyze.choose(cases[:29], 80) == choice
        cases[3][2][mask]["order"] = "different"
        assert not analyze.choose(cases[:29], 80)["eligible"]


def test_confirm_only_required_rows_and_smaller_arms(analyze):
    obs = cube({3})
    gate = {str(k): {"checked": True} for k in range(8)}
    gate["3"]["checked"] = False
    a = analyze.assess(obs, 80, gate)
    assert a["decision"]["eligible"] == 3
    assert a["retained"]["checked"] == 0
    assert a["assessment"]["3"]["minimal_attains"]
    obs[28][2][0] = {"failure": "timeout"}
    for n, t, arms in obs[29:]:
        arms[3] = {"failure": "timeout"}
    b = analyze.assess(obs, 80, gate)
    assert a["decision"] == b["decision"]
    assert not b["assessment"]["3"]["minimal_attains"]
    obs[4][2][1] = {"failure": "timeout"}
    assert analyze.choose(obs[:29], 80) == {"unavailable": True, "eligible": 0}


def test_source_registry_preserves_probe_events(analyze):
    doc = {
        "exit": 0,
        "events": ["open", "test", "close"],
        "collected": ["test_x"],
        "names": [["name"]],
    }
    views = analyze.ft.PROBES
    table = {("early", r, k): doc for k in views for r in analyze.fi.CASES["early"]}
    table["early", "focus", "class"] = dict(doc, events=["test"])
    table["early", "local", "names"] = dict(doc, names=[["another"]])
    probes = analyze.probes(table, "early")
    assert probes["focus"]["silent_events"] == ["class"]
    assert probes["local"]["differences"] == []
    assert not probes["local"]["identical_names"]
