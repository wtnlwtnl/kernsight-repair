"""Draw distinct request IDs once and check the prefix of a frozen finite-roster trial."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from random import SystemRandom

from . import remaining, scope

VERSION = "fixed-complement-v1"


def load(path):
    ids = [scope.number(token) for (token,) in scope.records(path, ("request",))]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Supply distinct request identifiers for a fixed roster")
    return ids


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _digest(data):
    return hashlib.sha256(_encode(data)).hexdigest()


def _record(body):
    return {**body, "draw_sha256": _digest(body)}


def draw_once(ident, requests, path, screen, fixed, fresh):
    """The digest detects accidental edits. A replay cannot prove randomness or prevent retries."""
    ids = set(requests)
    if ids & fixed.tokens or len(requests) != len(ids):
        raise ValueError("The roster must exclude pilot requests and duplicates")
    n = fixed.design.n
    if n >= len(ids):
        raise ValueError(f"Need a roster of at least {n + 1} post-pilot requests")
    trial = remaining.design(n, len(ids) - n, remaining.obligations(fixed.rule))
    info = {
        "protocol": VERSION,
        "plan_sha256": ident,
        "pilot_sha256": _digest([asdict(r) for r in screen]),
        "sampling": "uniform without replacement from fixed rows",
        "target": "timing majorities on the unmeasured complement only",
        "sample_size": n,
        "remaining": trial.m,
        "columns": trial.columns,
        "votes_per_condition": trial.k,
        "crossing_size": trial.s,
        "timing_error_upper_bound": str(trial.error),
    }
    if path.is_symlink():
        raise ValueError("Choose a regular draw file")
    if not trial.possible:
        if fresh or path.exists():
            raise ValueError("This design cannot confirm any level")
        return trial, info
    if not path.exists():
        if fresh:
            raise ValueError("Save the draw after the pilot, before supplying confirmation rows")
        chosen = SystemRandom().sample(requests, n)
        record = _record({**info, "requests": chosen})
        with path.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, indent=2, allow_nan=False)
            stream.write("\n")
    else:
        record = json.loads(path.read_text(encoding="utf-8"))
        chosen = record.get("requests") if isinstance(record, dict) else None
        if (
            type(chosen) is not list
            or len(chosen) != n
            or any(type(i) is not int or i not in ids for i in chosen)
            or len(set(chosen)) != n
            or _encode(record) != _encode(_record({**info, "requests": chosen}))
        ):
            raise ValueError("Draw does not match the frozen protocol, roster and pilot")
    if [r.token for r in fresh] != chosen[: len(fresh)]:
        raise ValueError("Use exactly the saved requests, in order")
    return trial, record
