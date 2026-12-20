"""One fresh Chainer setup-only invocation inside a read-only, offline namespace."""

from __future__ import annotations

import hashlib
import json
import resource
import sys
import time
from collections import Counter
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def main():
    sys.path[0:0] = ["/framework", "/suite"]
    import _pytest
    import pytest

    if not __debug__ or any(
        Path("/framework") not in Path(m.__file__).resolve().parents for m in (_pytest, pytest)
    ):
        raise ValueError("The framework must come from the selected source tree")
    ns = {}
    messages = []
    errors = Counter()
    reports = []
    items = []
    fixtures = []

    def error(where, report):
        errors[where] += 1
        if len(messages) < 5:
            messages.append(str(report.longrepr)[-700:])

    class Checks:
        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_collection(self, session):
            t0 = time.perf_counter_ns()
            yield
            ns["collect"] = time.perf_counter_ns() - t0

        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_runtestloop(self, session):
            t0 = time.perf_counter_ns()
            yield
            ns["setup"] = time.perf_counter_ns() - t0

        def pytest_collectreport(self, report):
            if report.failed:
                error("collection", report)

        def pytest_collection_finish(self, session):
            for item in session.items:
                items.append(item.nodeid)
                fixtures.append(list(getattr(item, "fixturenames", ())))

        def pytest_runtest_logreport(self, report):
            reports.append((report.nodeid, report.when, report.outcome))
            if report.failed:
                error(report.when, report)

    args = ["-p", "no:cacheprovider", "--setuponly", sys.argv[1]]
    t0 = time.perf_counter_ns()
    rc = int(pytest.main(args, plugins=[Checks()]))
    wall = time.perf_counter_ns() - t0
    steps = Counter(f"{p}/{v}" for _, p, v in reports)
    setups = [k for k, p, _ in reports if p == "setup"]
    teardowns = [k for k, p, _ in reports if p == "teardown"]
    correct = (
        rc == 0
        and not errors
        and len(items) > 0
        and items == setups == teardowns
        and len(reports) == 2 * len(items)
        and all(k in ("setup", "teardown") for _, k, _ in reports)
        and min(ns.get("collect", 0), ns.get("setup", 0)) > 0
        and wall >= sum(ns.values())
    )
    report = {
        "exit": rc,
        "n": len(items),
        "distinct": len(set(items)),
        "order": digest(items),
        "names": digest(fixtures),
        "outcomes": digest(reports),
        "aligned": items == setups == teardowns,
        "steps": dict(sorted(steps.items())),
        "errors": dict(errors),
        "messages": messages,
        "valid": correct,
        "ns": [ns.get("collect"), ns.get("setup"), wall],
        "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    print("\nCHECKED-SETUP " + json.dumps(report, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
