"""Exercise the outcome accounting without executing a third-party source tree."""

import copy
from pathlib import Path

import pytest


def test_trial_cannot_salvage_failed_action_with_diagnostic_or_later_requests(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    import loop_trial as study

    original = study.historical(root / "results/history")
    plan = study.schedule(original)
    assert len(plan) == 13 * 3 + 3 + 39 * 3 + 3 + 20 * 3
    assert len({k[2] for k in plan}) == 13 + 39 + 1 + 20
    edits = {
        r: {
            "scope": "loop-" + r,
            "expected": original[1]["edit"]["before_edit"],
            "replacement": "1" * 64,
            "preview": "2" * 64,
        }
        for r in study.ROLES
    }
    log = {"seed": study.SEED, "version": study.version(), "edits": edits, "calls": []}
    for item in plan:
        name, _, _, role, _ = item
        if name == "panel":
            answer = {"passed": True}
        elif name == "boundary":
            answer = {"cases": 320, "points": 2880, "sha256": "a" * 64}
        else:
            answer = {"ns": 100 if role == "after" else 60}
        log["calls"].append({"request": item, "answer": answer})
    result = study.rebuild(log, original)
    assert result["review_candidate"] and result["held_out"]["slice"]["wins"] == 20
    broken = copy.deepcopy(log)
    for x in broken["calls"]:
        if x["request"][0] == "variant":
            x["answer"] = {"failure": "timeout"}
    assert study.rebuild(broken, original)["review_candidate"]
    for x in broken["calls"]:
        if x["request"][0] == "panel" and x["request"][3] == "slice":
            x["answer"] = {"failure": "ValueError"}
            break
    result = study.rebuild(broken, original)
    assert result["timing_confirmed"] and not result["review_candidate"]
    broken = copy.deepcopy(log)
    for x in broken["calls"]:
        if x["request"][0] == "original" and x["request"][3] == "slice":
            x["answer"] = {"failure": "timeout"}
            break
    result = study.rebuild(broken, original)
    assert result["original"]["slice"]["valid_pairs"] == 12
    assert not result["timing_confirmed"] and not result["review_candidate"]
    broken["calls"][0]["request"][2] += 1
    with pytest.raises(ValueError, match="schedule"):
        study.rebuild(broken, original)
