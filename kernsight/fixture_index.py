"""A source preview for two pinned revisions. No application code is executed."""

from __future__ import annotations

import ast
import hashlib
import inspect

SUPPORTED = {
    "5f8d10fce76d83fe4f5037a486a8ea9182dcb80ac1828baeccbd1e1ce8edff36": "early",
    "90be44a137230f3b3deaa1383868e9bcddb9324aed910325f091e4e5a6105a9f": "later",
}


class _FixturePrefixes:
    """Preserve the order of registrations even for non-lexical discovery."""

    def __init__(self, rows):
        self.rows = rows
        self.next_row = 0
        self.index = {}

    def lookup(self, rows, key, prefixes):
        if self.rows is not rows or len(rows) < self.next_row:
            self.__init__(rows)
        for i in range(self.next_row, len(rows)):
            self.index.setdefault(key(rows[i]), []).append(i)
        self.next_row = len(rows)
        positions = sorted(i for prefix in prefixes for i in self.index.get(prefix, ()))
        return [rows[i] for i in positions]

    def names(self, rows, nodeid):
        ends = [0]
        ends.extend(i for i in range(1, len(nodeid)) if nodeid[i] in ":/")
        if nodeid:
            ends.append(len(nodeid))
        items = self.lookup(rows, lambda row: row[0], (nodeid[:i] for i in ends))
        return [name for _, names in items for name in names]

    def definitions(self, rows, nodeid, split):
        parts = tuple(split(nodeid))
        keys = (parts[:i] for i in range(len(parts) + 1))
        return tuple(self.lookup(rows, lambda f: tuple(split(f.baseid)), keys))


def _function(cls, name):
    found = [f for f in cls.body if isinstance(f, ast.FunctionDef) and f.name == name]
    if len(found) != 1:
        raise ValueError("Unrecognized function")
    return found[0]


def _line(method, lines, code):
    found = [
        n for n in range(method.lineno - 1, method.end_lineno) if lines[n].rstrip("\r\n") == code
    ]
    if len(found) != 1:
        raise ValueError("Unrecognized registration path")
    return found[0]


def propose(source: bytes, mask: int) -> bytes:
    """Return an in-memory preview. Bits 1 and 2 are independent forward edits."""
    if type(mask) is not int or mask not in (1, 2, 3):
        raise ValueError("Choose the name index, definition index or both")
    if hashlib.sha256(source).hexdigest() not in SUPPORTED:
        raise ValueError("Expected a pinned, unmodified fixture manager")
    text = source.decode("utf-8")
    (cls,) = [
        f
        for f in ast.parse(text).body
        if isinstance(f, ast.ClassDef) and f.name == "FixtureManager"
    ]
    lines = text.splitlines(keepends=True)
    start = cls.lineno - 1
    insert = [(start, start, inspect.getsource(_FixturePrefixes).rstrip() + "\n\n\n")]
    init = _function(cls, "__init__")
    position = _line(
        init, lines, '        session.config.pluginmanager.register(self, "funcmanage")'
    )
    fields = ""
    if mask & 1:
        fields += "        self._auto_prefixes = _FixturePrefixes(self._nodeid_and_autousenames)\n"
        func = _function(cls, "_getautousenames")
        if not ast.get_docstring(func):
            raise ValueError("Missing autouse docstring")
        insert.append(
            (
                func.body[1].lineno - 1,
                func.end_lineno,
                "        return self._auto_prefixes.names(self._nodeid_and_autousenames, nodeid)\n",
            )
        )
    if mask & 2:
        fields += "        self._definition_prefixes = {}\n"
        end = (
            _line(
                _function(cls, "parsefactories"),
                lines,
                "                faclist.insert(i, fixture_def)",
            )
            + 1
        )
        insert.append((end, end, "                self._definition_prefixes.pop(name, None)\n"))
        line = _line(
            _function(cls, "getfixturedefs"),
            lines,
            "        return tuple(self._matchfactories(fixturedefs, nodeid))",
        )
        insert.append(
            (
                line,
                line + 1,
                (
                    "        index = self._definition_prefixes.get(argname)\n"
                    "        if index is None:\n"
                    "            index = self._definition_prefixes[argname] = _FixturePrefixes(fixturedefs)\n"
                    "        return index.definitions(fixturedefs, nodeid, nodes._splitnode)\n"
                ),
            )
        )
    insert.append((position, position, fields))
    for a, b, new in sorted(insert, reverse=True):
        lines[a:b] = [new]
    candidate = "".join(lines)
    compile(candidate, "candidate.py", "exec", dont_inherit=True)
    return candidate.encode("utf-8")
