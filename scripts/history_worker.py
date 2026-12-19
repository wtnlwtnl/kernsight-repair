"""One unoptimised interpreter, one trusted historical SymPy request.

This file deliberately contains no expression evaluator. The polynomial
input is a fixed list of arithmetic operations on literals and a variable.
"""

from __future__ import annotations

import collections
import collections.abc
import cProfile
import importlib.util
import itertools
import json
import math
import operator
import os
import pstats
import random
import sys
import time
import traceback
from decimal import Decimal, localcontext
from pathlib import Path


def materialise(data, variable, radical):
    operations = {
        "add": operator.add,
        "mul": operator.mul,
        "sub": operator.sub,
        "div": operator.truediv,
    }
    values = []
    for name, *args in data:
        if name == "variable":
            v = variable
        elif name == "sqrt21":
            v = radical
        elif name == "literal":
            v = args[0]
            if type(v) not in (int, float) or not math.isfinite(v):
                raise ValueError("Bad scalar")
        elif name == "neg":
            v = -values[args[0]]
        else:
            v = operations[name](values[args[0]], values[args[1]])
        values.append(v)
    return values[-1]


def coefficients(data, width=8):
    """Independent polynomial arithmetic. Division by a scalar only."""
    with localcontext() as context:
        context.prec = 48
        values = []
        for name, *args in data:
            v = [Decimal(0)] * width
            if name == "variable":
                v[1] = Decimal(1)
            elif name == "sqrt21":
                v[0] = Decimal(21).sqrt()
            elif name == "literal":
                v[0] = Decimal(str(args[0]))
            elif name == "neg":
                v = [-a for a in values[args[0]]]
            else:
                a, b = (values[j] for j in args)
                if name == "add":
                    v = [x + y for x, y in zip(a, b, strict=True)]
                elif name == "sub":
                    v = [x - y for x, y in zip(a, b, strict=True)]
                elif name == "mul":
                    v = [sum(a[j] * b[k - j] for j in range(k + 1)) for k in range(width)]
                elif name == "div" and not any(b[1:]):
                    v = [x / b[0] for x in a]
                else:
                    raise ValueError("Invalid polynomial operation")
            values.append(v)
        return [float(v) for v in values[-1]]


def module(path):
    spec = importlib.util.spec_from_file_location("frozen_check", path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def build(api, issue, source, seed):
    if issue == "14240":
        bench = module(source / "sum.py")
        obj = bench.TimeSum()
        obj.setup()
        variables = (bench.ext11Pi, bench.ext21Pi, bench.ext31Pi, bench.ext41Pi)

        def check_sum(expr):
            for coords in itertools.product((1, 2), repeat=4):
                a, b, c, d = coords
                value = expr.subs(dict(zip(variables, coords, strict=True))).doit()
                want = api.Rational(int(a == b and c == d), 16)
                if value != want and api.simplify(value - want) != 0:
                    return False
            return True

        return obj.expr.doit, check_sum
    if issue == "19200":
        matrix = api.Matrix(3, 3, lambda i, j: api.Symbol(f"a{min(i, j)}{max(i, j)}"))
        vector = api.Matrix(3, 1, lambda i, j: api.Symbol(f"b{i}{j}"))

        def check_solve(answer):
            rand = random.Random(seed)
            for _ in range(3):
                u = [[rand.randint(-4, 4) for _ in range(3)] for _ in range(3)]
                a = [
                    [int(i == j) + sum(u[k][i] * u[k][j] for k in range(3)) for j in range(3)]
                    for i in range(3)
                ]
                b = [rand.randint(-8, 8) for i in range(3)]
                mapping = {matrix[i, j]: a[i][j] for i in range(3) for j in range(3)}
                mapping.update({vector[i, 0]: b[i] for i in range(3)})
                vals = [complex(w.subs(mapping).evalf(25)) for w in answer]
                if len(vals) != 3 or not all(
                    abs(sum(a[i][j] * vals[j] for j in range(3)) - b[i]) < 1e-8 for i in range(3)
                ):
                    return False
            return True

        return lambda: matrix.cholesky_solve(vector), check_solve
    if issue != "19534":
        raise ValueError("Unsupported historical request")
    data = json.loads(
        (Path(__file__).resolve().parents[1] / "manifests/series-input.json").read_text()
    )
    x = api.symbols("dt", real=True)
    expr = materialise(data, x, api.sqrt(21))
    want = coefficients(data)

    def check_series(answer):
        expanded = answer.removeO().expand()
        return all(
            math.isclose(float(expanded.coeff(x, i)), c, rel_tol=1e-9, abs_tol=1e-9)
            for i, c in enumerate(want)
        )

    return lambda: api.series(expr, x, 0, 8), check_series


def run():
    if not __debug__:
        raise RuntimeError("Test assertions are required")
    root = Path(sys.argv[1]).resolve()
    source = Path(sys.argv[2]).resolve()
    issue, mode = sys.argv[3:5]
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
    seed = int(os.environ["PYTHONHASHSEED"])
    random.seed(seed)
    sys.path.insert(0, str(root))
    import sympy

    if Path(sympy.__file__).resolve() != root / "sympy/__init__.py":
        raise RuntimeError("Imported a different package")
    if mode == "panel":
        filepath, fn = issue.split("::")
        path = (source / filepath).resolve()
        if (
            not path.is_relative_to(source / "sympy")
            or not path.name.startswith("test_")
            or not fn.startswith("test_")
        ):
            raise ValueError("Expected a change-panel test")
        try:
            m = module(path)
        except Exception as e:  # noqa: BLE001 - distinguish module loading from test execution
            return {"failure": "module:" + type(e).__name__}
        getattr(m, fn)()
        return {"passed": True}
    work, validate = build(sympy, issue, source, seed)
    if mode == "profile":
        profiler = cProfile.Profile()
        result = profiler.runcall(work)
        frames = []
        for (name, line, symbol), (_, _, self_time, accumulated, _) in pstats.Stats(
            profiler
        ).stats.items():
            if name.startswith(str(root / "sympy") + os.sep):
                frames.append(
                    [Path(name).relative_to(root).as_posix(), line, symbol, self_time, accumulated]
                )
        record = {"frames": sorted(frames)}
    elif mode in ("test", "time"):
        begin = time.perf_counter_ns()
        result = work()
        duration = time.perf_counter_ns() - begin
        record = {"ns": duration} if mode == "time" else {"passed": True}
    else:
        raise ValueError("Unknown evaluation mode")
    if not validate(result):
        return {"failure": "invalid_output"}
    return record


if __name__ == "__main__":
    try:
        answer = run()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - record every worker failure
        traceback.print_exc(limit=3, file=sys.stderr)
        answer = {"failure": type(exc).__name__}
    print("RESULT " + json.dumps(answer, allow_nan=False))
