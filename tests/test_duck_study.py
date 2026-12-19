import importlib
import json
from pathlib import Path

import pytest

from kernsight import minimal, pilot


@pytest.fixture()
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("duck_study")


GOAL = minimal.Target((100, 100, 100), (0, 1), local=False)


def block(t, wins=116, first=115, fault=0):
    fast = (50, 50, 50)
    ns = {m: (100, 100, 100) for m in range(10)}
    if t < wins:
        ns[3] = fast
    if t < first:
        ns[1] = fast
    return pilot.Block(t, tuple(ns), ns, {m: m != fault or not m for m in ns})


def ref(study, **args):
    return study.Reference(
        [block(i, **args) for i in range(128)], [block(-i) for i in range(1, 5)], GOAL
    )


def test_strict_empirical_assessment(study):
    assess = study.assess
    a = ref(study)
    assert assess(3, a.at(90)) == ("minimal", 2001)
    assert assess(3, a.at(95))[0] == "late"
    assert assess(3, a.at(50))[0] == "excess"
    assert assess(3, ref(study, wins=122, first=121).at(95))[0] == "minimal"
    assert assess(3, ref(study, wins=64, first=60).at(50))[0] == "tie"
    assert assess(3, ref(study, wins=65, first=64).at(50))[0] == "miss_tie"
    assert assess(3, ref(study, fault=3).at(90))[0] == "invalid"
    assert assess(3, ref(study, fault=2).at(90))[0] == "unresolved"
    assert assess(3, ref(study, first=116).at(90))[0] == "excess"


def test_conclusions_on_synthetic_transition(study, monkeypatch):
    dt = study.dt

    class Synthetic:
        def __init__(self, version):
            self.old = version == dt.PREVIOUS

        def execute(self, keys, mask, token, timed):
            if self.old:
                times = (30, 30, 30)
            else:
                times = (30 if mask & 1 else 100, 30 if mask & 2 else 100, 30)
            return times, ((1,), (2,), (3,))

    db = {v: Synthetic(v) for v in dt.dr.ALL}
    monkeypatch.setattr(dt, "oracle", lambda *_: ((1,), (2,), (3,)))

    def stream(_):
        for s in dt.census():
            doc = json.loads(json.dumps(dt.episode(s, db)))
            yield s, doc, dt.parse(doc, s, True)

    monkeypatch.setattr(dt, "stream", stream)
    report, rows = study.study(None)
    assert report == json.loads(json.dumps(report, allow_nan=False))
    assert len(rows) == 70 * len(study.METHODS)
    assert report["primary"]["trace"]["previous90"] == 56
    assert report["primary"]["trace"]["patch90"] == 0
    assert report["primary"]["trace"]["covered2_90"] == 56
    assert report["control"]["trace"]["alarm"] == 0
    for name, r in report["primary"]["decisions"].items():
        assert r["selected_pair"] == 56
        if name.startswith("balanced"):
            assert r["kept"] == 0
        else:
            assert r["kept"] == r["held90"]["minimal"] == r["pairs95"] == 56
            assert r["entire_range"] == 56
            assert r["only_forward_patch"] == 56
    for x in report["operations"].values():
        assert x["n"] == 21 * 128
