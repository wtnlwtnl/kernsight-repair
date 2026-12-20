import json
import sqlite3
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("proj_trial")


@pytest.fixture
def guard(trial):
    def plans(items):
        roles = {
            v: {"plan": ["SEARCH " + k + " USING INDEX i" for k in labels] + ["SCAN view"]}
            for v, labels in zip(trial.rt.views.VIEWS, items, strict=True)
        }
        return {"bindings": {"0": roles}}

    return {
        "review": {
            trial.OLD: plans(["abcd", "abcde", "fghi", "abcdfghijklmn"]),
            trial.NEW: plans(["", "", "", ""]),
        }
    }


def test_rank_does_not_double_count(trial, guard):
    events, ranks = trial.rt.ordering(guard)
    assert list(map(len, events)) == [4, 1, 4, 5]
    assert ranks == (3, 0, 2, 1)
    guard["review"][trial.NEW]["bindings"]["15"] = {"arbitrary": "future response"}
    assert trial.rt.ordering(guard)[1] == ranks


def test_combine_views(trial):
    views = trial.rt.views

    def source(k):
        return "\n".join(f"CREATE VIEW {name} AS SELECT {k} AS x;" for name in views.VIEWS)

    cases = list(views.variants(source(0), source(1)))
    assert len(cases) == 16
    for key, group in cases:
        for j, x in enumerate(group):
            assert f"SELECT {key >> j & 1} AS" in x
    for b in (source(1) + "\nchanged", source(1) + source(1), source(0)):
        with pytest.raises(ValueError):
            list(views.variants(source(0), b))


def test_rows_preserve_types_names_duplicates(trial):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE d(x)")
    con.executemany("INSERT INTO d(x) VALUES(?)", [(None,), (1,), ("1",), (1.0,), (b"1",), (None,)])

    def code(fields="x", tail=""):
        return json.dumps(trial.rt.views.fingerprint(con.execute(f"SELECT {fields} FROM d {tail}")))

    assert code() == code(tail="ORDER BY rowid DESC")
    assert code("x AS y") != code()
    assert len({code(tail=f"WHERE rowid = {n}") for n in range(1, 7)}) == 5
    assert code(tail="WHERE rowid>1") != code()
    con.close()


def test_names_and_milliseconds(trial):
    names = (
        "crs",
        "operation",
        "FactoryWithTmpDatabase",
        "factory",
        "JSON_IMPORT",
        "wkt_parse",
        "io",
        "CApi",
    )
    data = {
        "testsuites": [
            {
                "name": s,
                "tests": 1,
                "time": "0.012s",
                "testsuite": [{"name": "alpha", "result": "COMPLETED", "status": "RUN"}],
            }
            for s in names
        ],
        "tests": len(names),
        "disabled": 0,
        "errors": 0,
        "failures": 0,
        "time": "0.097s",
    }
    rec, roster = trial.extract(data)
    rec.update(wall_ns=10**8, status=0)
    assert trial.stages(rec) == (12, 12, 24, 36, 12)
    assert trial.valid(rec, trial.signature(roster))
    assert not trial.valid(rec, trial.signature(roster[::-1]))
    assert not trial.valid({**rec, "status": 1}, trial.signature(roster))
    with pytest.raises(ValueError):
        trial.stages({**rec, "wall_ns": 96000000})
    data["tests"] = 5
    with pytest.raises(ValueError):
        trial.extract(data)
    for invalid in ("0.0025s", "-1s", "malformed", "NaNs"):
        with pytest.raises(ValueError):
            trial.duration(invalid)


def synthetic(trial, guard, kind, early=False):
    log = []

    def call(spec):
        phase, i, version, key = spec
        log.append(spec)
        if version != trial.NEW and not (early and phase == "monitor" and i >= 16):
            return (100,) * 5, True
        fixed = {"single": (8,), "pair": (8, 4), "none": (2, 2)}[kind]
        times = [(100 if k & key else 500 if j == 0 else 200) for j, k in enumerate(fixed)]
        return (*times, *([100] * (5 - len(times)))), True

    result = trial.run(call, guard)
    return log, result


@pytest.mark.parametrize("kind,needed", [("single", 8), ("pair", 12), ("none", 0)])
def test_no_assessment_selection(trial, guard, kind, needed):
    log, (series, t, _target, order, screen, plan, rows, held, other) = synthetic(
        trial, guard, kind
    )
    assert t == 24 and list(series.expected[0]) == [100] * 5
    assert len(screen) == 3 and set(screen[0].order) == {0, 1, 4, 8, 5, 9, 12}
    assert set(screen[0].order) == set(trial.pilot.family(order)) | {0}
    assert (plan.rule.default if plan else 0) == needed
    assert len(rows) == {"single": 26, "pair": 13, "none": 0}[kind]
    assert len(log) == 37 + (73 if needed else 21) + 320 + 40
    assert len({r.token for r in [*screen, *rows, *held]}) == 3 + len(rows) + 20
    assert all(sorted(r.order) == list(range(16)) for r in held)
    assert all(len(r) == 8 for r in other)
    if plan:
        assert plan.confirm(rows, dict.fromkeys(range(16), True)).level >= 1
    assert synthetic(trial, guard, kind, True)[1][1] == 17
    assert synthetic(trial, guard, kind)[0] == log


@pytest.mark.parametrize("kind", ["single", "pair", "none"])
def test_explicit_assessment(trial, guard, kind):
    study = import_module("proj_study")
    _, data = synthetic(trial, guard, kind)
    checks = dict.fromkeys(range(16), True)
    result = study.evaluate_decision(data, checks)
    comparison = study.alternatives(study.panels(data, checks))
    assert result["timely"]
    if kind == "none":
        assert comparison["omitted_at_anchor"] == [2]
        assert result["cost"] == 21 and "mask" not in result
    else:
        assert result["confirmation_nominee"]["all_hits"] == result["n"]
        assert result["assessment_nominee"]["over_limit"] == [0] * 5
        assert result["pipeline_supported"]
        assert result["methods"]["fixed"]["supported"] == (kind == "single")
        assert comparison["anchor"] == [result["mask"]]
        assert comparison["job"] == [8]
        early = study.evaluate_decision(synthetic(trial, guard, kind, True)[1], checks)
        assert not early["pipeline_supported"] and early["methods"]["boundary"]["supported"]
        checks[result["mask"]] = False
        assert not study.evaluate_decision(data, checks)["pipeline_supported"]
