"""Inert preview of a one-sided shortcut for a specific series calculation.

Nonzero in the stored-rational model need not agree with a library's
floating-point simplification. A preview is only a proposal for review.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import inspect

from .source_edits import Edit, decode, definitions


def _ks_nonzero(value, symbol):
    """Recognize a nonzero polynomial at one point, interpreting stored floats exactly."""
    if not (symbol.is_Symbol and value.is_Add and value.is_commutative):
        return False
    from sympy import Float, Rational, S

    # Restrict to modest, single-variable expressions with constant radicals.
    replacements = {symbol: S.One}
    work = [value]
    radical = None
    nodes = 0
    while work:
        t = work.pop()
        nodes += 1
        if nodes > 512:
            return False
        if t.is_Rational:
            if t.p.bit_length() > 256 or t.q.bit_length() > 256:
                return False
            continue
        if t == symbol:
            continue
        if isinstance(t, Float):
            if abs(t._mpf_[2]) > 256 or t._prec > 256:
                return False
            replacements[t] = Rational(t)
        elif t.is_Add or t.is_Mul:
            work.extend(t.args)
        elif t.is_Pow:
            base, exponent = t.args
            if exponent.is_Integer and 0 < exponent <= 64 and base == symbol:
                continue
            if exponent is S.Half and base.is_Integer and 0 < base <= 65536:
                if radical is None:
                    radical = t
                if radical == t:
                    continue
            return False
        else:
            return False
    if nodes < 32 or len(replacements) == 1:
        return False
    v = value.xreplace(replacements).expand()
    if v.is_Rational:
        return v is not S.Zero
    if radical is None:
        return False
    b = v.coeff(radical)
    a = v - b * radical
    return a.is_Rational and b.is_Rational and a * a != b * b * radical.base


def propose(raw: bytes, path="sympy/core/mul.py", symbol="Mul._eval_nseries"):
    """Match the exact scope and statement before returning an unexecuted edit."""
    original, codec = decode(raw)
    guard = "_ks_nonzero"
    name = "_ks_residual"
    if guard in original or name in original:
        raise ValueError("Proposed identifiers already in use")
    index, _ = definitions(raw)
    definition = index.get(symbol)
    if definition is None:
        raise ValueError("Choose one unambiguous definition")
    owners = [n for n in ast.parse(raw).body if isinstance(n, ast.ClassDef) and n.name == "Mul"]
    (fn,) = [
        f
        for owner in owners
        for f in owner.body
        if isinstance(f, ast.FunctionDef)
        and f.lineno == definition.start
        and f.name == "_eval_nseries"
        and not f.decorator_list
    ]
    template = ast.parse(
        "def _eval_nseries(self,x,n,logx):\n"
        "    if (res-self).cancel() is not S.Zero:\n"
        "        res += Order(x**n,x)"
    ).body[0]
    if ast.dump(fn.args) != ast.dump(template.args):
        raise ValueError("Series parameters differ")
    check = [
        stmt
        for stmt in fn.body
        if isinstance(stmt, ast.If) and ast.dump(stmt) == ast.dump(template.body[0])
    ]
    if len(check) != 1:
        raise ValueError("Expected a single order-term check")
    predicate = check[0]
    lines = original.splitlines(keepends=True)
    first = predicate.lineno - 1
    indent = " " * predicate.col_offset
    if lines[first].rstrip("\n") != indent + "if (res - self).cancel() is not S.Zero:":
        raise ValueError("Do not move comments or multiline guards")
    lines[first] = (
        f"{indent}{name} = res - self\n"
        f"{indent}if {guard}({name}, x) or {name}.cancel() is not S.Zero:\n"
    )
    edited = "".join(lines) + "\n\n" + inspect.getsource(_ks_nonzero)
    data = edited.encode(codec)
    compile(data, path, "exec", dont_inherit=True)
    diff = "".join(
        difflib.unified_diff(
            original.splitlines(True),
            edited.splitlines(True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    )
    return Edit("onepoint", path, symbol, hashlib.sha256(raw).hexdigest(), data, diff)
