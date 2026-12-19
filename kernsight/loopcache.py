"""Preview a bounded, reviewed specialization of a loop in Python source.

This file only parses source and compiles syntax in memory. It makes no
purity, aliasing, compatibility or profitability guarantee. Do not evaluate
the proposal against untrusted source or unresolved runtime state.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import symtable
import textwrap

from .source_edits import Edit, decode, definitions

CACHE = "_ks_lru_cache"
STEP = "_ks_transform"
MODES = ("slice", "method", "delete")
DISALLOWED = (
    ast.Global,
    ast.Nonlocal,
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
    ast.Delete,
    ast.Break,
    ast.Continue,
    ast.Return,
    ast.Lambda,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.NamedExpr,
    ast.With,
    ast.AsyncWith,
    ast.AsyncFor,
    ast.Import,
    ast.ImportFrom,
)


def symbols(table):
    """Include globals referenced from nested comprehensions."""
    result = {s.get_name() for s in table.get_symbols() if s.is_referenced() and s.is_global()}
    for child in table.get_children():
        result.update(symbols(child))
    return result


def bound(fn):
    items = {a.arg for a in ast.walk(fn) if isinstance(a, ast.arg)}
    items.update(
        a.id for a in ast.walk(fn) if isinstance(a, ast.Name) and isinstance(a.ctx, ast.Store)
    )
    return items


def owned(tree, defn):
    def first(fn):
        return min([fn.lineno] + [x.lineno for x in fn.decorator_list])

    for owner in tree.body:
        if isinstance(owner, ast.ClassDef):
            options = owner.body
        else:
            options = (owner,)
        for node in options:
            if (
                isinstance(node, ast.FunctionDef)
                and node.name == defn.name
                and first(node) == defn.start
            ):
                return owner, node
    raise ValueError("Choose a top-level function or class method")


def parts(loop):
    if not (
        isinstance(loop, ast.For)
        and isinstance(loop.target, ast.Tuple)
        and all(isinstance(k, ast.Name) for k in loop.target.elts)
        and not loop.orelse
        and len(loop.body) == 2
        and isinstance(loop.body[0], ast.If)
        and isinstance(loop.body[1], ast.Expr)
    ):
        return None
    call = loop.body[-1].value
    if not (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.attr == "append"
        and len(call.args) == 1
        and not call.keywords
        and isinstance(call.args[0], ast.Tuple)
    ):
        return None
    fields = call.args[0].elts
    if not all(isinstance(f, (ast.Name, ast.Call)) for f in fields):
        return None
    derived = [f for f in fields if isinstance(f, ast.Call)]
    if len(derived) != 1:
        return None
    expr = derived[0]
    names = [item.id for item in loop.target.elts]
    if len(names) != len(set(names)):
        return None
    sources = {a.id for a in ast.walk(expr) if isinstance(a, ast.Name)} & set(names)
    if len(sources) != 1:
        return None
    key = sources.pop()
    simple = {x.id for x in fields if isinstance(x, ast.Name)}
    if key in simple or not simple or not simple.issubset(names):
        return None
    return key, expr, call.func.value.id


def visible_later(stmts, changed):
    """Conservatively check for use outside the proposed extraction.

    Ordinary assignments and loop targets shadow a previous local. For
    conditional blocks, never assume a later assignment definitely ran.
    """

    def reads(node):
        return any(
            isinstance(v, ast.Name) and v.id in changed and isinstance(v.ctx, ast.Load)
            for v in ast.walk(node)
        )

    for stmt in stmts:
        if isinstance(stmt, ast.For):
            if (
                reads(stmt.iter)
                or reads(stmt.target)
                or visible_later(stmt.body, changed - bound(stmt.target))
                or visible_later(stmt.orelse, changed)
            ):
                return True
        elif isinstance(stmt, ast.If):
            if (
                reads(stmt.test)
                or visible_later(stmt.body, changed)
                or visible_later(stmt.orelse, changed)
            ):
                return True
        elif isinstance(stmt, ast.AugAssign):
            if reads(stmt) or bound(stmt.target) & changed:
                return True
        elif reads(stmt):
            return True
        elif isinstance(stmt, ast.Assign):
            for item in stmt.targets:
                changed = changed - bound(item)
    return False


def helper(fn, loop, lines, path):
    layout = parts(loop)
    if layout is None:
        raise ValueError("Expected a tuple with one derived field")
    arg, expr, sink = layout
    guard, emit = loop.body
    if emit.lineno != emit.end_lineno or guard.end_lineno >= emit.lineno:
        raise ValueError("Expected a standalone single-line append")
    for piece in (guard, expr):
        for n in ast.walk(piece):
            if isinstance(n, DISALLOWED):
                raise TypeError("Unexpected transfer or scope change")
            if isinstance(n, ast.Name) and (
                n.id == sink
                or n.id in {"self", "cls", "super", "locals", "globals", "vars", "__class__"}
            ):
                raise ValueError("Possible hidden dependence on receiver or output list")
            if isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, ast.Store):
                if not isinstance(n, ast.Subscript) or not isinstance(n.value, ast.Name):
                    raise TypeError("Store through a reference")
                fresh = any(
                    isinstance(i, ast.Assign)
                    and isinstance(i.value, ast.Dict)
                    and i.lineno < n.lineno
                    and any(isinstance(t, ast.Name) and t.id == n.value.id for t in i.targets)
                    for i in ast.walk(guard)
                )
                if not fresh:
                    raise ValueError("Indirect write to a nonlocal container")
    lhs = bound(guard)
    if visible_later(fn.body[fn.body.index(loop) + 1 :], lhs):
        raise ValueError("Extracted local may be read after the loop")
    if arg not in {
        n.id for n in ast.walk(guard) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    }:
        raise ValueError("Guard does not depend on the proposed key")
    if lhs.intersection({v.id for v in loop.target.elts} - {arg}):
        raise ValueError("Cannot isolate writes to a different iteration input")
    if any(
        isinstance(v, ast.Name)
        and v.id in lhs
        and v.lineno < loop.lineno
        and isinstance(v.ctx, ast.Store)
        for v in ast.walk(fn)
    ):
        raise ValueError("Potential loop-carried state")
    # The names of module globals may denote stateful objects. These names
    # and calls need manual inspection, even if there are no lexical captures.
    body = textwrap.indent(
        textwrap.dedent("".join(lines[guard.lineno - 1 : emit.lineno - 1])), "    "
    )
    src = f"def {STEP}({arg}):\n{body}    return {ast.unparse(expr)}\n"
    table = symtable.symtable(src, path, "exec").get_children()[0]
    if symbols(table) & bound(fn):
        raise ValueError("The extraction would capture a function local")
    if any(k in symbols(table) for k in ("eval", "exec", "open", "print", "__import__")):
        raise ValueError("I/O or dynamic code in a proposed helper")
    return arg, expr, src


def propose(raw: bytes, path: str, symbol: str, mode="slice"):
    """Return an inert transformation or raise on ambiguous/unsupported inputs.

    'method' and 'delete' are experimental ablations, not production options.
    """
    if mode not in MODES:
        raise ValueError("Unknown ablation")
    d, _ = definitions(raw)
    if symbol not in d:
        raise ValueError("Definition absent or ambiguous")
    original, codec = decode(raw)
    if CACHE in original or STEP in original:
        raise ValueError("Helper name collision")
    tree = ast.parse(original)
    owner, fn = owned(tree, d[symbol])
    loops = [stmt for stmt in fn.body if parts(stmt)]
    if len(loops) != 1:
        raise ValueError("Expected one supported loop")
    loop = loops[0]
    lines = original.splitlines(keepends=True)
    key, expr, helper_text = helper(fn, loop, lines, path)
    guard, emit = loop.body
    line = lines[emit.lineno - 1]
    indent = " " * emit.col_offset
    if not line.startswith(indent) or line[len(indent) :].strip() != ast.get_source_segment(
        original, emit
    ):
        raise ValueError("Do not move inline comments or combined statements")
    deco = f"@{CACHE}(maxsize=128, typed=True)\n"
    support = f"from functools import lru_cache as {CACHE}\n\n"
    if mode == "method":
        lines.insert(fn.lineno - 1, " " * fn.col_offset + deco)
    elif mode == "slice":
        support += deco + helper_text + "\n\n"
        rawline = line.encode()
        call = f"{STEP}({key})".encode()
        changed = (rawline[: expr.col_offset] + call + rawline[expr.end_col_offset :]).decode()
        lines[guard.lineno - 1 : emit.end_lineno] = [changed]
    else:
        support = ""
        del lines[guard.lineno - 1 : emit.lineno - 1]
    anchor = min([owner.lineno] + [t.lineno for t in owner.decorator_list])
    lines.insert(anchor - 1, support)
    result = "".join(lines)
    updated = result.encode(codec)
    compile(updated, path, "exec", dont_inherit=True)
    diff = "".join(
        difflib.unified_diff(
            original.splitlines(True),
            result.splitlines(True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    )
    return Edit("loop-" + mode, path, symbol, hashlib.sha256(raw).hexdigest(), updated, diff)
