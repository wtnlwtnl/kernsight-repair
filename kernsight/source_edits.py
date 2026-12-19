"""Propose minimal Python restorations without importing or modifying user code.

A proposal is an inert edit. Validation and rollback require a separate,
isolated execution environment. Profiles use project-relative paths.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import io
import math
import tokenize
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class Definition:
    start: int
    end: int
    syntax: str
    signature: str
    name: str


@dataclass(frozen=True)
class Candidate:
    path: str
    symbol: str
    start: int
    previous_seconds: float
    current_seconds: float
    compatible: bool

    @property
    def increase(self):
        return self.current_seconds - self.previous_seconds


@dataclass(frozen=True)
class Edit:
    scope: str
    path: str
    symbol: str
    expected: str
    restored: bytes
    preview: str


def resolve(root: Path, name: str):
    p = PurePosixPath(name)
    if (
        not name
        or p.is_absolute()
        or ".." in p.parts
        or "\\" in name
        or p.suffix != ".py"
        or any(ord(c) < 32 for c in name)
        or p.as_posix() != name
    ):
        raise ValueError("Only normal relative Python paths are allowed")
    root = root.resolve(strict=True)
    path = root
    for segment in p.parts:
        path = path / segment
        if path.is_symlink():
            raise ValueError("Symlinks are not source paths")
    if not path.resolve().is_relative_to(root):
        raise ValueError("Source escapes its root")
    return path


def decode(raw: bytes):
    codec, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    return raw.decode(codec), codec


def definitions(raw):
    """Index unique qualified functions. Ambiguous overloads are excluded."""
    tree = ast.parse(raw)
    entries = defaultdict(list)

    def walk(node, prefix):
        for item in ast.iter_child_nodes(node):
            if isinstance(item, ast.ClassDef):
                walk(item, prefix + item.name + ".")
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                key = prefix + item.name
                start = min([item.lineno] + [d.lineno for d in item.decorator_list])
                signature = repr(
                    (
                        type(item).__name__,
                        ast.dump(item.args),
                        tuple(ast.dump(d) for d in item.decorator_list),
                        tuple(ast.dump(v) for v in getattr(item, "type_params", ())),
                    )
                )
                entries[key].append(
                    Definition(start, item.end_lineno, ast.dump(item), signature, item.name)
                )
                walk(item, key + ".<locals>.")
            else:
                walk(item, prefix)

    walk(tree, "")
    return {k: v[0] for k, v in entries.items() if len(v) == 1}, {
        k for k, v in entries.items() if len(v) > 1
    }


def differences(previous: Path, current: Path, files):
    for name in sorted(set(files)):
        prior = resolve(previous, name)
        present = resolve(current, name)
        if not present.is_file():
            continue
        a = prior.read_bytes() if prior.is_file() else b""
        b = present.read_bytes()
        if a == b:
            continue
        old, ambiguous = definitions(a)
        new, _ = definitions(b)
        for key, v in new.items():
            if key in ambiguous or key in old and old[key].syntax == v.syntax:
                continue
            yield name, key, old.get(key), v


def counters(frames):
    times = defaultdict(float)
    for path, line, name, own, total in frames:
        if (
            not isinstance(line, int)
            or line < 0
            or not all(math.isfinite(x) and x >= 0 for x in (own, total))
        ):
            raise ValueError("Invalid profile counters")
        times[path, line, name] += total
    return times


def rank(previous, current, files, before, after):
    """Return directly changed, active definitions in decreasing excess time."""
    a, b = counters(before), counters(after)
    items = []
    for path, key, old, new in differences(previous, current, files):
        t0 = 0 if old is None else a[path, old.start, old.name]
        t1 = b[path, new.start, new.name]
        if t1 <= t0:
            continue
        compatible = old is not None and old.signature == new.signature
        items.append(Candidate(path, key, new.start, t0, t1, compatible))
    return sorted(items, key=lambda r: (-r.increase, r.path, r.symbol, r.start))


def propose(previous: Path, current: Path, target: Candidate):
    """Build one syntax-checked replacement in memory. No writes or execution."""
    prior = resolve(previous, target.path)
    present = resolve(current, target.path)
    if not prior.is_file() or not present.is_file():
        return None
    old, new = prior.read_bytes(), present.read_bytes()
    if old == new:
        return None
    previous_defs, ambiguous = definitions(old)
    current_defs, _ = definitions(new)
    a = previous_defs.get(target.symbol)
    b = current_defs.get(target.symbol)
    if (
        b is None
        or b.start != target.start
        or target.symbol in ambiguous
        or (a and a.syntax == b.syntax)
    ):
        raise ValueError("Selected definition differs from the recorded change")
    left, codec = decode(new)
    right, _ = decode(old)
    scope = "module"
    restored = old
    if a is not None and a.signature == b.signature:
        lhs = left.splitlines(keepends=True)
        rhs = right.splitlines(keepends=True)
        replacement = rhs[a.start - 1 : a.end]
        if len(lhs) > b.end and not replacement[-1].endswith(("\n", "\r")):
            replacement[-1] += "\n"
        right = "".join(lhs[: b.start - 1] + replacement + lhs[b.end :])
        try:
            restored = right.encode(codec)
            index, _ = definitions(restored)
        except (SyntaxError, UnicodeError):
            return None
        if target.symbol not in index or index[target.symbol].syntax != a.syntax:
            return None
        scope = "function"
    try:
        compile(restored, target.path, "exec", dont_inherit=True)
    except (ValueError, SyntaxError):
        return None
    diff = "".join(
        difflib.unified_diff(
            left.splitlines(keepends=True),
            right.splitlines(keepends=True),
            fromfile="a/" + target.path,
            tofile="b/" + target.path,
        )
    )
    return Edit(scope, target.path, target.symbol, hashlib.sha256(new).hexdigest(), restored, diff)


def stage(edit: Edit, overlay: Path):
    """Write one file in a caller-provided disposable copy, never mutate hard links."""
    path = resolve(overlay, edit.path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != edit.expected:
        raise ValueError("Candidate is stale")
    temp = path.with_name(path.name + ".replacement")
    with temp.open("xb") as f:
        f.write(edit.restored)
    temp.chmod(path.stat().st_mode & 0o777)
    temp.replace(path)
