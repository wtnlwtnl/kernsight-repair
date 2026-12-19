import copy
import json
from pathlib import Path

import pytest

from kernsight import assessment as sc
from kernsight.minimal import Row, Target


def test_feasibility_checks_all_subsets_and_every_output():
    def draw(i):
        arms = {0: (100, 100), 1: (80, 70), 2: (99, 90), 3: (55, 55)}
        return Row(i, (2, 1, 0, 3), arms, {0: True, 1: i > 0, 2: True, 3: True})

    rows = [draw(i) for i in range(20)]
    target = Target((90, 100), (0, 1))
    ref = sc.evaluate(rows, target)
    assert ref[3].minimal and ref[3].unknown and not ref[3].support
    assert not ref[1].feasible and not ref[1].valid and ref[1].timely == 19
    assert sc.score(ref, 1, 1, 40)["invalid"]
    ref = sc.evaluate(rows[1:] + [draw(21)], target)
    assert ref[3].smaller == (1,) and ref[1].minimal and not ref[3].minimal
    assert sc.score(ref, 3, 3, 40)["overreach"]
    with pytest.raises(ValueError):
        sc.evaluate(rows[:19], target)


def test_held_sample_cannot_select_an_arm(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import compare_sets as s
    import mixed_releases as m

    def simulated(arm, counts, inputs):
        return tuple(c * v() for c, v in zip(counts, arm, strict=True)), []

    functions = {k: {"base": lambda: 1000, "optimized": lambda: 100} for k in m.KEYS}
    monkeypatch.setattr(m, "prepare", lambda *args: None)
    monkeypatch.setattr(m, "execute", simulated)
    monkeypatch.setattr(m, "compare", lambda *args: True)
    spec = next(s for s in m.schedule() if s["kind"] == "double")
    record = json.loads(json.dumps(m.episode(spec, functions)))
    results = list(s.results(record, spec))
    before = [
        d
        for d in results
        if d["policy"] == "joint" and d["contract"] == "local20" and d["monitor"] == "combined"
    ]
    assert len(before) == 1 and before[0]["minimal"] and before[0]["exact"]
    edited = copy.deepcopy(record)
    for row in edited["trials"][-1]:
        row[-1] = [True] + [False] * 7
    after = list(s.results(edited, spec))
    for x, y in zip(results, after, strict=True):
        for k in ("policy", "alarm", "chosen", "selected_mask", "held_mask", "executions"):
            assert x[k] == y[k]
        assert not y["feasible"] and not y["minimal"]
