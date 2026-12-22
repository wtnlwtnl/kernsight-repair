"""Evaluate the two Rust reexport edits separately from the exhaustive subset study."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from queue import SimpleQueue
from tempfile import TemporaryDirectory

from assets import TARGET, sha256
from build_all import inspect_page, pack, prepare_lab, store_json
from measure import details, system
from measure_all import KEYS, check_build, prepare_compiler, record_one
from rerun import stamp
from revisions import RESOURCES, archive, edited, mark, select
from rewrite import change, patch
from runner import fresh
from trees import fingerprint, inputs_tree, scope
from workloads import prefetch, prepare

from quartets import STUDY
from records import ROOT, check
from reexport_cases import AUX, BASE, EDITS, HERE, ORIGINAL, PRIMARY, TARGETS, VERSIONS, cases, digest

LOCK = HERE / "inputs.json"


def read(path):
    return json.loads(path.read_bytes())


def source_lock(folder):
    for name in ("src.tgz", "backtrace.tgz"):
        check(sha256(folder / name) == RESOURCES[name]["sha256"], "source input")
    original, source = archive(folder / "src.tgz", TARGETS)
    back, _ = archive(folder / "backtrace.tgz", [], prefix="library/backtrace/")
    compiled = {k: v for k, v in original.items() if scope(k)} | back
    known = read(BASE / "trees.json")["variants"]["1111"]
    check(
        fingerprint(original) == known["content"] and fingerprint(compiled) == known["compiled"],
        "wrong W",
    )
    variants = {}
    for label in EDITS:
        files = change(source, label)
        changed = sorted(k for k in files if files[k] != source[k])
        variants[label] = dict(
            label=label,
            base=known["compiled"],
            files={k: digest(files[k]) for k in changed},
            tree=fingerprint(edited(compiled, TARGETS, files)),
            content=fingerprint(edited(original, TARGETS, files)),
        )
    for name in ("borrow", "tail"):
        check(patch(source, name) == (HERE / (name + ".patch")).read_bytes(), "patch")
    check(
        change(change(source, "borrow"), "tail")
        == change(change(source, "tail"), "borrow")
        == change(source, PRIMARY),
        "inconsistent joint edit",
    )
    return dict(
        original={k: digest(v) for k, v in source.items()},
        edits=variants,
        patches={k: sha256(HERE / (k + ".patch")) for k in ("borrow", "tail")},
        examples={c.name: c.inputs() for c in cases()},
    )


def select_edit(lab, label):
    if label in ORIGINAL:
        return select(lab, label)
    lock = read(LOCK)
    expected = lock["edits"][label]
    # Both edited source files are part of B. The original selector resets them together.
    old = select(lab, "1111")
    check(old["tree"] == expected["base"], "wrong basis")
    root = lab / "source"
    base = {k: (root / k).read_bytes() for k in TARGETS}
    check({k: digest(v) for k, v in base.items()} == lock["original"], "unexpected contents")
    altered = change(base, label)
    edits = {k: digest(v) for k, v in altered.items() if v != base[k]}
    check(edits == expected["files"], "different implementation")
    for k in edits:
        f = root / k
        check(not f.is_symlink() and f.resolve().is_relative_to(root), "external path")
        f.write_bytes(altered[k])
    check(fingerprint(inputs_tree(root)) == expected["tree"], "compiler contents")
    return dict(**expected, touched=sorted(edits))


def audit_build(record, label, *, reference=BASE):
    if label in ORIGINAL:
        check_build(record, label)
        initial = read(reference / "builds" / (label + ".json"))
        check(initial["binaries"] == record["binaries"], "new build differs from #162859 study")
    else:
        ref = read(LOCK)["edits"][label]
        check(all(record["source"][k] == v for k, v in ref.items()), "edited source mismatch")


def trial(root, working, env, example):
    outcomes = []
    steps = list(example.commands())
    for tool, args, blob in steps:
        name = working / args[-1]
        name.write_bytes(blob)
        p = subprocess.run(
            [root / "sysroot/bin" / tool, *args],
            cwd=working,
            env=env,
            timeout=180,
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
        outcomes.append(dict(status=p.returncode, stdout=digest(p.stdout), stderr=digest(p.stderr)))
        if p.returncode:
            break
    row = dict(name=example.name, inputs=example.inputs(), outcomes=outcomes, document=None)
    if example.summary and not outcomes[-1]["status"]:
        page = working / f"doc/layer{len(steps) - 1}/index.html"
        result = inspect_page(page.read_text())
        row["document"] = {k: result[k] for k in ("entries", "summaries", "links")} | dict(
            index=sha256(page)
        )
    return row


def validation(lab, work, reference):
    for label in VERSIONS:
        target = work / "probes" / (label + ".json")
        record = read(work / "builds" / (label + ".json"))
        audit_build(record, label, reference=reference)
        if target.exists():
            check(read(target)["binaries"] == record["binaries"], "different validation")
            continue
        with fresh(lab / "examples") as root:
            prepare_compiler(
                lab,
                root,
                work / "packs",
                record,
                label,
                verify_source=partial(audit_build, reference=reference),
            )
            doc = dict(label=label, binaries=record["binaries"], started=stamp(), examples=[])
            for case in cases():
                with TemporaryDirectory(dir=root) as tmp:
                    doc["examples"].append(trial(root, Path(tmp), system(lab), case))
            check(details(root / "sysroot") == record["binaries"], "installation changed")
            doc["ended"] = stamp()
            store_json(target, doc)
            print(stamp(), label, len(doc["examples"]), "programs", flush=True)


def profile(lab, work, cores):
    sources = prepare(lab)
    todo = [(label, k) for label in EDITS for k in (sorted(KEYS) if label == PRIMARY else AUX)]
    check(len(todo) == 30, "primary and single-edit menu")
    random.Random("162859:chains").shuffle(todo)
    locks = {i: threading.Lock() for i in KEYS}
    ids = SimpleQueue()
    for c in cores:
        ids.put(c)

    def pin():
        os.sched_setaffinity(0, {ids.get()})

    def run(task):
        label, k = task
        with locks[k]:
            record_one(
                lab,
                work / "builds",
                work / "packs",
                work / "observations",
                label,
                k,
                sources,
                verify_source=audit_build,
            )

    with ThreadPoolExecutor(max_workers=len(cores), initializer=pin) as pool:
        list(pool.map(run, todo))


def run(lab, work, archives, phase, cores, reference):
    check(STUDY.event == 162859, "select #162859")
    check(len(set(cores)) == len(cores) and set(cores) <= os.sched_getaffinity(0), "unavailable CPU")
    check(
        all(not p.is_relative_to(ROOT) for p in (lab, work))
        and not lab.is_relative_to(work)
        and not work.is_relative_to(lab),
        "use separate external directories",
    )
    if phase == "lock":
        check(archives is not None and not LOCK.exists(), "need original archives and a new lock")
        store_json(LOCK, source_lock(archives))
        return
    for name in ("builds", "packs", "probes", "observations"):
        (work / name).mkdir(parents=True, exist_ok=True)
    if phase in ("all", "build"):
        os.sched_setaffinity(0, cores[:2])
        prepare_lab(lab, archives)
        check(source_lock(lab) == read(LOCK), "input lock")
        prepare(lab)
        for i, label in enumerate(VERSIONS):
            pack(
                lab, label, work / "builds", work / "packs", min(2, len(cores)), selector=select_edit
            )
            audit_build(read(work / "builds" / (label + ".json")), label, reference=reference)
            if i == 0:
                prefetch(lab, lab / "source/build" / TARGET / "stage0/bin/rustc")
    mark(lab)
    if phase in ("all", "probes"):
        os.sched_setaffinity(0, {cores[0]})
        validation(lab, work, reference)
    if phase in ("all", "profile"):
        os.sched_setaffinity(0, cores)
        profile(lab, work, cores)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--archives", type=Path)
    p.add_argument("--initial", type=Path, default=BASE)
    p.add_argument("--phase", choices=("lock", "build", "probes", "profile", "all"), default="all")
    p.add_argument("--cores", nargs="+", type=int, required=True)
    a = p.parse_args()
    run(
        a.lab.resolve(),
        a.work.resolve(),
        a.archives and a.archives.resolve(),
        a.phase,
        a.cores,
        a.initial.resolve(),
    )
