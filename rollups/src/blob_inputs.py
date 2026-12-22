"""Prespecified data sizes for the include-blob follow-up, independent of any build."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from records import ROOT, check

HERE = ROOT / "replication/blob"
PREVIOUS = ROOT / "replication/small/observations"
ROLES = ("m163108", "m163107", "w", "p", "m163083")
NAME = "include-blob"
UNIT = 1 << 20
SETTINGS = {f"b{b}-t{t}": (b, t, "ascii") for b in (0, 15, 30) for t in (0, 15, 30)}
SETTINGS["utf8"] = 30, 30, "utf8"
ORIGINAL = "b30-t30"
EMPTY = "b0-t0"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def original(role, location: Path = PREVIOUS):
    check(role in ROLES, "unknown compiler")
    arc = json.loads((location / f"163111-{role}-243.json").read_bytes())
    check(
        arc["role"] == role
        and arc["cell"] == 243
        and arc["event"] == 163111
        and arc["input"] == NAME
        and arc["tool"] == "rustc",
        "wrong comparator",
    )
    return arc


def data(which, n):
    """The archived build.rs uses the half-open a..z range."""
    check(type(n) is int and n in (0, 15, 30), "size in MiB")
    unit = {
        "binary": bytes(range(256)),
        "ascii": b"abcdefghijklmnopqrstuvwxy",
        "utf8": "\u00e9".encode(),
    }[which]
    length = n * UNIT
    count, extra = divmod(length, len(unit))
    return count * unit + unit[:extra]


def hashes():
    return {
        f"{k}{n}": digest(data(k, n))
        for k in ("binary", "ascii", "utf8")
        for n in ((30,) if k == "utf8" else (0, 15, 30))
    }


def schedule(role):
    check(role in ROLES, "invalid role")
    # Specify order without depending on an RNG implementation.
    for rep in (1, 2, 3):
        for setting in sorted(
            SETTINGS, key=lambda name: digest(f"163111 {role} {rep} {name}".encode())
        ):
            yield rep, setting
