"""Lock two new compiler trees and run a dead-code differential probe on four snapshots."""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import sha256
from exercise import diagnostic_record
from measure import arguments, details, sample, system, workspace
from rerun import stamp
from suite import LOCK as ORIGINAL
from suite import patched
from trees import digest, fingerprint, verify_lab

from records import check

HERE = Path(__file__).resolve().parent
LOCK = HERE / "inputs.json"
SOURCE = "compiler/rustc_passes/src/dead.rs"
PATCH = HERE / "split.patch"
BASELINE = {"joint": "both", "split": "whole"}


def read(p):
    return json.loads(p.read_bytes())


def inputs(lab):
    root = lab / "unused-warnings.rs"
    orig = root.read_bytes()
    check(digest(orig) == read(ORIGINAL)["inputs"]["unused-warnings"]["sha256"], "alias input")
    src = b"#![allow(unused)]"
    check(orig.count(src) == 1 and orig.count(b"use foo as foo") == 20000, "unexpected imports")
    return {"blanket": orig, "imports": orig.replace(src, b"#![allow(unused_imports)]")}


def alter(lab, label):
    """Start with the exact old comparison and change only the visited set."""
    old = BASELINE[label]
    idx, edited = patched(lab, old, read(lab / "reference.json"))
    check(fingerprint(idx) == read(ORIGINAL)["builds"][old]["tree"], "baseline tree")
    original = (lab / "source" / SOURCE).read_bytes()
    check(SOURCE not in edited and digest(original) == idx[SOURCE], "liveness source")
    with TemporaryDirectory(dir=lab) as tmp:
        p = Path(tmp) / SOURCE
        p.parent.mkdir(parents=True)
        p.write_bytes(original)
        subprocess.run(
            ["git", "apply", "--whitespace=error"], cwd=tmp, input=PATCH.read_bytes(), check=True
        )
        check([x for x in Path(tmp).rglob("*") if x.is_file()] == [p], "patch touches extra files")
        edited[SOURCE] = p.read_bytes()
        idx[SOURCE] = sha256(p)
    return idx, edited


def lock(lab):
    ui = lab / "source/tests/ui"
    chosen = []
    for src in sorted(ui.rglob("*.rs")):
        name = src.relative_to(ui).as_posix()
        if (
            src.is_file()
            and not src.is_symlink()
            and re.search("dead[-_]code|(?:^|/)derives?/", name, re.I)
        ):
            chosen.append(dict(name=name, sha256=sha256(src)))
    check(len(chosen) == 241, "dead code suite size")
    original = read(ORIGINAL)
    builds = {}
    for label, old in BASELINE.items():
        idx, edited = alter(lab, label)
        builds[label] = dict(
            tree=fingerprint(idx),
            previous=old,
            previous_tree=original["builds"][old]["tree"],
            files={k: idx[k] for k in sorted(edited)},
        )
    overlap = sorted({x["name"] for x in chosen} & {x["name"] for x in original["ui"]})
    return dict(
        version=1,
        original=sha256(ORIGINAL),
        before=sha256(lab / "source" / SOURCE),
        patch=sha256(PATCH),
        ui=chosen,
        overlap=overlap,
        builds=builds,
        aliases={k: digest(v) for k, v in inputs(lab).items()},
        arguments=arguments("unused"),
    )


def store(output, label, result):
    output.mkdir(exist_ok=True, parents=True)
    path = output / (label + ".json")
    check(not path.exists(), "retain the original data")
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    tmp.replace(path)


def collect(lab, output, label):
    check(label in ("whole", "both", "joint", "split"), "unknown version")
    check(not (output / (label + ".json")).exists(), "data already collected")
    spec = read(LOCK)
    source = inputs(lab)
    check(spec["aliases"] == {k: digest(v) for k, v in source.items()}, "alias hashes")
    check(spec["arguments"] == arguments("unused"), "invocation mismatch")
    env = system(lab)
    compiler = lab / "repair-frozen"
    rustc = compiler / "bin/rustc"
    before = details(compiler)
    print(stamp(), label, before["driver"], flush=True)
    data = dict(
        label=label,
        started=stamp(),
        binaries=before,
        cores=sorted(os.sched_getaffinity(0)),
        settings=sha256(LOCK),
        runs=[],
    )
    with workspace(lab / "liveness-probe") as root:
        data["tests"] = [diagnostic_record(lab, root, env, rustc, item) for item in spec["ui"]]
        print(stamp(), label, "diagnostic probes", len(data["tests"]), flush=True)
        order = [(k, r) for r in range(1, 4) for k in ("blanket", "imports")]
        random.Random("liveness:" + label).shuffle(order)
        for pos, (which, rep) in enumerate(order, 1):
            with workspace(root / "counter-data") as cwd:
                (cwd / "unused-warnings.rs").write_bytes(source[which])
                started = stamp()
                status, ir = sample("unused", lab, rustc.parent, env, cwd)
                ended = stamp()
                data["runs"].append(
                    dict(
                        input=which,
                        repeat=rep,
                        position=pos,
                        status=status,
                        instructions=ir,
                        started=started,
                        ended=ended,
                    )
                )
                print(ended, label, which, rep, status, ir, flush=True)
    data["ended"] = stamp()
    check(details(compiler) == before, "compiler changed during evaluation")
    store(output, label, data)
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lab", type=Path)
    ap.add_argument("--lock", action="store_true")
    ap.add_argument("--label", choices=("whole", "both", "joint", "split"))
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    lab = a.lab.resolve()
    verify_lab(lab)
    if a.lock:
        obj = lock(lab)
        dest = a.output or LOCK
        dest.write_text(json.dumps(obj, sort_keys=True, indent=2) + "\n")
        print(len(obj["ui"]), "diagnostics", len(obj["overlap"]), "overlap")
    else:
        check(a.output and a.label, "specify label and output")
        collect(lab, a.output.resolve(), a.label)
