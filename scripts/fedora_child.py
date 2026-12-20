"""Isolated full test execution in the fixed temporary workspace of the sandbox."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import resource
import shutil
import sys
import time
from collections import Counter
from pathlib import Path


def digest(data):
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def run(config):
    if not Path("/installed-suite").is_dir() or Path.cwd() != Path("/"):
        raise ValueError("This program runs inside the isolated test runner only")
    root = Path("/tmp/tree")
    shutil.copytree("/installed-suite", root)
    os.chdir(root)
    # The isolated runner creates both project paths *after* CPython startup.
    # Clear negative path importer lookups cached before the tree existed.
    importlib.invalidate_caches()
    os.makedirs("/tmp/home", exist_ok=True)
    if not all(Path(p).exists() for p in config["paths"]):
        raise ValueError("Expected all source tests")
    if config["distribution"].lower() == "uamqp":
        # Use its released extension and library from one unmodified binary wheel.
        import uamqp

        if Path("/extra") not in Path(uamqp.__file__).resolve().parents:
            raise ValueError("Expected the prebuilt uamqp distribution")
    if config["distribution"].lower() == "yarl":
        import yarl

        if Path("/compat") not in Path(yarl.__file__).resolve().parents:
            raise ValueError("Expected the matching yarl extension")
    if config["distribution"].lower() == "python-dotenv":
        # Expose the same console entry point as the distribution inside this sandbox.
        target = Path("/tmp/bin/dotenv")
        target.parent.mkdir()
        target.write_text("#!/runtime/bin/python3.10\nfrom dotenv.cli import cli\ncli()\n")
        target.chmod(0o755)
    import _pytest
    import pytest

    if any(Path("/framework") not in Path(p.__file__).resolve().parents for p in (pytest, _pytest)):
        raise ValueError("Historical overlay was shadowed")
    steps = []
    collected = []
    dropped = []
    errors = []
    ns = [0, 0, 0]

    class Observer:
        @pytest.hookimpl(hookwrapper=True)
        def pytest_collection(self, session):
            begin = time.perf_counter_ns()
            yield
            ns[0] = time.perf_counter_ns() - begin

        @pytest.hookimpl(hookwrapper=True)
        def pytest_runtestloop(self, session):
            begin = time.perf_counter_ns()
            yield
            ns[1] = time.perf_counter_ns() - begin

        def pytest_collection_finish(self, session):
            collected.extend(item.nodeid for item in session.items)

        def pytest_deselected(self, items):
            dropped.extend(item.nodeid for item in items)

        def pytest_collectreport(self, report):
            if report.failed or report.skipped:
                errors.append([report.nodeid, report.outcome])

        def pytest_runtest_logreport(self, report):
            state = ("x" if hasattr(report, "wasxfail") else "") + report.outcome
            steps.append([report.nodeid, report.when, state])

    options = [
        "-p",
        "no:cacheprovider",
        "-q",
        "--tb=short",
        "--disable-warnings",
        "-o",
        "addopts=",
        "-o",
        "filterwarnings=",
    ]
    if config["distribution"].lower() == "dbfread":
        # The installation rejects [pytest] inside setup.cfg. Keep that exact
        # section under its supported filename without editing the distribution.
        text = Path("setup.cfg").read_text()
        with Path("pytest.ini").open("x") as dest:
            dest.write("[pytest]" + text.split("[pytest]")[1].split("[egg_info]")[0])
    if "PYTEST_PLUGINS" not in os.environ:
        for plugin in config["plugins"]:
            options += ["-p", plugin]
    begin = time.perf_counter_ns()
    rc = pytest.main([*options, *config["paths"]], plugins=[Observer()])
    ns[2] = time.perf_counter_ns() - begin
    return {
        "exit": int(rc),
        "n": len(collected),
        "unique": len(set(collected)),
        "order": digest(collected),
        "inventory": digest(sorted(collected)),
        "deselected": len(dropped),
        "outcomes": digest(steps),
        "unordered": digest(sorted(steps)),
        "steps": dict(Counter(f"{p}/{q}" for _, p, q in steps)),
        "collection": dict(Counter(q for _, q in errors)),
        "events": digest(errors),
        "ns": ns,
        "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


if __name__ == "__main__":
    out = run(json.loads(sys.argv[1]))
    print("\n@@fedora-test@@" + json.dumps(out, separators=(",", ":")), flush=True)
