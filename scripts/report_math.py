"""Trusted mathematical workloads for the reported-change study (Python 3.8+)."""

from __future__ import annotations

import itertools
import json
import math
import operator
import random
from pathlib import Path

from history_worker import module


def finite_sum(api, source):
    benchmark = module(source / "sum.py")
    case = benchmark.TimeSum()
    case.setup()
    variables = (benchmark.ext11Pi, benchmark.ext21Pi, benchmark.ext31Pi, benchmark.ext41Pi)

    def valid(expr):
        for x in itertools.product((1, 2), repeat=4):
            a, b, c, d = x
            actual = expr.subs(dict(zip(variables, x))).doit()
            if api.simplify(actual - api.Rational(int(a == b and c == d), 16)) != 0:
                return False
        return True

    return case.expr.doit, valid


def solve(api, seed, symmetric):
    # The 14673 reproducer uses solve, despite the LUsolve title.
    def variable(i, j):
        a, b = sorted([i, j]) if symmetric else (i, j)
        return api.Symbol(f"a{a}{b}")

    m = api.Matrix(3, 3, variable)
    rhs = api.Matrix(3, 1, lambda i, j: api.Symbol(f"b{i}{j}"))

    def valid(ans):
        rng = random.Random(seed)
        for _ in range(3):
            x = [[rng.randint(1, 4) for j in range(3)] for i in range(3)]
            if symmetric:
                x = [[x[min(i, j)][max(i, j)] for j in range(3)] for i in range(3)]
            for i in range(3):
                x[i][i] += 10
            y = [rng.randint(-6, 7) for i in range(3)]
            sub = {m[i, j]: x[i][j] for i in range(3) for j in range(3)}
            sub.update({rhs[i, 0]: y[i] for i in range(3)})
            v = [complex(z.subs(sub).evalf(23)) for z in ans]
            if len(v) != 3 or not all(
                abs(sum(x[i][j] * v[j] for j in range(3)) - y[i]) < 1.0e-8 for i in range(3)
            ):
                return False
        return True

    return lambda: m.solve(rhs), valid


def spring(api):
    from sympy.physics import mechanics as me

    q, v = me.dynamicsymbols("q"), me.dynamicsymbols("q", 1)
    mass, k, b = api.symbols("m k b")
    inertial = me.ReferenceFrame("N")
    center = me.Point("P")
    center.set_vel(inertial, v * inertial.x)
    thing = me.Particle("Pa", center, mass)
    thing.potential_energy = k * q**2 / 2.0
    model = me.LagrangesMethod(
        me.Lagrangian(inertial, thing),
        [q],
        forcelist=[(center, -b * v * inertial.x)],
        frame=inertial,
    )
    return (
        model.form_lagranges_equations,
        lambda answer: (
            answer.shape == (1, 1)
            and api.simplify(answer[0] - mass * q.diff(me.dynamicsymbols._t, 2) - b * v - k * q)
            == 0
        ),
    )


def pendulum(api, seed, n):
    """Mass matrix of a moving cart carrying n planar links with absolute angles.

    Model specified by PyDy's n_link_pendulum_on_cart in SymPy #19199.
    All lengths, masses, and angles are symbolic during measurement.
    """
    from sympy.physics import mechanics as me

    angle = me.dynamicsymbols(f"q:{n + 1}")
    velocity = me.dynamicsymbols(f"u:{n + 1}")
    length = api.symbols(f"l:{n}")
    mass = api.symbols(f"m:{n + 1}")
    lab = me.ReferenceFrame("I")
    anchor = me.Point("O")
    anchor.set_vel(lab, 0)
    cart = anchor.locatenew("P0", angle[0] * lab.x)
    cart.set_vel(lab, velocity[0] * lab.x)
    particles = [me.Particle("Pa0", cart, mass[0])]
    g = api.Symbol("g")
    loads = [(cart, -mass[0] * g * lab.y)]
    last = cart
    for i in range(1, n + 1):
        rod = lab.orientnew(f"B{i - 1}", "Axis", [angle[i], lab.z])
        rod.set_ang_vel(lab, velocity[i] * lab.z)
        tip = last.locatenew(f"P{i}", length[i - 1] * rod.x)
        tip.v2pt_theory(last, lab, rod)
        particles.append(me.Particle(f"Pa{i}", tip, mass[i]))
        loads.append((tip, -mass[i] * g * lab.y))
        last = tip
    loads.append((cart, me.dynamicsymbols("F") * lab.x))
    equations = [angle[i].diff(me.dynamicsymbols._t) - velocity[i] for i in range(n + 1)]
    system = me.KanesMethod(lab, q_ind=angle, u_ind=velocity, kd_eqs=equations)
    system.kanes_equations(particles, loads)
    matrix = system.mass_matrix
    size = n + 1

    def valid(answer):
        if answer.shape != (size, size):
            return False
        # Evaluate at quarter turns. Compute the mass matrix independently
        # as a sum of weighted inner products of point velocity Jacobians.
        rng = random.Random(seed)
        for _ in range(2):
            m = [rng.randint(1, 4) for i in range(size)]
            ell = [rng.randint(1, 3) for i in range(n)]
            corners = [rng.randrange(4) for i in range(n)]
            coords = [(1, 0)] + [
                (ell[i] * [0, -1, 0, 1][k], ell[i] * [1, 0, -1, 0][k])
                for i, k in enumerate(corners)
            ]
            expected = [
                [
                    sum(m[max(i, j) :])
                    * (coords[i][0] * coords[j][0] + coords[i][1] * coords[j][1])
                    for j in range(size)
                ]
                for i in range(size)
            ]
            mapping = {mass[i]: api.Integer(m[i]) for i in range(size)}
            for i in range(n):
                mapping[length[i]] = api.Integer(ell[i])
                mapping[angle[i + 1]] = corners[i] * api.pi / 2
            values = answer.xreplace(mapping)
            for i in range(size):
                for j in range(size):
                    if n == 9:
                        goal = sum(expected[i][k] * expected[k][j] for k in range(size))
                        ok = values[i, j] == goal
                    else:
                        ok = sum(expected[i][k] * values[k, j] for k in range(size)) == int(i == j)
                    if not ok:
                        return False
        return True

    return lambda: matrix ** (2 if n == 9 else -1), valid


def bareiss(api, seed):
    # Upstream chooses positions with i <= n and j <= n before slicing
    # the first five, so the fourth-row-boundary position (4,0) is unused.
    x = api.Symbol("x")
    rows = [[x, 8, 10, 5], [10, 9, 3, 7], [5, 9, x, 0], [1, 8, x, x]]
    m = api.Matrix(rows)

    def valid(answer):
        rng = random.Random(seed)
        for v in [0, 1, -1, rng.randint(2, 6), rng.randint(7, 10)]:
            total = 0
            for p in itertools.permutations(range(4)):
                s = sum(p[i] > p[j] for i in range(4) for j in range(i + 1, 4))
                total += (-1) ** s * math.prod(
                    v if rows[i][p[i]] == x else rows[i][p[i]] for i in range(4)
                )
            if answer.subs({x: v}) != total:
                return False
        return True

    return lambda: m.det(method="bareiss"), valid


def expression(data, inputs, sqrt, absolute):
    ops = {
        "add": operator.add,
        "sub": operator.sub,
        "mul": operator.mul,
        "div": operator.truediv,
        "neg": operator.neg,
        "pow": operator.pow,
        "sqrt": sqrt,
        "Abs": absolute,
    }
    values = []
    for tag, *args in data:
        if tag == "value":
            v = args[0]
            if type(v) is not int or abs(v) > 16:
                raise ValueError("Unexpected scalar")
        elif tag in inputs:
            v = inputs[tag]
        else:
            v = ops[tag](*(values[j] for j in args))
        values.append(v)
    return values[-1]


def derivative(api, seed):
    data = json.loads(
        (Path(__file__).resolve().parents[1] / "manifests/diff-input.json").read_text()
    )
    inputs = {k: api.Symbol(k, real=True) for k in ("M", "chi", "xx0", "xx2")}
    f = expression(data, inputs, api.sqrt, api.Abs)

    def valid(answer):
        rng = random.Random(seed)
        for _ in range(3):
            p = {
                "M": rng.uniform(0.3, 0.7),
                "chi": rng.uniform(0.2, 0.7),
                "xx2": rng.uniform(0.8, 1.2),
                "xx0": rng.uniform(1.2, 1.8),
            }

            def difference(h, p=p):
                return expression(data, {**p, "xx0": p["xx0"] + h}, math.sqrt, abs)

            h = 1.0e-5
            expected = (difference(h) - difference(-h)) / (2 * h)
            got = float(answer.evalf(18, subs={inputs[k]: v for k, v in p.items()}))
            if not math.isclose(expected, got, rel_tol=2.0e-5, abs_tol=3.0e-6):
                return False
        return True

    return lambda: api.diff(f, inputs["xx0"]), valid


def workload(api, name, source, seed):
    if name == "sum":
        return finite_sum(api, source)
    if name in ("lu", "solve"):
        return solve(api, seed, name == "lu")
    if name == "spring":
        return spring(api)
    if name == "bareiss":
        return bareiss(api, seed)
    if name == "diff":
        return derivative(api, seed)
    if name in ("square", "inverse"):
        return pendulum(api, seed, 9 if name == "square" else 2)
    raise ValueError("Unknown mathematics workload")
