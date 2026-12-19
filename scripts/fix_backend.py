"""Prepare and verify exact case-level edits before executing trusted requests."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import replay_history as h

from kernsight import loopcache, onepoint
from kernsight import source_edits as e

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "manifests/fixes.json"
WORKER = HERE / "fix_worker.py"
CASES = json.loads(MANIFEST.read_text())
ROLES = {
    "14240": ("current", "local", "merged", "both"),
    "19534": ("current", "local", "merged", "caller"),
}
TIME = {"original": 300, "variant": 300, "panel": 60, "maintainer": 180, "naive": 180, "oracle": 60}
HELPER = "sympy/utilities/iterables.py"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def prepare(data, history, fetch=False):
    h.prepare(history, fetch)
    for case in CASES.values():
        for tag in ("base", "head"):
            sha = case[tag]
            h.obtain(data / (sha + ".tar.gz"), h.REPO + sha, case[tag + "_sha256"], fetch)


def read(root, path):
    return e.resolve(root, path).read_bytes()


def lines(raw, symbol):
    defs, ambiguous = e.definitions(raw)
    if symbol in ambiguous or symbol not in defs:
        raise ValueError("Expected a unique function definition")
    part = defs[symbol]
    body, codec = e.decode(raw)
    pieces = body.splitlines(True)
    return pieces[: part.start - 1], pieces[part.start - 1 : part.end], pieces[part.end :], codec


def backport(raw, upstream, path, symbol):
    """Only actual PR definitions. sift has a changed signature."""
    before, original, after, codec = lines(raw, symbol)
    _, change, _, _ = lines(upstream, symbol)
    if change == original:
        raise ValueError("No change")
    out = before + change + after
    content = "".join(out).encode(codec)
    if e.definitions(content)[0][symbol].syntax != e.definitions(upstream)[0][symbol].syntax:
        raise ValueError("Inexact transplant")
    compile(content, path, "exec", dont_inherit=True)
    patch = "".join(
        difflib.unified_diff(
            before + original + after, out, fromfile="a/" + path, tofile="b/" + path
        )
    )
    return e.Edit("pr", path, symbol, digest(raw), content, patch)


def signature(edit):
    return {
        "path": edit.path,
        "symbol": edit.symbol,
        "scope": edit.scope,
        "from": edit.expected,
        "to": digest(edit.restored),
        "diff": digest(edit.preview.encode()),
        "lines": sum(l.startswith(("+", "-")) for l in edit.preview.splitlines()[2:]),
    }


@contextmanager
def setup(data, history, issue, original):
    case = CASES[issue]
    path, symbol = case["module"], case["symbol"]
    installed = next(x for x in h.manifest()["cases"] if x["issue"] == issue)
    if original["case"] != issue:
        raise ValueError("Historical data for another case")
    with h.workspace(history, installed) as folders:
        if any(original[k] != v for k, v in h.design(folders).items()):
            raise ValueError("Changed original witness set or sources")
        root = folders["after"]
        roots = {"current": root, "caller": root}
        for tag in ("base", "head"):
            sha = case[tag]
            roots[tag] = root.parent / tag
            h.extract(data / (sha + ".tar.gz"), sha, roots[tag])
        testfile = case["test_module"]
        name = case["test"]
        if name in h.tests(roots["base"] / testfile) or name not in h.tests(
            roots["head"] / testfile
        ):
            raise ValueError("No new regression test")
        raw = read(root, path)
        if digest(raw) != original["edit"]["before_edit"]:
            raise ValueError("Unexpected edit origin")
        fn = lines(raw, symbol)[1]
        if fn != lines(read(roots["base"], path), symbol)[1]:
            raise ValueError("PR has a different base definition")
        head = read(roots["head"], path)
        patch = backport(raw, head, path, symbol)
        if issue == "14240":
            local = loopcache.propose(raw, path, "Piecewise.eval")
            helper = backport(read(root, HELPER), read(roots["head"], HELPER), HELPER, "sift")
            composition = backport(local.restored, head, path, symbol)
            edits = {
                "local": [local],
                "merged": [patch, helper],
                "both": [local, composition, helper],
                "naive": [patch],
            }
        elif issue == "19534":
            edits = {"local": [onepoint.propose(raw)], "merged": [patch]}
        else:
            raise ValueError("Unknown case")
        meta = {
            "base": digest("".join(fn).encode()),
            "test": digest(read(roots["head"], testfile)),
            "edits": {},
        }
        for label, steps in edits.items():
            target = root.parent / label
            shutil.copytree(root, target, copy_function=os.link)
            for edit in steps:
                e.stage(edit, target)
            roots[label] = target
            meta["edits"][label] = [signature(edit) for edit in steps]
        if read(root, path) != raw:
            raise RuntimeError("Unexpected control mutation")
        yield roots, meta, edits


def run(roots, history, issue, request, *, debug=False):
    group, _, seed, role, test = request
    root = roots[role]
    source = history.resolve()
    if group == "panel":
        source = roots["current"]
    if group in ("maintainer", "naive"):
        source = roots["head"]
    cmd = [
        sys.executable,
        "-B",
        "-s",
        "-P",
        "-W",
        "ignore",
        str(WORKER),
        str(root),
        str(source),
        issue,
        group,
        role,
        test,
    ]
    env = {
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "HOME": str(root.parent),
        "PYTHONHASHSEED": str(seed),
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    }
    try:
        p = subprocess.run(
            cmd,
            env=env,
            cwd=root.parent,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=TIME[group],
        )
    except subprocess.TimeoutExpired:
        return {"failure": "timeout"}
    if debug and p.stderr:
        print(p.stderr[-1000:], flush=True)
    output = p.stdout.splitlines()
    if p.returncode or not output or not output[-1].startswith("RESULT "):
        return {"failure": f"exit:{p.returncode}"}
    return json.loads(output[-1][7:])
