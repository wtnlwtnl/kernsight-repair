"""Check Rust sources and freeze the local changes before any profile collection."""

from __future__ import annotations

import argparse
from pathlib import Path

from assets import sha256
from build_all import store_json
from revisions import RESOURCES, archive
from site_edit import FILES, NAMES, TIMED, edit, identity, lock, patch, read
from trees import fingerprint, scope

from indexed_history import LATER
from quartets import STUDY
from records import ROOT, check
from site_inputs import HERE, LABELS, fixtures, sha

RECORD = HERE / "inputs.json"


def plan(path):
    check(STUDY.event == 166613 and TIMED == LABELS, "rollup or versions")
    for p in ("src.tgz", "backtrace.tgz"):
        check(sha256(path / p) == RESOURCES[p]["sha256"], "archive digest")
    mapping, files = archive(path / "src.tgz", FILES)
    back, _ = archive(path / "backtrace.tgz", [], prefix="library/backtrace/")
    data = {k: v for k, v in mapping.items() if scope(k)} | back
    info = read(LATER / "trees.json")["variants"]["1111"]
    check(
        fingerprint(mapping) == info["content"] and fingerprint(data) == info["compiled"],
        "unrecognized whole",
    )
    record = lock(files, info["compiled"])
    record["fixture"] = {k: sha(v) for k, v in fixtures().items()}
    record["other_inputs"] = sha256(ROOT / "repair/indexed/inputs.json")
    patches = {}
    for label in NAMES:
        after = edit(files, label)
        changed = identity(after)
        record["builds"][label].update(
            tree=fingerprint(data | changed), content=fingerprint(mapping | changed), label=label
        )
        patches[label] = patch(files, after)
    return files, record, patches


def verify(path):
    files, record, patches = plan(path)
    check(read(RECORD) == record, "input lock")
    for label, body in patches.items():
        check((HERE / (label + ".patch")).read_bytes() == body, "different patch")
    return files, record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archives", type=Path)
    p.add_argument("--create", action="store_true")
    a = p.parse_args()
    if a.create:
        check(not RECORD.exists(), "refuse to replace lock")
        _, record, patches = plan(a.archives)
        for label, body in patches.items():
            with (HERE / (label + ".patch")).open("xb") as f:
                f.write(body)
        store_json(RECORD, record)
    else:
        verify(a.archives)
    print("checked", len(fixtures()), "fixtures and", len(NAMES), "builds")
