"""Render a diff for an exact historical source file, without importing the project."""

from __future__ import annotations

import difflib
from hashlib import sha256

from . import choiceguard, fixture_index, fixture_names, loopcache, onepoint
from .source_edits import resolve

CHOICES = "1a29d04c4d2a0fc633b42d818ca1a7e5e1d45b6cc4407d81b8d7c50e8f6c8d03"
PIECEWISE = "4a651affd7ea5f75beae93222dff26d43b9c923d7dfbc6d9a165fb0fa32ae40a"
MULTIPLY = "d86010a992ff0b485e20e1f16e7072b26c711322d46a1a74c366d54ea7bb712d"
NAMES = {
    "28bf0b701c270a5e842eb78282138a46236b3980f08c1ec63fbab11be2bc66bf": "early",
    "5be63984f87c43fca7f831137d235dacf4c38865b1fc6075eb3f0880c0938480": "later",
}
REVISIONS = {
    "early": "0f918b1a9dd14a2d046d19be6ec239e8e2df4cb2",
    "later": "0d9e27a363c91f28e58e5825ff3b8f7ad8a5daee",
    "forms": "9a9620dda649dcdb685662bbd9cb409bfeff4214",
    "14240": "1c658e00ffa5cec777dd2d9f9453135ab55e75d0",
    "19534": "de62108d34a1265cc1b2b9c5155d6070b842b672",
}
INDEX = {"pytest-names": 1, "pytest-definitions": 2, "pytest-both": 3}
FORMS = {"django-" + role: role for role in choiceguard.ROLES[:3]}
TEMPLATES = {
    **dict.fromkeys(FORMS, (choiceguard.MODULE, {CHOICES: "forms"})),
    "sympy-cache": ("sympy/functions/elementary/piecewise.py", {PIECEWISE: "14240"}),
    "sympy-nonzero": ("sympy/core/mul.py", {MULTIPLY: "19534"}),
    "pytest-rename": ("src/_pytest/unittest.py", NAMES),
    **dict.fromkeys(INDEX, ("src/_pytest/fixtures.py", fixture_index.SUPPORTED)),
}


def preview(root, template):
    if template not in TEMPLATES:
        raise ValueError("Unknown historical edit")
    path, versions = TEMPLATES[template]
    source = resolve(root, path)
    if not source.is_file() or source.stat().st_size > 2_000_000:
        raise ValueError("Expected a regular historical source file")
    raw = source.read_bytes()
    expected = sha256(raw).hexdigest()
    if expected not in versions:
        raise ValueError(f"Unrecognized file for {template}. No edit prepared for {path}.")
    if template in FORMS:
        edit = choiceguard.propose(raw, path, FORMS[template], expected)
        updated = edit.restored
        limitation = "A guard can affect custom types. The primary timing trial abstained."
        report = "forms"
    elif template == "sympy-cache":
        updated = loopcache.propose(raw, path, "Piecewise.eval").restored
        limitation = "Review purity and key equality. The later maintainer test timed out."
        report = "fixes"
    elif template == "sympy-nonzero":
        updated = onepoint.propose(raw).restored
        limitation = "Missed the timing objective and failed the later maintainer test."
        report = "fixes"
    elif template == "pytest-rename":
        updated = fixture_names.propose(raw)
        limitation = "A plugin may observe the new names, and collisions are possible."
        report = "fixtures"
    else:
        updated = fixture_index.propose(raw, INDEX[template])
        limitation = (
            "Requires append-only registration. Private in-place changes can stale an index."
        )
        report = "fixture-index"
    if raw == updated:
        raise ValueError("Template made no change")
    diff = difflib.unified_diff(
        raw.decode("utf8").splitlines(keepends=True),
        updated.decode("utf8").splitlines(keepends=True),
        fromfile="a/" + path,
        tofile="b/" + path,
    )
    return {
        "status": "review_only",
        "template": template,
        "path": path,
        "reference_commit": REVISIONS[versions[expected]],
        "source_sha256": expected,
        "proposed_sha256": sha256(updated).hexdigest(),
        "limitation": limitation,
        "evidence": f"docs/{report}.md",
        "diff": "".join(diff),
    }
