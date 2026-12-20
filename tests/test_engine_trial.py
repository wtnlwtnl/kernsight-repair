"""Cross-check the independent report oracle and live-to-log Polars state machine."""

from __future__ import annotations

import importlib
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pytest

from kernsight import engine_inputs as data


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("engine_trial")


def rows(inputs, task):
    cols = inputs.columns
    if task.startswith("J"):
        key = data.JOIN_KEYS[int(task[1:]) - 1]
        dimension = inputs.dimensions[key]
        lookup = dict(zip(dimension[key], dimension["lookup"], strict=True))
        joins = cols["id3" if key == "text" else key]
        for i, foreign in enumerate(joins):
            if task == "J3" or foreign in lookup:
                yield (i, cols["v1"][i], lookup.get(foreign, math.nan))
        return
    groups = defaultdict(list)
    keys = data.KEYS[data.TASKS.index(task)]
    for i in range(len(cols["rid"])):
        groups[tuple(cols[k][i] for k in keys)].append(i)
    for group, ids in groups.items():
        a, b, c = [cols[v][ids].tolist() for v in ("v1", "v2", "v3")]
        if task in ("G1", "G2"):
            yield (*group, sum(a))
        elif task == "G3":
            yield (*group, sum(a), statistics.mean(c))
        elif task == "G4":
            yield (*group, *(statistics.mean(v) for v in (a, b, c)))
        elif task == "G5":
            yield (*group, *(sum(v) for v in (a, b, c)))
        elif task == "G6":
            sd = math.nan if len(c) == 1 else statistics.stdev(c)
            yield (*group, statistics.median(c), sd)
        elif task == "G7":
            yield (*group, max(a) - min(b))
        elif task == "G8":
            for t in sorted(c)[-2:]:
                yield (*group, t)
        elif task == "G9":
            r2 = (
                math.nan if min(len(set(a)), len(set(b))) < 2 else statistics.correlation(a, b) ** 2
            )
            yield (*group, r2)
        elif task == "G10":
            yield (*group, sum(c), len(ids))
        else:
            raise AssertionError(task)


@pytest.mark.parametrize("seed", [*data.BOUNDARY, 10212])
def test_python_oracle(seed):
    inputs = data.generate(seed, 8192, data.TASKS)
    for task in data.TASKS:
        expected = data.answer(inputs, task)
        frame = np.asarray(list(rows(inputs, task)), float).reshape(-1, len(expected.columns))
        assert expected.check(expected.columns, frame[::-1]), (seed, task)
        assert not expected.check(expected.columns, np.vstack([frame, np.zeros(frame.shape[1])]))
        if len(frame):
            frame[0, 0] += 1
            assert not expected.check(expected.columns, frame)


class Fake:
    def __init__(self, old=False, veto=None):
        self.old = old
        self.veto = veto

    def block(self, keys, size, token, order, timed):
        d = len(keys)
        times, outcomes = [], []
        for m in order:
            base = (100, 20, 45) if d == 3 else (100, 20)
            values = [20 if self.old or m & (1 << i) else x for i, x in enumerate(base)]
            times.append(values if timed else [0] * d)
            outcomes.append([not (token == -2 and self.veto == m)] * d)
        return [token, list(order), times, outcomes]


def example(trial, group="primary", sham=False, veto=None):
    s = next(s for s in trial.cases() if s["group"] == group and s["sham"] == sham)
    doc = trial.episode(s, {"1.44.2": Fake(True), s["release"]: Fake(veto=veto)})
    return doc, trial.parse(doc, s)


def test_census(trial):
    specs = trial.cases()
    assert len(specs) == 924
    assert Counter((s["group"], s["sham"]) for s in specs) == {
        (k, sham): n // (5 if sham else 1)
        for k, n in [("primary", 455), ("pairs", 105), ("larger", 105), ("later", 105)]
        for sham in [True, False]
    }
    tickets = [ticket for s in specs for r in trial.tokens(s).values() for ticket in r]
    assert len(tickets) == len(set(tickets))


def test_adaptive_choice_and_matched_holdout(trial):
    doc, x = example(trial)
    assert x.t == doc["spec"]["change"] + 1
    assert x.rank == (0, 2, 1) and x.level > 1
    assert doc["result"]["cost"] == 73
    assert doc["result"]["bindings"] == [1, 1, 1, 1, 5, 5, 5, 5]
    assert len(x.decision) == 16 and len(x.held) == len(x.small) == 64
    assert {r.token for r in x.decision}.isdisjoint(r.token for r in x.held)
    for large, small in zip(x.held, x.small, strict=True):
        assert large.token == small.token
        assert large.restrict(x.fixed.arms) == small
    doc["result"]["bindings"][0] = 5
    with pytest.raises(ValueError, match="Reported bindings"):
        trial.parse(doc, doc["spec"])
    doc["log"][-1][2][1].reverse()
    with pytest.raises(ValueError, match="order"):
        trial.parse(doc, doc["spec"])


@pytest.mark.parametrize("veto,level", [(1, 0), (5, -1)])
def test_veto(trial, veto, level):
    doc, x = example(trial, veto=veto)
    assert x.level == level and x.invalid == 2 and x.small == []
    assert doc["result"]["timing"] > 1
    assert doc["result"]["bindings"] == [0] * 7 + [5 if level == 0 else 0]


def test_sham_and_pair(trial):
    silent, x = example(trial, sham=True)
    assert x.t is None and x.level == -1 and not x.decision and not x.small
    assert silent["result"]["cost"] == 0
    doc, y = example(trial, group="later")
    assert y.level > 1 and len(y.decision) == 19 and not y.small
    assert doc["result"]["cost"] == 44 and doc["result"]["bindings"] == [1] * 4
    doc["log"].pop()
    with pytest.raises(ValueError, match="Missing scheduled"):
        trial.parse(doc, doc["spec"])


def test_exhaustive_independent_assessment(trial):
    study = importlib.import_module("engine_study")
    doc, x = example(trial)
    record = study.evaluate(doc["spec"], doc, x)
    assert record["held"] == {"supported": 8}
    assert record["held_constant"] == 0
    assert record["held_level"] == record["subset"]["held_level"] == record["level"]
    summary = study.describe([record])
    assert summary["anchor"]["unneeded"] == 1
    assert summary["anchor"]["excess"] == 1
    assert summary["anchor"]["top"] == 0
    assert summary["anchor"]["required"] == 1
    assert summary["whole_job"]["excess"] == 2
    assert summary["whole_job"]["top"] == 1
    assert summary["gate_actual"] == 1
    assert summary["contrast"]["gain"] == 1
    assert study.paired([record])["nominal"]["complete"]["both"] == 1
    # Remove all support for the second edit on new requests only. The
    # decision stays put while the independent judgment changes.
    for row in x.held:
        row.elapsed[1] = (20, 20, 20)
    changed = study.evaluate(doc["spec"], doc, x)
    assert changed["level"] == record["level"]
    assert changed["held"]["smaller"] == 4
    assert changed["held_level"] < 0
    assert study.paired([changed])["nominal"]["complete"]["small_only"] == 1


def test_ineligible_and_veto_audit(trial):
    study = importlib.import_module("engine_study")
    for params in ({"sham": True}, {"veto": 1}, {"veto": 5}, {"group": "pairs"}):
        doc, x = example(trial, **params)
        row = study.evaluate(doc["spec"], doc, x)
        if params.get("sham"):
            assert study.describe([row])["silent"] == 1
        if "veto" in params:
            assert study.describe([row])["anchor"]["invalid_jobs"] == 1
        assert "subset" not in row
