"""Measure one collection in a fresh, pinned interpreter. No test bodies in this driver."""

from __future__ import annotations

import cProfile
import hashlib
import json
import os
import pstats
import resource
import sys
import time
from pathlib import Path

import fixture_child as fx


def project(source, modules):
    import _pytest
    import pytest

    for mod in (_pytest, pytest):
        if source not in Path(mod.__file__).resolve().parents:
            raise ValueError("Wrong framework")
    ini = Path("pytest.ini").absolute()
    ini.write_text(
        "[pytest]\npython_classes = Test Acceptance\npython_functions = test\n"
        "pytester_example_dir = testing/example_scripts\n"
        "norecursedirs = testing/example_scripts\n"
    )
    args = [
        "--collect-only",
        "--disable-warnings",
        "--tb=short",
        "-q",
        "-c",
        str(ini),
        "-p",
        "no:cacheprovider",
        "--rootdir",
        str(Path.cwd()),
        "-p",
        "pytester",
        *modules,
    ]
    listener = fx.Listener(observe=True)
    t0 = time.perf_counter_ns()
    code = int(pytest.main(args, plugins=[listener]))
    ns = time.perf_counter_ns() - t0
    digest = lambda value: hashlib.sha256(json.dumps(value).encode()).hexdigest()
    return {
        "exit": code,
        "collection_errors": listener.collection_errors,
        "n": len(listener.collected),
        "ran": len(listener.states),
        "ns": ns,
        "order": digest(listener.collected),
        "names": digest(listener.observed),
    }


def profile(source, name, n):
    prof = cProfile.Profile()
    result = prof.runcall(fx.run, str(source), "measure", name, n)
    rows = pstats.Stats(prof).stats
    measured = {}
    for (filename, lineno, function), (_, calls, own, cum, _) in rows.items():
        if not filename.endswith("/_pytest/fixtures.py"):
            continue
        if function not in (
            "_getautousenames",
            "_matchfactories",
            "getfixturedefs",
            "getfixtureclosure",
        ):
            continue
        measured[function] = {"line": lineno, "calls": calls, "self_s": own, "cumulative_s": cum}
    result["profile"] = measured
    return result


if __name__ == "__main__":
    source, mode, label, total, lst = sys.argv[1:]
    path = Path(source).resolve()
    if not __debug__:
        raise ValueError("Assertions required")
    if mode == "profile":
        answer = profile(path, label, int(total))
    elif mode == "project":
        answer = project(path, json.loads(lst))
    else:
        raise ValueError("Unexpected mode")
    answer["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    Path(os.environ["FIXTURE_REPORT"]).write_text(json.dumps(answer, allow_nan=False))
