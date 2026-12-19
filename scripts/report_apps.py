"""Controlled pytest and synchronous xarray reproducers. Child-process use only."""

from __future__ import annotations

from pathlib import Path

NAMES = ("classes", "fixtures", "paths", "skip")
SKIP = """
import pytest

def skip_data():
    pytest.skip("fixture not configured")

@pytest.fixture(scope="session")
def resource():
    return skip_data()

@pytest.mark.parametrize("i", range({n}))
def test_parameter(resource,i):
    assert i >= 0
"""
CLASSES = """
import unittest
class Template(unittest.TestCase):
    def test_first(self):
        assert self.index != 3
    def test_second(self): pass
    def test_third(self): pass

for i in range(1000):
    key="Trial_"+str(i)
    globals()[key]=type(key,(Template,),{"index":i})
del Template
"""

CHECKS = {
    "classes": """
import pytest
events=[]

@pytest.fixture(scope="session",autouse=True)
def suite():
    events.append("suite")

class TestSequence:
    @classmethod
    def setup_class(cls):
        events.append("class")
    def test_sequence(self):
        assert events==["suite","class"]
""",
    "fixtures": """
import pytest
events=[]

@pytest.fixture(scope="module",params=[0,1],autouse=True)
def iteration(request):
    events.append(("outer",request.param))
    yield request.param
    assert events[-1]=="exit"
    events.append("done")

@pytest.fixture(scope="class")
def inner():
    events.append("inner")
    yield
    events.append("exit")

class TestSteps:
    def test_step(self,inner,iteration):
        assert events[-2:]==[("outer",iteration),"inner"]
""",
    "paths": """
def test_path(setting):
    assert setting==123
""",
    "skip": SKIP.format(n=4),
}


def case(name, panel):
    if panel:
        return CHECKS[name], {"classes": 1, "fixtures": 2, "paths": 1, "skip": 4}[name]
    if name == "skip":
        return SKIP.format(n=200), 200
    if name == "classes":
        return CLASSES, 3000
    n = 400 if name == "paths" else 200
    text = "import pytest\n"
    if name == "fixtures":
        for i in range(16):
            text += f"@pytest.fixture(autouse=True)\ndef f{i}():\n    yield {i}\n\n"
    text += f"@pytest.mark.parametrize('i', range({n}))\ndef test_check(i):\n    assert i >= 0\n"
    return text, n


def run_tests(pytest, name, panel):
    source, count = case(name, panel)
    root = Path.cwd()
    tests = root
    if name == "paths":
        tests = root / "module" / "submodule" / "cases"
        tests.mkdir(parents=True)
        (root / "module" / "conftest.py").write_text(
            "import pytest\n@pytest.fixture\ndef setting(): return 123\n"
        )
    path = tests / "test_case.py"
    path.write_text(source)
    collect = name == "classes" and not panel
    args = [
        "-p",
        "no:cacheprovider",
        "-q",
        "--disable-warnings",
        "--tb=short",
        "-c",
        str(root / "pytest.ini"),
    ]
    (root / "pytest.ini").write_text("[pytest]\n")
    if collect:
        args.append("--collect-only")
    args.append(str(path))

    class Listener:
        collected = 0
        failed = 0
        passed = 0
        skipped = 0
        reasons = 0

        def pytest_collection_finish(self, session):
            self.collected = len(session.items)

        def pytest_runtest_logreport(self, report):
            self.failed += int(report.failed)
            self.passed += int(report.when == "call" and report.passed)
            self.skipped += int(report.skipped)
            if report.skipped and "fixture not configured" in str(report.longrepr):
                self.reasons += 1

    log = Listener()

    def valid(code):
        if code or log.failed or log.collected != count:
            return False
        if collect:
            return not (log.passed or log.skipped)
        if name == "skip":
            return log.skipped == log.reasons == count and not log.passed
        return log.passed == count and not log.skipped

    return lambda: pytest.main(args, plugins=[log]), valid


def array(xr, seed, panel):
    import dask
    import dask.array as da
    import numpy as np

    dask.config.set(scheduler="synchronous")
    if panel:
        source = xr.Dataset(
            {
                "a": ("x", [1, 2, 3]),
                "b": ("y", [2, 3, 4]),
                "c": (("x", "y"), np.arange(9).reshape(3, 3)),
            }
        )
        expected = xr.Dataset(
            {
                "a": ("x", [np.nan, 3]),
                "b": ("y", [np.nan, 3, 4]),
                "c": (("x", "y"), np.arange(3.0, 9.0).reshape(2, 3)),
            }
        )
        return lambda: source.where(source > 2, drop=True), lambda a: a.identical(expected)

    values = np.random.RandomState(seed).permutation(np.arange(-5000, 5000, dtype=float))
    source = xr.Dataset({"field": ("x", da.from_array(values, chunks=10))})
    condition = source.field > 0
    return lambda: source.where(condition, drop=True), lambda a: bool(
        list(a.data_vars) == ["field"]
        and a.field.dims == ("x",)
        and np.array_equal(a.field.values, values[values > 0])
    )
