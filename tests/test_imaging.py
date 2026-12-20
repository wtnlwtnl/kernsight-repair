import copy
import json
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("imaging_trial")


def test_census(trial):
    cases = list(trial.cases())
    assert len(cases) == 360
    for i in range(0, len(cases), 2):
        a, b = cases[i : i + 2]
        assert a["mode"] == a["first"] != b["mode"]
        assert a["ops"] == sorted(a["ops"]) and a["ops"] == b["ops"]
        schedule = list(trial.schedule(a))
        assert schedule == list(trial.schedule(b))
        assert len({t for p, t, o, v in schedule}) == len(schedule)
        assert {t for p, t, o, v in schedule if p == "held"} == set(range(200, 300))
        assert (a["previous"] ^ a["installed"]) == (0 if a["group"] == "sham" else 7)
    assert Counter(s["group"] for s in cases) == {
        "mixed": 240,
        "forward": 40,
        "reversed": 40,
        "sham": 40,
    }
    assert len({tuple(s["ops"]) for s in cases}) == 20


class Fake:
    def block(self, ops, linked, t, order, v, timed):
        return [t, order, [[200 if timed else 0] * 3 for _ in order], [[0] * 3 for _ in order]]


@pytest.fixture
def sample(trial):
    s = next(trial.cases())
    return s, trial.measure_case(Fake(), s)


def test_post_monitor_contract(trial, sample):
    s, doc = sample
    data = trial.parse(s, doc)
    assert data[0].first("combined", "contract", 1) is None
    assert len(data[1]) == 29 and len(data[2]) == 100 and all(data[3].values())
    for label in ("decision", "check", "held"):
        entry = next(r[2] for r in doc["log"] if r[0] == label)
        entry[3][entry[1].index(3)][2] = 1
        entry[3][entry[1].index(5)][0] = 2
    a, b = (trial.parse(s, doc, k) for k in (0, 1))
    assert a[1][0].valid[3] is False and b[1][0].valid[3] is True
    assert not a[3][3] and b[3][3] and not b[3][5]
    assert sum(a[4].values()) == 6 and sum(b[4].values()) == 3
    assert a[5] == b[5] == [2, 0, 1]
    assert a[2][0].valid[5] is False
    with pytest.raises(ValueError):
        trial.parse(s, doc, 2)


@pytest.mark.parametrize(
    "damage", ["order", "time", "token", "controls", "error", "missing", "version", "link"]
)
def test_damage(sample, trial, damage):
    s, doc = sample
    d = copy.deepcopy(doc)
    t = d["log"][-1][2]
    if damage == "order":
        t[1].reverse()
    elif damage == "time":
        t[2][0][1] = 0
    elif damage == "token":
        t[0] = 0
    elif damage == "controls":
        t[3][t[1].index(0)][1] = 1
    elif damage == "error":
        t[3][1][1] = -1
    elif damage == "missing":
        d["log"].pop()
    elif damage == "version":
        d["log"][-1][1] = -1
    else:
        d["case"]["mode"] = "other"
    with pytest.raises(ValueError):
        trial.parse(s, d)


def test_cases_and_abi(trial):
    m = json.loads(trial.rt.MANIFEST.read_text())
    assert len(set(m["gso"])) == 6 and set(m["gso"]) < set(m["revisions"])
    a, b = [m["inputs"][v]["files"] for v in trial.rt.VERSIONS]
    for f in [
        "Imaging.h",
        "ImPlatform.h",
        "ImagingUtils.h",
        "ImagingSIMD.h",
        *(k + ".c" for k in trial.rt.DEPS),
    ]:
        assert a[f] == b[f]
    for name in trial.rt.TARGETS:
        assert a[name + ".c"] != b[name + ".c"]
    for k in trial.rt.EDGES:
        w, h, p = trial.rt.edge(k)
        assert len(p) == 4 * w * h and set(p[3::4]) == {255}
    with pytest.raises(ValueError):
        trial.rt.edge(1)


def test_analysis_support_and_range(trial, sample):
    study = import_module("imaging_study")
    s, doc = sample
    n = 0
    for phase, _, item in doc["log"]:
        if phase == "monitor":
            if n >= s["change"]:
                item[2][0] = [1000, 440, 200]
            n += 1
        if phase in ("decision", "held"):
            for j, key in enumerate(item[1]):
                item[2][j] = [200 if key & 1 else 1000, 200 if key & 2 else 440, 200]
    row = study.examine(s, trial.parse(s, doc))
    summary = study.summarize([row])
    normal = summary["regular"]
    assert normal["executions"] == 73
    assert normal["claims"]["constant"] == [0, 0]
    assert normal["claims"]["all"] == [1, 1] and normal["shape"]["min_force"] == {"1": 1}
    assert normal["policies"]["fixed"]["budget"]["boundary_only"] == 1
    assert study.supported(row, "boundary") and not study.supported(row, "fixed")
    assert row["possible"] and row["possible_anchor"] and row["possible_job"]
    last = doc["log"][-1][2]
    last[3][last[1].index(1)][0] = 1
    strict = study.examine(s, trial.parse(s, doc))
    unit = study.examine(s, trial.parse(s, doc, 1))
    assert not study.supported(strict, "boundary") and study.supported(unit, "boundary")
    assert row["regular"]["decision"]["mask"] == strict["regular"]["decision"]["mask"] == 3
