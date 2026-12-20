"""Structural comparisons of public workflow files. No expressions are interpreted."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from typing import NamedTuple

import ci_timeouts as old
import yaml

KEY = "timeout-minutes"
SIMPLE = re.compile(rb"[ \t]*timeout-minutes:[ \t]*[1-9][0-9]*[ \t]*(?:#.*)?(?:\r?\n)?")
KINDS = ("add", "remove", "increase", "decrease")
MAX_BYTES = 2 << 20
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def digest(raw: bytes):
    return hashlib.sha256(raw).hexdigest()


def structural(node, seen, depth=0):
    """Canonicalize typed YAML nodes without constructing objects or following aliases."""
    if (
        node is None
        or depth > 96
        or id(node) in seen
        or not node.tag.startswith("tag:yaml.org,2002:")
    ):
        raise old.Unsupported("alias, tag or nesting")
    seen.add(id(node))
    if isinstance(node, yaml.ScalarNode):
        return (node.tag, node.value)
    if isinstance(node, yaml.SequenceNode):
        return [structural(item, seen, depth + 1) for item in node.value]
    if not isinstance(node, yaml.MappingNode):
        raise old.Unsupported("unsupported node")
    # Validate duplicates, merge keys and complex mapping keys before normalization.
    old.mapping(node)
    result = {}
    for k, v in node.value:
        structural(k, seen, depth + 1)
        result[k.value] = structural(v, seen, depth + 1)
    return result


def name_id(value):
    return digest(value.encode()) if value else ""


class Step(NamedTuple):
    limit: int | str | None
    identity: str
    name: str
    program: str


class Job(NamedTuple):
    limit: int
    skeleton: str
    name: str
    steps: tuple[Step, ...]


class File(NamedTuple):
    reduced: str
    jobs: dict[str, Job]


def literal(node):
    return (
        isinstance(node, yaml.ScalarNode)
        and node.tag == "tag:yaml.org,2002:int"
        and not node.style
        and re.fullmatch(r"[1-9][0-9]{0,8}", node.value)
    )


def minutes(step):
    if KEY not in step:
        return None
    v = step[KEY]
    if literal(v) and int(v.value) <= 360:
        return int(v.value)
    return "indirect-" + old.digest(structural(v, set()))


def capture(raw):
    """Return hashes and limits. An empty jobs map means no eligible explicit outer limit."""
    if len(raw) > MAX_BYTES:
        raise old.Unsupported("large file")
    text = raw.decode("utf-8-sig")
    node = yaml.compose(text, Loader=LOADER)
    cooked = structural(node, set())
    root = old.mapping(node)
    if "on" not in root or "jobs" not in root:
        raise old.Unsupported("workflow keys absent")
    jobs = old.mapping(root["jobs"])
    skip = set()
    selected = {}
    for key, job in jobs.items():
        try:
            layout = old.mapping(job)
            if KEY not in layout or not literal(layout[KEY]):
                continue
            steps = old.steps(layout)
            if not steps:
                continue
            seq = []
            for v in steps:
                program = old.program(v)
                if program is None or not old.plain(v.get("run", v.get("uses"))).strip():
                    raise old.Unsupported("ambiguous step")
                seq.append(
                    Step(
                        minutes(v),
                        name_id(old.identity(v, "id")),
                        name_id(old.identity(v, "name")),
                        program,
                    )
                )
            fields = cooked["jobs"][key]
            for step, entry in zip(steps, fields["steps"], strict=True):
                if KEY in entry:
                    entry.pop(KEY)
                    if literal(step[KEY]):
                        skip.add(step[KEY].start_mark.line)
            ident = old.identity(layout, "name") if "name" in layout else key
            selected[name_id(key)] = Job(
                int(layout[KEY].value), old.digest(fields), name_id(ident), tuple(seq)
            )
        except old.Unsupported:
            continue
    lines = raw.splitlines(keepends=True)
    stable = b"".join(
        b for index, b in enumerate(lines) if not (index in skip and SIMPLE.fullmatch(b))
    )
    return File(digest(stable), selected)


def safe_capture(raw):
    try:
        return capture(raw)
    except (
        yaml.YAMLError,
        old.Unsupported,
        UnicodeError,
        RecursionError,
        ValueError,
        OverflowError,
    ):
        return None


def joins(left, right):
    """Match unique literal IDs, then unique names unless the explicit IDs conflict."""
    a, b = set(range(len(left))), set(range(len(right)))
    for field in ("identity", "name"):
        x, y = ([getattr(s, field) for s in seq] for seq in (left, right))
        cx, cy = Counter(x), Counter(y)
        pos = {v: i for i, v in enumerate(y)}
        for i, v in enumerate(x):
            if not v or i not in a or cx[v] != 1 or cy[v] != 1:
                continue
            j = pos[v]
            if j not in b:
                continue
            first, second = left[i].identity, right[j].identity
            if first and second and first != second:
                continue
            a.remove(i)
            b.remove(j)
            yield i, j


def change(x, y, limit):
    if x == y or any(v is not None and (type(v) is not int or not 0 < v < limit) for v in (x, y)):
        return None
    if x is None:
        return "add"
    if y is None:
        return "remove"
    return "increase" if x < y else "decrease"


def compare(a: Job, b: Job):
    """Input jobs have matching keys and a stable, explicit enclosing timeout."""
    if a.limit != b.limit:
        raise ValueError("Job timeout has changed")
    weak = []
    for i, j in joins(a.steps, b.steps):
        s, t = a.steps[i], b.steps[j]
        name = change(s.limit, t.limit, a.limit)
        if name and s.program == t.program:
            weak.append([i, j, name, s.limit, t.limit])
    strict = []
    if a.skeleton == b.skeleton:
        if len(a.steps) != len(b.steps):
            raise ValueError("Inconsistent equal job skeleton")
        for i, (s, t) in enumerate(zip(a.steps, b.steps, strict=True)):
            if s.limit == t.limit:
                continue
            name = change(s.limit, t.limit, a.limit)
            if not name:
                return [], weak
            strict.append([i, name, s.limit, t.limit, s.name])
    return strict, weak
