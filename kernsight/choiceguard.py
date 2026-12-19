"""Propose a review-only fast path for Django's first recursive choice normalizer.

The original fallback is retained. Scope is deliberately limited to the
pinned program shape. Type checks on application objects and module imports
make this a code review aid, not a general semantics-preserving rewrite.
"""

from __future__ import annotations

import ast
import difflib
import hashlib

from .source_edits import Edit, decode

MODULE = "django/utils/choices.py"
WIDGET = "django/forms/widgets.py"
ROLES = ("leaf", "pairs", "combined", "legacy")


def leaf(name):
    return (
        f"type({name}) is int or type({name}) is str or type({name}) is bytes "
        f"or isinstance({name}, Promise)"
    )


def prefix(mode):
    if mode not in ROLES[:3]:
        raise ValueError("Unknown guarded change")
    fragment = ""
    if mode in ("leaf", "combined"):
        fragment += f"    if {leaf('value')}:\n        return value\n"
    if mode in ("pairs", "combined"):
        fragment += f"""    if (
        type(value) is list
        and type(depth) is int
        and depth in (0, 1)
        and all(
            type(pair) is tuple
            and len(pair) == 2
            and ({leaf("pair[1]")})
            for pair in value
        )
    ):
        return [(k, v) for k, v in value]
"""
    return fragment


def insertion(tree):
    def take(nodes, test):
        vals = [n for n in nodes if test(n)]
        if len(vals) != 1:
            raise ValueError("Expected one matching normalization definition")
        return vals[0]

    take(
        tree.body,
        lambda n: (
            isinstance(n, ast.ImportFrom)
            and n.module == "django.utils.functional"
            and any(a.name == "Promise" and not a.asname for a in n.names)
        ),
    )
    fn = take(
        tree.body,
        lambda n: isinstance(n, ast.FunctionDef) and n.name == "normalize_choices",
    )
    a = fn.args
    if (
        fn.decorator_list
        or a.vararg
        or a.kwarg
        or a.posonlyargs
        or a.defaults
        or [v.arg for v in a.args] != ["value"]
        or [v.arg for v in a.kwonlyargs] != ["depth"]
        or not isinstance(a.kw_defaults[0], ast.Constant)
        or a.kw_defaults[0].value != 0
        or not ast.get_docstring(fn, clean=False)
        or len(fn.body) < 4
        or not isinstance(fn.body[1], ast.ImportFrom)
        or fn.body[1].module != "django.db.models.enums"
        or not isinstance(fn.body[2], ast.Match)
        or not isinstance(fn.body[3], ast.Try)
    ):
        raise ValueError("Changed normalizer requires a different review")
    return fn.body[0].end_lineno


def propose(raw: bytes, path: str, mode: str, expected: str):
    """Construct a diff only if the caller's reviewed source hash still matches."""
    if mode not in ROLES or path != (WIDGET if mode == "legacy" else MODULE):
        raise ValueError("Unknown normalizer experiment")
    actual = hashlib.sha256(raw).hexdigest()
    if expected != actual:
        raise ValueError("Reviewed choice normalizer is stale")
    text, codec = decode(raw)
    tree = ast.parse(text)
    if mode == "legacy":
        line = "        self._choices = normalize_choices(value)\n"
        if text.count(line) != 1:
            raise ValueError("Unexpected choice setter")
        updated = text.replace(line, "        self._choices = list(value)\n")
        symbol = "ChoiceWidget.choices"
    else:
        index = insertion(tree)
        lines = text.splitlines(keepends=True)
        lines.insert(index, prefix(mode))
        updated = "".join(lines)
        symbol = "normalize_choices"
    result = updated.encode(codec)
    compile(result, path, "exec", dont_inherit=True)
    diff = "".join(
        difflib.unified_diff(
            text.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    )
    return Edit(mode, path, symbol, actual, result, diff)
