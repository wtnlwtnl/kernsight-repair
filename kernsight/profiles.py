"""Matched Python profile export and inert previews of narrowly scoped reverts.

The CLI reads JSON plus source files. It does not import the source. The
optional capture function is called by a trusted application on its own test.
Profile times guide ranking only. Measure unprofiled calls for verification.
"""

from __future__ import annotations

import cProfile
import hashlib
import json
import math
from dataclasses import asdict
from pathlib import Path

from .source_edits import propose, rank, resolve

FORMAT = "kernsight.profile.v1"


def hashes(root, files):
    if (
        not isinstance(files, (list, tuple))
        or not files
        or not all(isinstance(k, str) for k in files)
    ):
        raise ValueError("Provide a nonempty list of Python paths")
    if len(set(files)) != len(files):
        raise ValueError("Duplicate file")
    result = {}
    for k in sorted(files):
        p = resolve(root, k)
        if p.exists() and not p.is_file():
            raise ValueError(f"Not a regular file: {k}")
        result[k] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    return result


def capture(root: Path, files, request: str, call):
    """Profile a trusted zero-argument request supplied by the developer."""
    if not isinstance(request, str) or not request.strip():
        raise ValueError("Provide a common request label")
    root = root.resolve(strict=True)
    ids = hashes(root, files)
    profile = cProfile.Profile()
    value = profile.runcall(call)
    frames = []
    for entry in profile.getstats():
        code = entry.code
        if isinstance(code, str) or not Path(code.co_filename).is_absolute():
            continue
        path = Path(code.co_filename).resolve()
        if not path.is_relative_to(root):
            continue
        rel = path.relative_to(root).as_posix()
        if ids.get(rel) is not None:
            frames.append(
                [rel, code.co_firstlineno, code.co_name, entry.inlinetime, entry.totaltime]
            )
    if hashes(root, files) != ids:
        raise ValueError("Sources changed during profiling")
    return value, {"format": FORMAT, "request": request, "files": ids, "frames": sorted(frames)}


def read(root: Path, profile: Path):
    data = json.loads(profile.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("Expected a KernSight JSON profile")
    if not isinstance(data.get("request"), str) or not data["request"].strip():
        raise ValueError("Missing request identifier")
    files = data.get("files")
    if not isinstance(files, dict) or files != hashes(root, list(files)):
        raise ValueError("Snapshot hashes do not match this profile")
    if not isinstance(data.get("frames"), list):
        raise TypeError("Expected a frame list")
    for row in data["frames"]:
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError("Expected [path, line, name, self_s, cumulative_s]")
        name, line, symbol, own, total = row
        if (
            not isinstance(name, str)
            or not files.get(name)
            or type(line) is not int
            or line < 1
            or not isinstance(symbol, str)
            or not symbol
            or not all(
                type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in (own, total)
            )
            or own > total + 1e-12
        ):
            raise ValueError("Invalid frame or timing")
    return data


def preview(previous, current, before, after, *, loop_cache=False):
    a, b = read(previous, before), read(current, after)
    if a["request"] != b["request"]:
        raise ValueError("Use the same request on both versions")
    if a["files"].keys() != b["files"].keys():
        raise ValueError("Missing candidates in one of the snapshots")
    files = [k for k, v in b["files"].items() if v != a["files"][k]]
    ranked = rank(previous, current, files, a["frames"], b["frames"])
    result = {
        "request": a["request"],
        "changed_files": files,
        "status": "abstain",
        "applied": False,
        "ranking": [{**asdict(item), "increase": item.increase} for item in ranked],
        "candidate": None,
    }
    if ranked:
        if loop_cache:
            from . import loopcache

            path = ranked[0].path
            result["requires_review"] = [
                "pure computation with no changes to inputs or hidden state",
                "hashable immutable keys and reusable immutable results",
                "no reliance on object identity or lifetime beyond the request",
            ]
            try:
                patch = loopcache.propose(
                    resolve(current, path).read_bytes(), path, ranked[0].symbol
                )
            except (TypeError, ValueError) as error:
                result["reason"] = str(error)
                patch = None
        else:
            patch = propose(previous, current, ranked[0])
        if patch:
            result.update(
                status="replay_required",
                candidate={
                    "scope": patch.scope,
                    "path": patch.path,
                    "symbol": patch.symbol,
                    "current_sha256": patch.expected,
                    "proposed_sha256": hashlib.sha256(patch.restored).hexdigest(),
                    "diff": patch.preview,
                },
            )
    if (
        hashes(previous, list(a["files"])) != a["files"]
        or hashes(current, list(b["files"])) != b["files"]
    ):
        raise ValueError("Source changed during preview")
    return result
