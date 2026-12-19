"""One process, one pinned revision, one local request. No execution of issue text."""

from __future__ import annotations

import cProfile
import importlib
import json
import os
import pstats
import random
import sys
import time
import traceback
import types
from pathlib import Path

from history_worker import module
from report_apps import NAMES, array, run_tests
from report_math import workload


def load(root, name):
    pkg = importlib.import_module(name)
    if root not in Path(pkg.__file__).resolve().parents:
        raise RuntimeError("Loaded a package outside the requested checkout")
    return pkg


def run():
    if not __debug__:
        raise RuntimeError("Requires assertions")
    root, installed, data = [Path(p).resolve() for p in sys.argv[1:4]]
    case, mode, test = sys.argv[4:7]
    seed = int(os.environ["PYTHONHASHSEED"])
    random.seed(seed)
    sys.path.insert(0, str(root))
    panel = mode == "panel"
    if case in NAMES:
        # Source archives lack the build-time setuptools_scm module. Both
        # endpoints receive the same metadata for the corresponding series.
        version = {
            "classes": (4, 2, 0),
            "fixtures": (5, 3, 3),
            "paths": (7, 0, 0),
            "skip": (8, 0, 0),
        }[case]
        meta = types.ModuleType("_pytest._version")
        meta.__version__ = meta.version = ".".join(map(str, version))
        meta.__version_tuple__ = meta.version_tuple = version
        sys.modules[meta.__name__] = meta
        app = load(root, "pytest")
        load(root, "_pytest")
        work, verify = run_tests(app, case, panel)
    elif case == "where":
        work, verify = array(load(root, "xarray"), seed, panel)
    else:
        api = load(root, "sympy")
        if panel:
            path, symbol = test.split("::")
            source = (installed / path).resolve()
            if (
                installed / "sympy" not in source.parents
                or not symbol.startswith("test_")
                or not source.name.startswith("test_")
            ):
                raise ValueError("Unexpected test path")
            try:
                loaded = module(source)
            except Exception as e:  # noqa: BLE001
                return {"failure": "module:" + type(e).__name__}
            getattr(loaded, symbol)()
            return {"passed": True}
        work, verify = workload(api, case, data, seed)
    if mode == "profile":
        p = cProfile.Profile()
        result = p.runcall(work)
        frames = []
        for (name, line, sym), (_, _, own, total, _) in pstats.Stats(p).stats.items():
            if name.startswith(str(root) + os.sep):
                frames.append([Path(name).relative_to(root).as_posix(), line, sym, own, total])
        response = {"frames": sorted(frames)}
    elif mode in ("panel", "preflight", "time"):
        start = time.perf_counter_ns()
        result = work()
        duration = time.perf_counter_ns() - start
        response = {"ns": duration} if mode == "time" else {"passed": True}
    else:
        raise ValueError("Unsupported action")
    if not verify(result):
        return {"failure": "invalid_output"}
    return response


if __name__ == "__main__":
    try:
        outcome = run()
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        traceback.print_exc(limit=4, file=sys.stderr)
        outcome = {"failure": type(exc).__name__}
    print("\nRESULT " + json.dumps(outcome, allow_nan=False))
