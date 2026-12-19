"""One disposable pytest process used only by fixture_trial.py. Requires reviewed inputs."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

PROBES = {
    "scope": """
@pytest.fixture(scope="session",autouse=True)
def startup():
    mark("suite")
class TestSequence:
    @classmethod
    def setup_class(cls):
        mark("class")
    def test_body(self):
        mark("test")
""",
    "class": """
class Launch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mark("class")
    @classmethod
    def tearDownClass(cls):
        mark("end")
    def test_body(self):
        mark("test")
""",
    "method": """
class Steps(unittest.TestCase):
    def setup_method(self, method):
        mark("enter-"+method.__name__)
    def teardown_method(self, method):
        mark("exit-"+method.__name__)
    def test_one(self):
        mark("one")
    def test_two(self):
        mark("two")
""",
    "skipped": """
@unittest.skip("disabled")
class Paused(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mark("class")
    @classmethod
    def tearDownClass(cls):
        mark("end")
    def test_body(self):
        mark("test")
""",
    "inherit": """
class Parent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mark("class-"+cls.__name__)
    @classmethod
    def tearDownClass(cls):
        mark("end-"+cls.__name__)
class Sub(Parent):
    def test_body(self):
        mark("sub")
""",
    "similar": """
class Shared(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mark("open-"+cls.__name__)
    def test_name(self):
        mark("test-"+self.__class__.__name__)
    @classmethod
    def tearDownClass(cls):
        mark("close-"+cls.__name__)
class SharedMore(Shared):
    pass
""",
    "names": """
class Visible(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mark("class")
    def test_name(self):
        mark("body")
""",
}
PRELUDE = """import pytest
import unittest
from pathlib import Path
def mark(event):
    with Path('observed.txt').open('a') as f:
        print(event,file=f)
"""


def workload(variant, total):
    if variant not in ("unittest", "xunit", "mixed") or not 1 <= total <= 10000:
        raise ValueError("Wrong collection profile")
    num = {"unittest": total, "xunit": 0, "mixed": total // 2}[variant]
    return f"""
import unittest
class Template(unittest.TestCase):
    def test_first(self):
        assert self.index != 3
    def test_second(self): pass
    def test_third(self): pass
for i in range({num}):
    key="Trial_"+str(i)
    globals()[key]=type(key,(Template,),{{"index":i}})
del Template

def setup_class(cls): pass
def test_1(self): pass
def test_2(self): pass
def test_3(self): pass
for i in range({total - num}):
    key="Test"+str(i)
    globals()[key]=type(key,(),{{"setup_class":classmethod(setup_class),
                                 "test_1":test_1,"test_2":test_2,"test_3":test_3}})
del setup_class, test_1, test_2, test_3
"""


class Listener:
    def __init__(self, observe=False):
        self.collected = []
        self.observe = observe
        self.observed = []
        self.states = {}
        self.collection_errors = 0

    def pytest_collection_finish(self, session):
        self.collected = [i.nodeid for i in session.items]
        if self.observe:
            self.observed = [list(i.fixturenames) for i in session.items]

    def pytest_collectreport(self, report):
        self.collection_errors += int(report.failed)

    def pytest_runtest_logreport(self, report):
        phase = "expected" if getattr(report, "wasxfail", False) else report.outcome
        self.states.setdefault(report.nodeid, []).append([report.when, phase])


def run(source, mode, label, count):
    binary = Path(source).resolve()
    if not __debug__:
        raise RuntimeError("Requires assertions")
    import _pytest
    import pytest

    for module in (pytest, _pytest):
        if binary not in Path(module.__file__).resolve().parents:
            raise RuntimeError("Unpinned imports")
    config = Path.cwd() / "pytest.ini"
    config.write_text(
        "[pytest]\npython_classes = Test Acceptance\npython_functions = test\n"
        "pytester_example_dir = testing/example_scripts\n"
        "norecursedirs = testing/example_scripts\n"
    )
    args = ["-q", "--disable-warnings", "--tb=short", "-c", str(config)]
    file = Path("test_case.py")
    if mode == "module":
        args.extend(["--rootdir", str(Path.cwd()), "-p", "pytester", label])
    elif mode == "probe":
        file.write_text(PRELUDE + PROBES[label])
        args.extend(["-p", "no:cacheprovider", str(file)])
    elif mode in ("measure", "preflight"):
        file.write_text(workload(label, count))
        args.extend(["-p", "no:cacheprovider", "--collect-only", str(file)])
    else:
        raise ValueError("Unknown action")
    listener = Listener(label == "names")
    before = time.perf_counter_ns()
    exitcode = int(pytest.main(args, plugins=[listener]))
    elapsed = time.perf_counter_ns() - before
    base = {"exit": exitcode, "collection_errors": listener.collection_errors}
    if mode in ("measure", "preflight"):
        return {
            **base,
            "n": len(listener.collected),
            "order": hashlib.sha256(json.dumps(listener.collected).encode()).hexdigest(),
            "ns": elapsed if mode == "measure" else None,
            "ran": len(listener.states),
        }
    out = {**base, "collected": listener.collected, "reports": listener.states}
    if mode == "probe":
        path = Path("observed.txt")
        out.update(
            events=path.read_text().splitlines() if path.exists() else [], names=listener.observed
        )
    return out


if __name__ == "__main__":
    source, mode, label, total = sys.argv[1:]
    answer = run(source, mode, label, int(total))
    Path(os.environ["FIXTURE_REPORT"]).write_text(json.dumps(answer))
