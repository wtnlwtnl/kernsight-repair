"""Run a historical pytest in a disposable tree. One worker per request and version."""

from __future__ import annotations

import gc
import hashlib
import json
import os
import sys
import time
import weakref
from pathlib import Path

from fixture_child import Listener


def probes():
    from _pytest.config import PytestPluginManager

    root = Path.cwd()
    target = root / "test_probe.py"
    target.touch()
    instances = []
    alive = []
    clean = True
    for i in range(1, 161):
        manager = PytestPluginManager()
        manager._confcutdir = root
        clean &= manager._getconftestmodules(target, "prepend", root) == []
        instances.append(weakref.ref(manager))
        del manager
        if i in (8, 160):
            gc.collect()
            gc.collect()
            alive.append(sum(ref() is not None for ref in instances))

    def names(mgr, path):
        return [
            getattr(mod, "sample", None) for mod in mgr._getconftestmodules(path, "prepend", root)
        ]

    manager = PytestPluginManager()
    manager._confcutdir = root
    (root / "conftest.py").write_text("sample = 1\n")
    branch = root / "outer"
    branch.mkdir()
    (branch / "conftest.py").write_text("sample = 2\n")
    inner = branch / "inner"
    inner.mkdir()
    path = inner / "test_inner.py"
    path.touch()
    sibling = root / "elsewhere"
    sibling.mkdir()
    other = sibling / "test_sibling.py"
    other.touch()
    stable = [names(manager, p) for p in (path, other, path, branch, root)]
    (inner / "conftest.py").write_text("sample = 3\n")
    return {"empty": clean, "alive": alive, "order": stable, "mutable": names(manager, path)}


def suite(pytest, args):
    ini = Path("pytest.ini")
    ini.write_text(
        "[pytest]\npython_classes = Test Acceptance\npython_functions = test\n"
        "pytester_example_dir = testing/example_scripts\n"
        "norecursedirs = testing/example_scripts\n"
    )
    listener = Listener()
    cmd = ["--rootdir", str(Path.cwd()), "-p", "pytester", *args]
    rc = pytest.main(cmd, plugins=[listener])
    return {
        "exit": int(rc),
        "collected": listener.collected,
        "errors": listener.collection_errors,
        "reports": listener.states,
    }


def prepare(layout):
    if layout not in ("nested", "empty", "spread"):
        raise ValueError("Unknown layout")
    top = Path("module")
    top.mkdir()
    if layout != "empty":
        (top / "conftest.py").write_text(
            "import pytest\n@pytest.fixture\ndef setting(): return 123\n"
        )
    count = 80 if layout == "spread" else 1
    for i in range(count):
        folder = top / f"submodule{i // 4:02}" / "cases"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"test_case_{i:03}.py"
        path.write_text(
            "import pytest\n"
            f"@pytest.mark.parametrize('i', range({400 // count}))\n"
            "def test_check(i):\n    assert i >= 0\n"
        )
    return top if count > 1 else path


def timed(pytest, layout, record, args):
    ns = {}

    class Hooks(Listener):
        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_collection(self, session):
            begin = time.perf_counter_ns()
            yield
            ns["collect"] = time.perf_counter_ns() - begin

        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_runtestloop(self, session):
            begin = time.perf_counter_ns()
            yield
            ns["test"] = time.perf_counter_ns() - begin

    ini = Path("pytest.ini")
    ini.write_text("[pytest]\n")
    listener = Hooks()
    cmd = ["-p", "no:cacheprovider", *args, str(prepare(layout).absolute())]
    before = time.perf_counter_ns()
    rc = pytest.main(cmd, plugins=[listener])
    wall = time.perf_counter_ns() - before
    order = listener.collected
    wanted = [["setup", "passed"], ["call", "passed"], ["teardown", "passed"]]
    correct = (
        rc == listener.collection_errors == 0
        and len(order) == len(set(order)) == 400
        and order == list(listener.states)
        and all(v == wanted for v in listener.states.values())
    )
    return {
        "correct": correct,
        "order": hashlib.sha256(json.dumps(order).encode()).hexdigest(),
        "ns": [ns.get("collect"), ns.get("test"), wall] if record else None,
    }


def main():
    import _pytest
    import pytest

    path, mode, label = sys.argv[1:]
    for package in (pytest, _pytest):
        if not __debug__ or Path(path).resolve() not in Path(package.__file__).resolve().parents:
            raise ValueError("Check the child interpreter and source path")
    opts = ["-q", "--disable-warnings", "--tb=short", "-c", str(Path("pytest.ini").absolute())]
    if mode == "probe":
        result = probes()
    elif mode == "suite":
        result = suite(pytest, [*opts, *json.loads(label)])
    else:
        if mode not in ("time", "preflight"):
            raise ValueError("Wrong mode")
        result = timed(pytest, label, mode == "time", opts)
    Path(os.environ["LOOKUP_REPORT"]).write_text(json.dumps(result))


if __name__ == "__main__":
    main()
