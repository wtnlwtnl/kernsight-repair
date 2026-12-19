"""Observe trusted Django test results and choice behavior in an isolated child."""

from __future__ import annotations

import inspect
import json
import os
import runpy
import sys
import traceback
import unittest
from contextlib import redirect_stdout
from pathlib import Path


def observe_suite(suite):
    """Record TestResult calls while preserving the runner and all its assertions."""
    names = {}
    seen = {}
    severity = {
        "ok": 1,
        "skipped": 2,
        "expected_failure": 3,
        "unexpected_success": 4,
        "failure": 5,
        "error": 6,
    }

    def record(test, status, exc=None):
        key = test.id()
        if key not in names:
            method = getattr(test, "_testMethodName", "")
            fn = getattr(type(test), method, None)
            source = ""
            if fn:
                fn = inspect.unwrap(fn)
                code = getattr(fn, "__code__", None)
                if code is not None:
                    real = Path(code.co_filename).resolve()
                    if real.is_relative_to(suite):
                        source = real.relative_to(suite).as_posix() + "::" + fn.__qualname__
            names[key] = source
        if key in seen and severity[status] <= severity[seen[key][0]]:
            return
        error = "" if exc is None else exc[0].__name__
        seen[key] = [status, error]

    def hook(name, status):
        original = getattr(unittest.TestResult, name)

        def receive(obj, test, *args, **kwargs):
            if name == "addSubTest":
                err = args[-1] if args else kwargs.get("err")
                if err:
                    record(test, "failure" if issubclass(err[0], AssertionError) else "error", err)
            elif name in ("addFailure", "addError", "addExpectedFailure"):
                record(test, status, args[0] if args else kwargs["err"])
            else:
                record(test, status)
            return original(obj, test, *args, **kwargs)

        setattr(unittest.TestResult, name, receive)

    for name, status in (
        ("addSuccess", "ok"),
        ("addSkip", "skipped"),
        ("addExpectedFailure", "expected_failure"),
        ("addUnexpectedSuccess", "unexpected_success"),
        ("addFailure", "failure"),
        ("addError", "error"),
        ("addSubTest", "error"),
    ):
        hook(name, status)
    path = suite / "runtests.py"
    sys.argv = [
        str(path),
        "--settings=test_sqlite",
        "--noinput",
        "--verbosity=0",
        "--parallel=1",
        "forms_tests",
        "model_fields",
    ]
    status = 0
    try:
        runpy.run_path(str(path), run_name="__main__")
    except SystemExit as stopped:
        status = int(stopped.code or 0)
    return {"exit": status, "seen": seen, "sources": names}


def shapes():
    from collections.abc import Iterable

    from django import forms
    from django.utils.functional import Promise, lazy

    items = [("x", "X"), ("y", "Y")]

    def example(factory):
        calls = []

        def delayed(v):
            calls.append("lazy")
            return str(v)

        def choices():
            calls.append("factory")
            return {"x": "X", "y": "Y"}

        def freeze(x):
            if isinstance(x, Promise):
                return ["lazy", str(x)]
            if isinstance(x, Iterable) and not isinstance(x, (str, bytes)):
                content = x.items() if isinstance(x, dict) else x
                return [type(x).__name__, [freeze(z) for z in content]]
            if type(x) in (int, str, bool, float, type(None)):
                return [type(x).__name__, x]
            return [type(x).__name__, str(x)]

        value = factory(lazy(delayed, str), choices)
        widget = forms.Select(choices=value)
        log = [list(calls)]
        for _ in range(2):
            result = freeze(widget.choices)
            log.append([result, list(calls)])
        return log

    cases = {
        "empty": lambda lz, fn: [],
        "pairs": lambda lz, fn: list(items),
        "tuple": lambda lz, fn: tuple(items),
        "int": lambda lz, fn: [(1, 2001), (2, 2002)],
        "mixed": lambda lz, fn: [("x", 1), ("y", "two"), ("z", None)],
        "bytes": lambda lz, fn: [(1, b"a"), (2, b"b")],
        "mapping": lambda lz, fn: dict(items),
        "grouped": lambda lz, fn: [("outer", list(items))],
        "nested": lambda lz, fn: {"outer": dict(items)},
        "iterator": lambda lz, fn: iter(items),
        "generator": lambda lz, fn: (pair for pair in items),
        "lazy": lambda lz, fn: [("k", lz("value"))],
        "callable": lambda lz, fn: fn,
        "nested_callable": lambda lz, fn: [("group", fn)],
    }
    results = {}
    for name, creator in cases.items():
        try:
            results[name] = {"value": example(creator)}
        except (ValueError, TypeError, RuntimeError, AttributeError) as err:
            results[name] = {"error": type(err).__name__}
    return results


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    mode, module, folder = sys.argv[1:]
    module = Path(module).resolve()
    folder = Path(folder).resolve()
    if mode == "tests":
        sys.path[:0] = [str(module), str(folder)]
        import django

        if Path(django.__file__).resolve() != module / "django/__init__.py":
            raise RuntimeError("A different version was loaded")
        with redirect_stdout(sys.stderr):
            doc = observe_suite(folder)
        print("RECORD " + json.dumps(doc, sort_keys=True))
        return

    import django_worker as w

    sys.argv = [__file__, str(module), str(folder)]
    with redirect_stdout(sys.stderr):
        info = w.initialize()
        if mode == "shapes":
            doc = shapes()
    if mode == "shapes":
        print("RECORD " + json.dumps(doc, sort_keys=True))
        return

    class Dates(w.Runner):
        years = None

        def instance(self):
            case = super().instance()
            if self.years:
                case.widget.years = tuple(range(2020, 2020 + self.years))
            return case

    if mode != "dates":
        raise ValueError("Unknown runner")
    print(json.dumps(info), flush=True)
    job = Dates()
    for line in sys.stdin:
        command, args = json.loads(line)
        try:
            with redirect_stdout(sys.stderr):
                if command == "batch":
                    n, years = args
                    if years not in (None, 1, 2, 4, 8):
                        raise ValueError("Unregistered menu size")
                    job.years = years
                    ns = job.observation(n)
                    token = w.digest(w.probe(job.lib, job.instance(), job.method))
                    result = [ns, token]
                else:
                    result = job.execute(command, args)
            reply = {"ok": result}
        except Exception as error:  # noqa: BLE001 - preserve failures from the tested release
            traceback.print_exc()
            reply = {"error": type(error).__name__}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    os.environ["TZ"] = "UTC"
    main()
