from __future__ import annotations

import importlib
import io
from pathlib import Path

import pytest

from kernsight import four_edits, pilot
from kernsight.minimal import Target


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("path_study")


ORDER = (1, 5, 3, 4)
ARMS = (0, *pilot.family(ORDER, 4))
GUARD = dict.fromkeys(ARMS, True)
TARGET = Target((15,) * 6, (1, 5), local=False)


def block(t, good, invalid=()):
    return pilot.Block(
        t,
        ARMS,
        {m: (10 if m in good else 100,) * 6 for m in ARMS},
        {m: m not in invalid for m in ARMS},
    )


@pytest.mark.parametrize("size,cost", [(1, 71), (2, 79), (3, 79), (4, 80)])
def test_larger_actions_with_fixed_budget(study, size, cost):
    m = sum(1 << j for j in ORDER[:size])
    rows = [block(t, [m]) for t in range(29)]
    method = four_edits.restore if size == 4 else four_edits.screen
    r = method(rows, ORDER, TARGET, GUARD)
    assert r.retained == m and r.cost == cost and r.level >= 501
    assert not method(rows, ORDER, TARGET, {**GUARD, m: False}).retained
    rows[1] = block(1, [m], [m])
    assert not method(rows, ORDER, TARGET, GUARD).retained
    with pytest.raises(ValueError):
        method(rows[:28], ORDER, TARGET, GUARD)


def test_hidden_minima_and_tie(study):
    big, small = ARMS[-1], 1 << ORDER[0]
    rows = [block(t, [big, small]) for t in range(64)]
    a = study.classify(rows, TARGET, GUARD)
    assert a[big].hidden and a[big].excess and a[big].supported < 0
    assert a[small].supported >= 0 and study.profile(a)["meets_size"] == 1
    rows = [block(t, [big, small] if t % 2 else [big]) for t in range(64)]
    b = study.classify(rows, TARGET, GUARD)
    assert b[big].meets and not b[big].excess and b[big].supported < 0
    rows = [block(t, [big], [small]) for t in range(64)]
    c = study.classify(rows, TARGET, GUARD)
    assert c[big].supported < 0 and not c[small].correct
    with pytest.raises(ValueError):
        study.classify([r.restrict((0, big)) for r in rows], TARGET, GUARD)


def test_replay_with_early_and_marked_versions(study, monkeypatch):
    class Request:
        def __init__(self, store, t, hot=False):
            pass

        def read(self, mask):
            return ((10 if mask & 2 else 110,) + (10,) * 5, True)

        def plans(self, mask):
            return [mask & 2] + [0] * 5, 20

    class Fake:
        def db(self, mask):
            return mask

    pt = study.pt
    monkeypatch.setattr(pt.db, "Request", Request)
    monkeypatch.setattr(pt, "COUNT", 4)
    inputs = []
    for i in range(4):
        s = {
            "index": i,
            "old": ARMS[-1],
            "current": 0 if i < 2 else ARMS[-1],
            "edit": sorted(ORDER),
            "hot": bool(i % 2),
            "sham": i >= 2,
            "change": 22,
        }
        doc = pt.episode(Fake(), s)
        # Only one of the two changed episodes has an early false timing alarm.
        if i == 0:
            doc["trace"][16][0][0] = doc["trace"][17][0][0] = 180
        inputs.append((s, doc, 10.0, GUARD, pt.replay(s, doc)))
    file = io.StringIO()
    stats = study.analyze(inputs, file)
    assert len(file.getvalue().splitlines()) == 1 + len(study.METHODS) * 4
    summary = stats["groups"]["standard"]
    assert summary["reference"]["short_range"] == 1
    assert summary["decisions"]["live"]["supported"] == 1
    assert summary["decisions"]["time"]["early"] == 1
    assert summary["paired"]["time"]["aligned"] == 1
    assert summary["paired"]["marked"]["both"] == 1
    assert stats["groups"]["sham_hot"]["decisions"]["aligned"]["missed"] == 1
