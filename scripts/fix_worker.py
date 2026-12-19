"""One trusted, address-space-limited execution of a reviewed package snapshot."""

from __future__ import annotations

import collections
import collections.abc
import hashlib
import json
import math
import os
import random
import resource
import sys
import time
import traceback
from fractions import Fraction
from pathlib import Path


def series(s, tools, seed, *, variant, caller):
    recipe = json.loads(
        (Path(__file__).resolve().parents[1] / "manifests/series-input.json").read_text()
    )
    name, factor = "dt", 1
    if variant:
        name = f"coordinate_{seed}"
        factor = random.Random(seed).choice((0.25, 0.5, 1, 2, 4))
    x = s.Symbol(name, real=True)
    scale = s.Rational(factor)
    argument = tools.materialise(recipe, scale * x, s.sqrt(21))
    expected = [v * factor**i for i, v in enumerate(tools.coefficients(recipe))]

    def work():
        value = argument.expand() if caller else argument
        return s.series(value, x, 0, 8)

    def validate(answer):
        polynomial = answer.removeO().expand()
        return all(
            math.isclose(float(polynomial.coeff(x, j)), value, rel_tol=1e-9, abs_tol=1e-9)
            for j, value in enumerate(expected)
        )

    return work, validate


def guard_checks(s, seed):
    """Compare one-sided witnesses with a Fraction-based oracle, without cancellation."""
    from sympy.core.mul import _ks_nonzero

    x, y = s.symbols("x y", real=True)
    rng = random.Random(seed)
    counts = collections.Counter()
    for i in range(120):
        d = rng.choice((2, 3, 5, 7, 11, 13, 21))
        # Dyadic weights give exact, independently available rational values.
        a = b = Fraction()
        terms = []
        for j in range(1, 13):
            weight = Fraction(rng.choice((-1, 1)) * rng.randint(1, 100), 2 ** rng.randint(1, 10))
            literal = s.Float(float(weight))
            if i % 3 and j % 2:
                terms.append(literal * x**j * s.sqrt(d))
                b += weight
            else:
                terms.append(literal * x**j)
                a += weight
        expression = s.Add(*terms)
        if i % 2:
            # Deliberately zero at one, typically nonzero at other points.
            expression = s.Add(
                expression,
                -s.Rational(a.numerator, a.denominator),
                -s.Rational(b.numerator, b.denominator) * s.sqrt(d),
                evaluate=False,
            )
            a = b = Fraction()
        true = a * a != b * b * d
        result = bool(_ks_nonzero(expression, x))
        counts["generated"] += 1
        counts["nonzero"] += true
        counts["accepted"] += result
        counts["incorrect"] += result and not true
    z = sum(s.Float(0.25) * x**j for j in range(1, 15))
    fallback = (
        s.S.Zero,
        x,
        x + s.Float(1.0),
        z + y,
        z + s.sin(x),
        z + s.sqrt(x),
        z + x**65,
        z + 1 / x,
        z + s.sqrt(2) + s.sqrt(3),
        z + s.sqrt(65537),
        z + s.Integer(2) ** 300,
        z + s.Float("1e200"),
        z + s.Float("3.2", 100),
        sum(x**j for j in range(1, 15)),
        z + s.Symbol("nc", commutative=False),
        s.Add(*([z] * 100), evaluate=False),
    )
    counts["outside"] = len(fallback)
    counts["unexpected"] = sum(bool(_ks_nonzero(t, x)) for t in fallback)
    return dict(counts)


def run():
    if not __debug__:
        raise RuntimeError("Enable test assertions")
    cap = 1024**3
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    root, folder = (Path(p).resolve() for p in sys.argv[1:3])
    issue, mode, role, test = sys.argv[3:]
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
    import loop_worker as loop

    sys.path.insert(0, str(root))
    try:
        import sympy as s
    except Exception as err:  # noqa: BLE001 - keep package import failures distinct
        return {"failure": "import:" + type(err).__name__}
    if Path(s.__file__).resolve() != root / "sympy/__init__.py":
        raise RuntimeError("Unexpected import location")

    if mode in ("panel", "maintainer", "naive"):
        name, fn = test.split("::")
        target = (folder / name).resolve()
        if not (
            target.is_relative_to(folder / "sympy")
            and target.name.startswith("test_")
            and fn.startswith("test_")
        ):
            raise ValueError("Test identifier outside the selected package")
        try:
            module = h.module(target)
            check = getattr(module, fn)
        except Exception as err:  # noqa: BLE001
            traceback.print_exc(limit=2)
            return {"failure": "module:" + type(err).__name__}
        check()
        return {"passed": True}

    if mode == "oracle":
        return guard_checks(s, seed)
    if mode not in ("original", "variant"):
        raise ValueError("Unknown trial type")
    variant = mode == "variant"
    if issue == "14240":
        work, check = (
            loop.variant(s, h.module(folder / "sum.py"), seed)
            if variant
            else h.build(s, issue, folder, seed)
        )
    elif issue == "19534":
        work, check = series(s, h, seed, variant=variant, caller=role == "caller")
    else:
        raise ValueError("Unexpected issue")
    begin = time.perf_counter_ns()
    value = work()
    duration = time.perf_counter_ns() - begin
    if not check(value):
        return {"failure": "invalid_output"}
    result = {"ns": duration}
    if issue == "19534":
        result.update(
            representation=hashlib.sha256(s.srepr(value).encode()).hexdigest(),
            order=s.srepr(value.getO()),
        )
    return result


if __name__ == "__main__":
    try:
        evidence = run()
    except (Exception, SystemExit) as error:  # noqa: BLE001 - retain the observable error class
        traceback.print_exc(limit=4, file=sys.stderr)
        evidence = {"failure": type(error).__name__}
    print("RESULT " + json.dumps(evidence, allow_nan=False))
