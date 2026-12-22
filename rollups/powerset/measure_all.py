"""Measure a fixed input menu across the 16 source subsets and rebuild."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import SimpleQueue

from assets import sha256
from build_all import store_json
from measure import details
from rerun import stamp
from revisions import HERE, ORDER, REPEAT, mark
from runner import VERSION_CONTROLS, call, capture, env_for, fresh, measure
from workloads import menu, prepare

from quartets import STUDY
from records import check

KEYS = menu()
check(
    STUDY.main or all(not r["profile"].startswith("doc") for r in KEYS.values()),
    "control requires rustdoc",
)
GROUPS = ("core", "protect", "extended")
ORDERED = ORDER + [REPEAT]
TREES = json.loads((HERE / "trees.json").read_bytes())["variants"]


def schedule(labels, groups, keys):
    for group in GROUPS:
        if groups and group not in groups:
            continue
        for label in ORDERED:
            if labels and label not in labels:
                continue
            batch = [n for n, r in KEYS.items() if r["group"] == group and (not keys or n in keys)]
            random.Random(f"{STUDY.event}:" + label + ":" + group).shuffle(batch)
            for cell in batch:
                yield label, cell


def check_build(record, label):
    bits = "1111" if label == REPEAT else label
    status = record["source"]
    check(
        status["label"] == label
        and status["tree"] == TREES[bits]["compiled"]
        and status["content"] == TREES[bits]["content"],
        "unexpected source",
    )


def prepare_compiler(lab, root, bins, build, label, *, verify_source=check_build):
    verify_source(build, label)
    pack = bins / (label + ".tar.zst")
    check(sha256(pack) == build["pack"], "different binary pack")
    sysroot = root / "sysroot"
    sysroot.mkdir()
    subprocess.run(["tar", "--zstd", "-xf", pack, "-C", sysroot], check=True)
    check(details(sysroot, with_rustdoc=STUDY.main) == build["binaries"], "wrong installation")
    env = env_for(lab, root)
    env.update(VERSION_CONTROLS, LD_LIBRARY_PATH=str(lab / "llvm/lib"), CARGO_NET_OFFLINE="true")
    return env


def verify(record, label, cell, build, source):
    check(
        record["label"] == label
        and record["cell"] == cell
        and record["binaries"] == build["binaries"]
        and record["input"] == source
        and record["controls"] == VERSION_CONTROLS,
        "different setup",
    )
    check(
        sorted(x["repeat"] for x in record["runs"]) == [1, 2, 3]
        and all(x["instructions"] > 0 for x in record["runs"]),
        "incomplete results",
    )


def record_one(
    lab, builds, bins, output, label, cell, sources, *, tasks=None, verify_source=check_build
):
    row = (KEYS if tasks is None else tasks)[cell]
    build = json.loads((builds / (label + ".json")).read_bytes())
    verify_source(build, label)
    source = sources[row["benchmark"]]
    tag = f"{label}-{cell}"
    target = output / (tag + ".json")
    if target.exists():
        verify(json.loads(target.read_bytes()), label, cell, build, source)
        return
    print(stamp(), "prepare", tag, flush=True)
    with fresh(lab / f"job-{cell}") as root:
        env = prepare_compiler(lab, root, bins, build, label, verify_source=verify_source)
        cargo = call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip()
        tool = call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip()
        args, leaf = capture(lab, root, row, env)
        check(all(leaf["env"].get(k) == v for k, v in VERSION_CONTROLS.items()), "lost control")
        rec = dict(
            label=label,
            cell=cell,
            binaries=build["binaries"],
            input=source,
            cpu=sorted(os.sched_getaffinity(0)),
            cargo=cargo,
            valgrind=tool,
            tool=leaf["tool"],
            argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
            cargo_args=args,
            controls=VERSION_CONTROLS,
            runs=[],
        )
        key = "src/primitives.rs" if row["scenario"] == "incr-patched: add fn" else "src/main.rs"
        patched = row["scenario"].startswith("incr-patched")
        before = sha256(root / "project" / key) if patched else None
        order = [1, 2, 3]
        random.Random(f"{STUDY.event}:repeats:" + tag).shuffle(order)
        for rep in order:
            s = measure(lab, root, row, leaf, rep, accumulated=True)
            if patched:
                check(sha256(root / "project" / key) == before, "patch not reversed")
            rec["runs"].append(s)
            print(stamp(), tag, rep, s["instructions"], flush=True)
        check(
            details(root / "sysroot", with_rustdoc=STUDY.main) == build["binaries"],
            "measurement changed compiler",
        )
        verify(rec, label, cell, build, source)
        store_json(target, rec)


def run(lab, builds, bins, output, cores, labels, groups, keys):
    mark(lab)
    sources = prepare(lab)
    output.mkdir(exist_ok=True, parents=True)
    check(len(set(cores)) == len(cores) and set(cores) <= os.sched_getaffinity(0), "CPU choice")
    assignments = SimpleQueue()
    for core in cores:
        assignments.put(core)

    def setup_worker():
        os.sched_setaffinity(0, {assignments.get()})

    locks = {k: threading.Lock() for k in KEYS}

    def work(item):
        label, cell = item
        try:
            with locks[cell]:
                record_one(lab, builds, bins, output, label, cell, sources)
        except Exception as ex:
            print(stamp(), "failure", label, cell, str(ex)[-1400:], flush=True)
            return item

    available = [label for label in ORDERED if (builds / (label + ".json")).is_file()]
    check(not labels or set(labels) <= set(available), "unavailable source build")
    check(labels or len(available) == len(ORDERED), "specify available labels with --only")
    todo = list(schedule(labels, groups, keys))
    check(todo, "no tasks")
    print(stamp(), "checking", len(todo), "profiles on", len(cores), "CPUs", flush=True)
    with ThreadPoolExecutor(max_workers=len(cores), initializer=setup_worker) as pool:
        missing = [k for k in pool.map(work, todo) if k]
    check(not missing, f"unresolved tasks {missing}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for folder in ("lab", "builds", "bins", "output"):
        p.add_argument(folder, type=Path)
    p.add_argument("--only", choices=ORDERED, nargs="+")
    p.add_argument("--groups", choices=GROUPS, nargs="+")
    p.add_argument("--keys", choices=tuple(KEYS), type=int, nargs="+")
    p.add_argument("--cores", type=int, nargs="+", default=[max(os.sched_getaffinity(0))])
    a = p.parse_args()
    run(
        a.lab.resolve(),
        a.builds.resolve(),
        a.bins.resolve(),
        a.output.resolve(),
        a.cores,
        a.only,
        a.groups,
        a.keys,
    )
