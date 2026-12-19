"""Execute one allow-listed upstream unit test in a clean interpreter.

Invoked only by the release replay. Trusted source is required. This is
process isolation of state, not a sandbox for executing untrusted packages.
"""

from __future__ import annotations

import collections
import collections.abc
import cProfile
import importlib.util
import json
import os
import pstats
import random
import sys
import time
from pathlib import Path


def main():
    if not __debug__:
        raise RuntimeError("Upstream test assertions must be enabled")
    snapshot, base, test, mode = sys.argv[1:]
    root = Path(snapshot).resolve()
    reference = Path(base).resolve()
    random.seed(int(os.environ["PYTHONHASHSEED"]))
    # Python 3.10 removed aliases used by the two 1.1-era revisions.
    for name in (
        "Callable",
        "Iterable",
        "Mapping",
        "MutableMapping",
        "Sequence",
        "Set",
        "MutableSet",
    ):
        if not hasattr(collections, name):
            setattr(collections, name, getattr(collections.abc, name))
    sys.path.insert(0, str(root))
    path, *names = test.split("::")
    spec = importlib.util.spec_from_file_location("frozen_target", reference / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    origin = Path(sys.modules["sympy"].__file__).resolve()
    if origin != root / "sympy/__init__.py":
        raise RuntimeError("Imported a different package")
    function = module
    for name in names:
        function = getattr(function, name)
        if isinstance(function, type):
            function = function()
    if mode == "check":
        function()
        answer = {"passed": True}
    elif mode == "profile":
        profile = cProfile.Profile()
        profile.runcall(function)
        out = []
        for (filename, _line, name), (_cc, calls, own, cumulative, _callers) in pstats.Stats(
            profile
        ).stats.items():
            if filename.startswith(str(root / "sympy") + os.sep):
                out.append(
                    [Path(filename).relative_to(root).as_posix(), name, own, cumulative, calls]
                )
        answer = {"profile": sorted(out)}
    elif mode == "time":
        start = time.perf_counter_ns()
        function()
        answer = {"ns": time.perf_counter_ns() - start}
    else:
        raise ValueError("Unknown mode")
    print("RESULT " + json.dumps(answer, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
