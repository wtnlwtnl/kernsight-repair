from pathlib import Path

import pytest

from kernsight import matched, onepoint


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import fix_trial

    return fix_trial


def test_onepoint_preserves_unknown_branch_and_rejects_ambiguity():
    raw = b"""class Mul:
    def _eval_nseries(self,x,n,logx):
        res = term()
        if (res - self).cancel() is not S.Zero:
            res += Order(x**n,x)
        return res
"""
    result = onepoint.propose(raw)
    assert b"_ks_residual.cancel()" in result.restored
    assert b"if _ks_nonzero(_ks_residual, x) or" in result.restored
    assert "_ks_nonzero" in result.preview
    for unsupported in [
        raw + raw,
        raw.replace(b"cancel()", b"expand()"),
        raw.replace(b"logx", b"logx, flag"),
        raw + b"_ks_residual = 5\n",
        raw.replace(b"Zero:", b"Zero:  # special"),
    ]:
        with pytest.raises(ValueError):
            onepoint.propose(unsupported)


def test_helper_change_is_specific_to_its_definition(trial):
    old = b"def f(x):\n    return x\ndef other():\n    return 1\n"
    new = b"def f(x,y=None):\n    return y\ndef other():\n    return 2\n"
    changed = trial.b.backport(old, new, "test.py", "f")
    assert b"return y" in changed.restored
    assert b"return 1" in changed.restored
    assert b"return 2" not in changed.restored
    with pytest.raises(ValueError):
        trial.b.backport(old, old, "test.py", "f")


def fixture(trial, issue, ns):
    roles = trial.b.ROLES[issue]
    cell = {role: {"ns": n} for role, n in zip(roles, ns, strict=True)}
    if issue == "19534":
        for x in cell.values():
            x.update(representation="a" * 64, order="O")
    return {
        "original": [{k: dict(v) for k, v in cell.items()} for _ in range(16)],
        "panel": [{k: {"passed": True} for k in roles} for _ in range(trial.CURRENT[issue])],
        "oracle": [{"local": {"incorrect": 0, "unexpected": 0}}],
    }


def test_caller_not_selected_and_changed_order_vetoes_only_after_timing(trial):
    t = matched.Program(50)
    data = fixture(trial, "19534", [100, 60, 70, 20])
    assert trial.lock("19534", data, t)["candidate"] is None
    data = fixture(trial, "19534", [100, 30, 20, 10])
    assert trial.lock("19534", data, t)["retained"] == "local"
    data["original"][15]["local"]["order"] = "changed"
    report = trial.lock("19534", data, t)
    assert report["candidate"] == "local"
    assert report["retained"] is None
    assert report["audit"]["local"]["order_changed"] == 1
    assert report["audit"]["merged"]["hits"] == 13


def test_pair_needs_all_subsets_and_reference_witnesses(trial):
    t = matched.Program(90)
    data = fixture(trial, "14240", [200, 110, 100, 80])
    assert trial.lock("14240", data, t)["retained"] == "both"
    data["panel"][2]["current"] = {"failure": "module:ImportError"}
    report = trial.lock("14240", data, t)
    assert report["retained"] is None and report["vetoes"]["both"]["reference_failure"]
    for block in data["original"][3:7]:
        block["merged"] = {"failure": "timeout"}
    report = trial.lock("14240", data, t)
    assert report["confirmed"] == 0
    assert report["audit"]["both"]["witnesses"] == 9


def test_schedule_and_tampered_answers(trial):
    study = trial.prior(Path(__file__).resolve().parents[1] / "results/history")
    plans = trial.schedule(study)
    for issue, requests in plans.items():
        assert len([q for q in requests if q[0] == "original"]) == 64
        assert len([q for q in requests if q[0] == "variant"]) == 80
        index = next(j for j, q in enumerate(requests) if q[0] == "maintainer")
        assert all(q[0] in ("maintainer", "naive") for q in requests[index:])
        with pytest.raises(ValueError, match="Schedule"):
            trial.group_calls(issue, requests, [{"request": requests[1]}])
    with pytest.raises(ValueError):
        trial.check("19534", "original", {"ns": 5, "representation": "f4", "order": "z"})
    with pytest.raises(ValueError):
        trial.check("14240", "original", {"failure": "timeout", "ns": 1})
