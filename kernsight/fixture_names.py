"""A narrow, inert source edit for the two reviewed pytest fixture builders.

See docs/fixtures.md. Explicit names can be observed and can collide.
The function does not launch or install the proposed change.
"""

from __future__ import annotations

import ast

SYMBOL = "_make_xunit_fixture"
MARK = "@pytest.fixture(scope=scope, autouse=True)"
PATCH = """@pytest.fixture(
        scope=scope,
        autouse=True,
        name="_ks_{}_{}_{}".format(setup_name, obj.__module__, obj.__qualname__),
    )"""


def propose(src: bytes) -> bytes:
    text = src.decode("utf-8")
    module = ast.parse(text)
    matches = [
        node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == SYMBOL
    ]
    if len(matches) != 1:
        raise ValueError("Expected one fixture builder")
    node = matches[0]
    if (
        [x.arg for x in node.args.args]
        != ["obj", "setup_name", "teardown_name", "scope", "pass_self"]
        or node.decorator_list
        or node.args.vararg
        or node.args.kwarg
        or node.args.kwonlyargs
        or node.args.posonlyargs
    ):
        raise ValueError("Unreviewed fixture builder signature")
    candidates = [c for c in node.body if isinstance(c, ast.FunctionDef) and c.name == "fixture"]
    if len(candidates) != 1 or len(candidates[0].decorator_list) != 1:
        raise ValueError("Expected one generated fixture and one decorator")
    mark = candidates[0].decorator_list[0]
    lines = text.splitlines(keepends=True)
    row = lines[mark.lineno - 1]
    if mark.end_lineno != mark.lineno or row.rstrip("\r\n") != "    " + MARK:
        raise ValueError("Unexpected fixture declaration")
    ending = "\r\n" if row.endswith("\r\n") else "\n"
    lines[mark.lineno - 1] = "    " + PATCH.replace("\n", ending) + ending
    updated = "".join(lines)
    compile(updated, "candidate.py", "exec", dont_inherit=True)
    return updated.encode("utf-8")
