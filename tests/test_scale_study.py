import importlib
from pathlib import Path

import pytest


@pytest.fixture
def scale(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("scale_study")


def sample(a, b):
    def stage(t):
        return {"status": "ok", "time": t, "rows": 1, "digest": "unchanged"}

    return {"valid": True, "primary": stage(a), "control": stage(b)}


def observations(installed):
    before = sample(100, 100)
    after = sample(*installed)
    triple = {"base": before, "candidate": after, "1": before}
    return {
        "preflight": {0: triple},
        "reference": {i: {"base": before} for i in range(23)},
        "monitor": {i: {"candidate": after, "base": before} for i in range(12)},
        "pilot": {i: triple for i in range(3)},
        "confirm": {i: triple for i in range(26)},
        "assess": {i: triple for i in range(20)},
    }


def test_small_reversal_separates_detection_and_target_and_counts_controls(scale):
    phases = observations((114, 100))
    r = scale.source_record("language", "a", "demo", 1, 23, phases)
    assert all(t["status"] == "silent" for t in r["unchanged"].values())
    assert r["grid"]["25/5"]["status"] == "silent"
    assert r["grid"]["5/25"]["at"] == 24
    assert r["grid"]["5/25"]["choice"] == 0
    assert r["grid"]["5/5"]["policy"] == [1] * 4
    summary = scale.tally([r])["language/demo"]
    assert summary["settings"]["5/5"]["gained"] == 1
    assert summary["settings"]["5/25"]["gained"] == 0
    assert summary["unchanged"] == {"25": {"silent": 1}, "5": {"silent": 1}}


def test_bad_primary_guard_blocks_every_success(scale):
    phases = observations((160, 160))
    phases["preflight"][0] = {**phases["preflight"][0], "1": {"valid": False}}
    r = scale.source_record("dbregress", "b", "sql", 1, 23, phases)
    for v in r["grid"].values():
        assert v["choice"] == 1
        assert not any(v["issued"].values())


def test_recount_checks_each_upstream_decision(scale):
    phases = observations((160, 160))
    r = scale.source_record("dbregress", "b", "sql", 1, 23, phases)
    old = scale.db.one(
        {"name": "b", "units": [5]},
        {"groups": [[5]], "versions": ["base", "candidate", "1"]},
        phases,
    )
    scale.compare_source(r, old)
    r["grid"][scale.PRIMARY]["issued"]["rule"] = False
    with pytest.raises(ValueError, match="Decision"):
        scale.compare_source(r, old)


def test_no_spurious_failure_or_lookahead(scale):
    phases = observations((160, 160))
    # Invalid installation during the last block prevents support, not confirmation.
    phases["assess"][19] = {**phases["assess"][19], "candidate": {"valid": False}}
    r = scale.source_record("language", "c", "typed", 1, 23, phases)
    assert all(x["issued"]["anchor"] and "held" not in x for x in r["grid"].values())
    assert not scale.retained(r["grid"]["5/5"], "anchor")
    phases["preflight"][0] = {**phases["preflight"][0], "base": {"valid": False}}
    v = scale.source_record("language", "c", "typed", 1, 23, phases)
    assert all(x["status"] == "ineligible" and "issued" not in x for x in v["grid"].values())


def test_legacy_checks_labels_beyond_original_nominees(scale):
    r = {"source": "test", "group": "standard", "index": 61, "switch": 23}
    previous = {"at": 24, "rank": [1, 0, 2], "choice": 3, "cases": [[5, 2]], "cost": 73}
    now = dict(previous)
    old = {**r, "algorithms": {"time": previous}}
    r["grid"] = {scale.PRIMARY: now}
    scale.compare_legacy(r, old)
    now["cases"] = []
    with pytest.raises(ValueError, match="Changed primary"):
        scale.compare_legacy(r, old)


def test_second_grid_crosses_only_target_components(scale):
    import copy

    phases = observations((160, 160))
    r = scale.source_record("language", "a", "demo", 1, 23, phases)
    t = scale.source_record("language", "a", "demo", 1, 23, phases, grid=scale.PARTS)
    assert list(t["unchanged"]) == ["25"]
    scale.cross_check([r], [t])
    bad = copy.deepcopy(t)
    bad["grid"]["5/25"]["at"] = None
    with pytest.raises(ValueError, match="Alarm moved"):
        scale.cross_check([r], [bad])
    t["grid"]["5/5"]["choice"] = 0
    with pytest.raises(ValueError, match="Diagonal"):
        scale.cross_check([r], [t])


def test_second_grid_may_relax_savings_without_tightening_limits(scale):
    sample = scale.Row(7, {0: (130, 130), 1: (120, 120)})
    votes = {}
    for k, (_, s) in scale.PARTS.items():
        votes[k] = s.votes([sample], (s.ceiling * 100,) * 2, 1).hard[0]
    assert votes == {"25/25": -1, "25/5": 3, "5/25": -1, "5/5": -1}
    with pytest.raises(ValueError, match="saving"):
        scale.Scale(4, 1)
