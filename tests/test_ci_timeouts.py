from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def ci(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("ci_timeouts")


BASE = """jobs:
  linux:
    timeout-minutes: 25
    steps:
      - name: Run selected suites
        id: suites
        timeout-minutes: 20
        run: make test
      - name: Final
        uses: common/test@v4
        with:
          level: 4
"""
NO_STEP = BASE.replace("        timeout-minutes: 20\n", "")


def test_drop_and_restore(ci):
    for old, new, kind in [(BASE, NO_STEP, "remove"), (NO_STEP, BASE, "add")]:
        (c,) = ci.analyze(old, new)["changes"]
        ci.check(c)
        assert c["step"] == ["id", "suites"]
        assert c["actions"][0] == c["actions"][1]
        assert ci.versions(c) == kind


def test_moves_can_match_by_id_but_replacements_cannot(ci):
    renamed = NO_STEP.replace("Run selected suites", "Fast suite")
    assert ci.analyze(BASE, renamed)["changes"]
    assert not ci.analyze(BASE, NO_STEP.replace("id: suites", "id: other"))["changes"]


def test_action_signature_checks_inputs(ci):
    modified = BASE.replace("level: 4", "level: 5").replace(
        "      - name: Final", "      - name: Final\n        timeout-minutes: 12"
    )
    (c,) = ci.analyze(BASE, modified)["changes"]
    assert c["step"] == ["name", "Final"]
    assert c["actions"][0] != c["actions"][1]


def test_strict_nested_limits_only(ci):
    for val in ["25", "40", "0", "'21'", "\u0024{{ inputs.max }}"]:
        assert not ci.analyze(BASE, BASE.replace("20", val))["changes"]
    assert not ci.analyze(BASE, NO_STEP.replace("    timeout-minutes: 25\n", ""))["changes"]


def test_opaque_or_ambiguous_yaml(ci):
    for text in [
        "jobs: &a {test: *a}",
        BASE.replace("    steps:", "    steps: []\n    steps:"),
        "x: [",
    ]:
        assert "unsupported" in ci.inspect(BASE, text)


def test_unmatched_job_and_step(ci):
    r = ci.inspect(BASE, NO_STEP.replace("linux", "other"))
    assert r["diagnostics"]["unmatched_jobs"] == 2 and not r["changes"]
    r = ci.inspect(BASE, NO_STEP.replace("id: suites", "id: other"))
    assert r["diagnostics"]["unmatched_old_with_limit"] == 1


def test_recount(ci):
    import json

    doc = json.loads(ci.LEDGER.read_text())
    s = ci.recount(doc)
    assert doc["result"] == s
    assert s["projects"]["positive_commits"] == 0
    assert s["targeted"]["both_commits"] == 5
    doc["hits"][0]["id"] = "Z1"
    with pytest.raises(ValueError, match="missing"):
        ci.recount(doc)
