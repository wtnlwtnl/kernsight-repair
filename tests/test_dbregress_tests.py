"""A random outcome, a missing comparator or an empty Tcl script cannot validate a patch."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("dbregress_tests")


def classify(mod, raw, code=0):
    return mod.classify({"code": code, "stdout": raw, "stderr": ""})


def test_real_console_formats(mod):
    before = classify(mod, "join2-1.3... Ok\njoin2-1.4... Ok\n0 errors out of 3 tests\n")
    after = classify(mod, "join2-1.3... Ok\njoin2-1.4... Ok\n0 errors out of 3 tests on x86_64\n")
    assert before == after
    assert before["named_passes"] == 2
    assert mod.assess(before, after) == "preserved"
    missing = classify(mod, "join2-1.3... Ok\n0 errors out of 2 tests on x86_64\n")
    assert mod.assess(before, missing) == "coverage-change"
    empty = classify(mod, "0 errors out of 1 tests\n")
    assert mod.assess(before, empty) == "unconfirmed"
    assert mod.assess(empty, after) == "no-comparator"


@pytest.mark.parametrize("start", ["!", ""])
def test_label_failed_test(mod, start):
    old = classify(mod, "a... Ok\n0 errors out of 2 tests\n")
    new = classify(
        mod, f"a...\nExpected 1\n1 errors out of 2 tests\n{start}Failures on these tests: a\n", 1
    )
    assert new["failed"] == ["a"]
    assert mod.assess(old, new) == "new-failure"
    assert mod.assess(new, new) == "no-comparator"


def test_harness_error(mod):
    before = classify(mod, "a... Ok\n0 errors out of 2 tests\n")
    assert mod.assess(before, classify(mod, "a... Ok\n")) == "harness"
    assert mod.assess(before, classify(mod, "0 errors out of 1 tests", None)) == "timeout"
    assert mod.assess(before, {"status": "compile"}) == "compile"
