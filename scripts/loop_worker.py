"""One trusted, isolated summation or differential check on a pinned source tree."""

from __future__ import annotations

import collections
import collections.abc
import hashlib
import itertools
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path


def variant(sympy, bench, seed):
    instance = bench.TimeSum()
    instance.setup()
    prior = (bench.ext11Pi, bench.ext21Pi, bench.ext31Pi, bench.ext41Pi)
    symbols = tuple(sympy.Symbol(f"index_{seed}_{k}") for k in range(4))
    factor = random.Random(seed).randint(1, 4)
    x = instance.expr.xreplace(
        {
            **dict(zip(prior, symbols, strict=True)),
            sympy.I: factor * sympy.I,
        }
    )
    if not set(symbols).issubset(x.free_symbols):
        raise ValueError("External indices were not all renamed")

    def validate(answer):
        for values in itertools.product((1, 2), repeat=4):
            a, b, c, d = values
            observed = answer.subs(dict(zip(symbols, values, strict=True))).doit()
            expected = sympy.Rational(factor**4 * int(a == b and c == d), 16)
            if observed != expected and sympy.simplify(observed - expected) != 0:
                return False
        return True

    return x.doit, validate


def repeated(s):
    """Two passes through 160 conditions with different bodies in the same interpreter."""
    x = s.Symbol("index", real=True)
    output = hashlib.sha256()
    cases, points = 0, 0
    for rep in (1, 2):
        for k in range(-20, 20):
            a, b, c = x >= k, x < k + 3, x < k - 1
            for i, cond in enumerate((a & b, a | c, (a & b) | c, a & (x < k + 1))):
                first = rep * x + k + i
                other = k - rep * x - 1 - i
                result = s.Piecewise((first, cond), (other, True))
                cases += 1
                values = []
                for j in range(-3, 6):
                    v = k + j
                    truth = (0 <= j < 3, j >= 0 or j < -1, 0 <= j < 3 or j < -1, j == 0)[i]
                    want = rep * v + k + i if truth else k - rep * v - 1 - i
                    got = result.subs(x, v)
                    if got != want:
                        return {"failure": "boundary_value"}
                    values.append(int(got))
                    points += 1
                record = [s.srepr(result), values]
                output.update((json.dumps(record) + "\n").encode())
    return {"cases": cases, "points": points, "sha256": output.hexdigest()}


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    source = Path(sys.argv[2]).resolve()
    tag = sys.argv[3]
    seed = int(os.environ["PYTHONHASHSEED"])
    random.seed(seed)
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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import history_worker as h

    sys.path.insert(0, str(root))
    import sympy

    if Path(sympy.__file__).resolve() != root / "sympy/__init__.py":
        raise RuntimeError("Wrong source")
    if tag == "boundary":
        return repeated(sympy)
    if tag == "original":
        work, check = h.build(sympy, "14240", source, seed)
    elif tag in ("variant", "preflight"):
        work, check = variant(sympy, h.module(source / "sum.py"), seed)
    else:
        raise ValueError("Unexpected mode")
    if tag == "preflight":
        return {"passed": bool(check(work()))}
    start = time.perf_counter_ns()
    value = work()
    elapsed = time.perf_counter_ns() - start
    if not check(value):
        return {"failure": "invalid_output"}
    return {"ns": elapsed}


if __name__ == "__main__":
    try:
        result = run()
    except (Exception, SystemExit) as error:  # noqa: BLE001 - preserve worker failures
        traceback.print_exc(limit=3, file=sys.stderr)
        result = {"failure": type(error).__name__}
    print("RESULT " + json.dumps(result, allow_nan=False))
