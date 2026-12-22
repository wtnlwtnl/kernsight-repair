"""Compare two scan representations using the #166613 compiler and fixed earlier workloads."""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import SimpleQueue
from tempfile import TemporaryDirectory

from assets import sha256, unpack
from build_all import pack, store_json
from design import UI
from exercise import diagnostic_record
from measure import details, diagnostic, system, workspace
from measure_all import check_build, prepare_compiler, record_one
from rerun import stamp
from revisions import RESOURCES, archive, assemble, edited, mark, patches, select
from runner import BUNDLE, SUITE_DIGEST, resource
from runner import digest as directory_hash
from trees import digest, fingerprint, inputs_tree, scope
from workloads import prepare

from indexed_history import BACKGROUNDS, HERE, LATER, SPLITS, workloads
from quartets import STUDY
from records import ROOT, check

TARGET = "compiler/rustc_passes/src/dead.rs"
LOCK = HERE / "inputs.json"
PATCH = ROOT / "repair/liveness/split.patch"
LABELS = [x for group in BACKGROUNDS.values() for x in group]


def read(p):
    return json.loads(p.read_bytes())


def port():
    """Retarget only the unchanged context line that now also imports DefIdSet."""
    original = PATCH.read_bytes()
    old = b" use rustc_hir::def_id::{DefId, LocalDefId, LocalDefIdMap, LocalModId};"
    new = old.replace(b"DefId, ", b"DefId, DefIdSet, ", 1)
    check(original.count(old) == 1, "Split context")
    result = original.replace(old, new)

    def edits(s):
        return [r for r in s.splitlines() if r.startswith((b"+", b"-"))]

    check(edits(result) == edits(original), "changed patch body")
    return result


def modify(lab, old):
    with TemporaryDirectory(dir=lab) as path:
        f = Path(path) / TARGET
        f.parent.mkdir(parents=True)
        f.write_bytes(old)
        subprocess.run(["git", "apply", "--whitespace=error"], input=port(), check=True, cwd=path)
        check([k for k in Path(path).rglob("*") if k.is_file()] == [f], "unexpected changes")
        return f.read_bytes()


def lock(lab):
    mark(lab)
    meta = read(LATER / "trees.json")
    check(all(sha256(lab / k) == r["sha256"] for k, r in RESOURCES.items()), "archive digests")
    delta = patches(lab)
    start, old = archive(lab / "base.tgz", delta)
    finish, _ = archive(lab / "src.tgz", [])
    back, _ = archive(lab / "backtrace.tgz", [], prefix="library/backtrace/")
    compiled = {k: d for k, d in start.items() if scope(k)} | back
    check(
        fingerprint(start) == meta["parent_digest"] and fingerprint(finish) == meta["whole_digest"],
        "wrong releases",
    )
    ui = []
    for name, h in sorted(finish.items()):
        if name.startswith("tests/ui/") and name.endswith(".rs") and not h.startswith("link "):
            short = name.removeprefix("tests/ui/")
            if re.search("dead[-_]code|(?:^|/)derives?/", short, re.I):
                ui.append(dict(name=short, sha256=h))
    witness = next(x for x in ui if x["name"] == UI["B"])
    older = read(ROOT / "factorial/observations/A-111.json")["ui"]["B"]
    check(witness["sha256"] == older["sha256"], "witness changed")
    builds = {}
    for label, bits in SPLITS.items():
        existing = meta["variants"][bits]
        files = assemble(lab, delta, old, bits)
        check(fingerprint(edited(start, delta, files)) == existing["content"], "incorrect context")
        check(files[TARGET] == old[TARGET], "C still in background")
        files[TARGET] = modify(lab, files[TARGET])
        subset = {n: d for n, d in files.items() if scope(n)}
        builds[label] = dict(
            label=label,
            before=bits,
            previous=existing["compiled"],
            original=digest(old[TARGET]),
            edited=digest(files[TARGET]),
            content=fingerprint(edited(start, delta, files)),
            tree=fingerprint(edited(compiled, delta, subset)),
        )
    return dict(
        builds=builds,
        ui=ui,
        patch=sha256(PATCH),
        port=digest(port()),
        example=witness,
        inputs=sources(),
        earlier_suite=SUITE_DIGEST,
        later_suite=RESOURCES["suite.tgz"]["sha256"],
    )


def sources():
    original = read(ROOT / "repair/transfer/inputs.json")
    return read(LATER / "inputs.json") | {k: original[k] for k in ("unused-warnings", "issue-58319")}


def set_variant(lab, label):
    ref = read(LOCK)["builds"][label]
    rec = select(lab, ref["before"])
    check(rec["tree"] == ref["previous"], "background")
    file = lab / "source" / TARGET
    check(sha256(file) == ref["original"] and not file.is_symlink(), "unexpected original")
    new = modify(lab, file.read_bytes())
    check(digest(new) == ref["edited"], "edited bytes")
    file.write_bytes(new)
    check(fingerprint(inputs_tree(lab / "source")) == ref["tree"], "wrong compiler")
    return dict(**ref, touched=sorted(set(rec["touched"]) | {TARGET}))


def check_version(row, label):
    if label in SPLITS:
        record = read(LOCK)["builds"][label]
        check(all(row["source"][k] == v for k, v in record.items()), "Split provenance")
    else:
        check_build(row, label)


def prepare_older(lab, tar):
    prepare(lab)
    if tar is None:
        tar = resource(lab / "earlier.tgz", BUNDLE, SUITE_DIGEST)
    check(sha256(tar) == SUITE_DIGEST, "wrong perf source")
    wanted = {"unused-warnings", "issue-58319"}
    missing = {name for name in wanted if not (lab / "benchmarks" / name).is_dir()}
    if missing:

        def keep(parts):
            if (
                len(parts) > 4
                and parts[1:3] == ("collector", "compile-benchmarks")
                and parts[3] in missing
            ):
                return Path(*parts[3:])

        unpack(tar, lab / "benchmarks", keep)
    expected = sources()
    for name, h in expected.items():
        check(directory_hash(lab / "benchmarks" / name) == h, "input mismatch")
    return expected


def dirs(label, base, bins, work):
    if label in SPLITS:
        return work / "builds", work / "packs"
    return base, bins


def behavior(lab, base, bins, work, cpu):
    os.sched_setaffinity(0, {cpu})
    tests = read(LOCK)["ui"]
    select(lab, "1111")
    for label in LABELS:
        dest = work / "diagnostics" / (label + ".json")
        b, p = dirs(label, base, bins, work)
        info = read(b / (label + ".json"))
        check_version(info, label)
        if dest.exists():
            check(read(dest)["binaries"] == info["binaries"], "inconsistent tests")
            continue
        with workspace(lab / "scan-tests") as folder:
            prepare_compiler(lab, folder, p, info, label, verify_source=check_version)
            env = system(lab)
            compiler = folder / "sysroot/bin/rustc"
            result = dict(label=label, started=stamp(), cpu=cpu, binaries=info["binaries"])
            result["field"] = diagnostic(compiler, lab, env, folder, "B")
            result["tests"] = [diagnostic_record(lab, folder, env, compiler, x) for x in tests]
            check(
                details(folder / "sysroot", with_rustdoc=False) == info["binaries"],
                "diagnostic compiler",
            )
            result["ended"] = stamp()
            store_json(dest, result)
            print(stamp(), label, len(tests), "UI checks", flush=True)


def tasks():
    pairs = []
    for k, r in workloads().items():
        for label in LABELS:
            # Four of the six later builds already have profiles of all include-blob inputs.
            if label in SPLITS or r["benchmark"] != "include-blob":
                pairs.append((label, k))
    check(len(pairs) == 62, "profile menu")
    random.Random("166613:paired").shuffle(pairs)
    return pairs


def profiles(lab, base, bins, work, cores, tar):
    known = prepare_older(lab, tar)
    items = workloads()
    locks = {k: threading.Lock() for k in items}
    pool = SimpleQueue()
    for c in cores:
        pool.put(c)

    def affinity():
        os.sched_setaffinity(0, {pool.get()})

    def job(pair):
        label, cell = pair
        builds, packs = dirs(label, base, bins, work)
        with locks[cell]:
            record_one(
                lab,
                builds,
                packs,
                work / "observations",
                label,
                cell,
                known,
                tasks=items,
                verify_source=check_version,
            )

    with ThreadPoolExecutor(max_workers=len(cores), initializer=affinity) as executor:
        list(executor.map(job, tasks()))


def study(lab, base, bins, work, cores, phase, archive):
    check(STUDY.event == 166613, "set KSR_ROLLUP=166613")
    mark(lab)
    check(len(set(cores)) == len(cores) and set(cores) <= os.sched_getaffinity(0), "allowed cores")
    check(
        not work.is_relative_to(ROOT) and all(not work.is_relative_to(p) for p in (lab, base, bins)),
        "external output location",
    )
    if phase == "lock":
        check(lock(lab) == read(LOCK), "archived manifest")
        return
    for name in ("builds", "packs", "observations", "diagnostics"):
        (work / name).mkdir(exist_ok=True, parents=True)
    os.sched_setaffinity(0, set(cores))
    if phase in ("build", "all"):
        check(lock(lab) == read(LOCK), "manifest")
        for label in SPLITS:
            pack(lab, label, work / "builds", work / "packs", len(cores), selector=set_variant)
        select(lab, "1111")
    if phase in ("tests", "all"):
        behavior(lab, base, bins, work, cores[0])
    if phase in ("profile", "all"):
        os.sched_setaffinity(0, set(cores))
        profiles(lab, base, bins, work, cores, archive)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("lab", "builds", "packs", "output"):
        p.add_argument(key, type=Path)
    p.add_argument("--cores", type=int, nargs="+", required=True)
    p.add_argument("--earlier-suite", type=Path)
    p.add_argument("--phase", choices=("lock", "build", "tests", "profile", "all"), default="all")
    a = p.parse_args()
    study(
        a.lab.resolve(),
        a.builds.resolve(),
        a.packs.resolve(),
        a.output.resolve(),
        a.cores,
        a.phase,
        a.earlier_suite,
    )
