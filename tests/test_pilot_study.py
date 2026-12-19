import copy
import json
from pathlib import Path

import pandas as pd

from kernsight import pipelines as pl


def test_pipeline_decisions_blind_to_untouched_outcomes(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import linked_jobs as jobs
    import pilot_study as study

    spec = next(s for s in jobs.schedule() if s["before"] == 3 and s["rep"] != 4)

    def work(versions, counts, sensitive):
        a, b = versions
        return (10 if a.args[1] else 100, 10 if b.args[1] else 100), bool(sensitive and a.args[1])

    monkeypatch.setattr(pl, "execute", work)
    monkeypatch.setattr(pl, "request", lambda family, regime, seed, edge: edge)
    row = json.loads(json.dumps(jobs.measure_episode(spec)))
    table = pd.DataFrame(study.application(row, spec))
    assert len(table) == 5 and table["veto"].all() and table["selected_mask"].eq(3).all()
    assert not table.kept.any()
    copy_ = copy.deepcopy(row)
    for r in copy_["batches"][2]:
        r[-1] = [True, False, False, False]
    assert table.selected_mask.equals(pd.DataFrame(study.application(copy_, spec)).selected_mask)
    copy_["boundary"] = [True] * 4
    alt = pd.DataFrame(study.application(copy_, spec))
    assert alt.kept.all() and alt.invalid.all()
    study.summary(alt)


def test_mixed_release_covers_triples_only_in_the_wide_variant(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import mixed_releases as m
    import pilot_study as s

    def simulated(arm, counts, inputs):
        return tuple(c * v() for c, v in zip(counts, arm, strict=True)), []

    functions = {k: {"base": lambda: 1000, "optimized": lambda: 100} for k in m.KEYS}
    monkeypatch.setattr(m, "prepare", lambda *args: None)
    monkeypatch.setattr(m, "execute", simulated)
    monkeypatch.setattr(m, "compare", lambda *args: True)
    table = []
    for kind in ("double", "single", "triple", "forward"):
        spec = next(r for r in m.schedule() if r["kind"] == kind)
        data = json.loads(json.dumps(m.episode(spec, functions)))
        measures = pd.DataFrame(s.release(data, spec))
        assert len(measures) == 14
        local = measures.query("contract=='local'")
        chosen = local.set_index("policy")
        if kind == "triple":
            assert chosen.loc["wide", "exact"] and chosen.loc["wide", "strong_minimal"]
            assert not chosen.loc["split", "chosen"]
        if kind == "forward":
            assert not local.kept.any() and not local.alarm.any()
        if kind in ("double", "single"):
            assert local.exact.all() and local.strong_minimal.all()
        table.append(local)
        for row in data["trials"][-1]:
            row[3] = [True] + [False] * 7
        new = pd.DataFrame(s.release(data, spec))
        for k in ("selected_mask", "held_mask", "executions"):
            assert measures[k].equals(new[k])
    saved = pd.concat(table)
    totals = s.summary(saved)
    assert totals["split"]["n"] == 4 and totals["split"]["strong_minimal"] == 2
    assert s.paired(saved)["wide"]["minimal"] == [2, 0, 1, 1]
