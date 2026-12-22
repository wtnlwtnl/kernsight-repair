"""Build and exercise the two field-site edits on the unmodified scan in Rust #166613."""

from __future__ import annotations

import argparse
import os
import random
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import SimpleQueue

from build_all import pack, store_json
from exercise import diagnostic_record
from lock_sites import RECORD, verify
from measure import details, diagnostic, system, workspace
from measure_all import check_build, prepare_compiler, record_one
from paired import prepare_older
from rerun import stamp
from revisions import mark, select
from runner import VERSION_CONTROLS, call, capture, fresh, measure
from site_edit import FILES, NAMES, TIMED, edit, identity, load, read
from trees import fingerprint, inputs_tree

from indexed_history import workloads
from quartets import STUDY
from records import ROOT, check
from site_inputs import FLAGS, fixtures, sha, split_output

LOCK = read(RECORD)
UI = read(ROOT / "repair/indexed/inputs.json")


def put_files(lab, files):
    root = lab / "source"
    for rel, data in files.items():
        p = root / rel
        check(
            rel in FILES and p.resolve().is_relative_to(root) and not p.is_symlink(), "unmanaged file"
        )
        if p.read_bytes() != data:
            p.write_bytes(data)


def build_group(lab, out, cores, labels=NAMES):
    source, record = verify(lab)
    check(LOCK == record, "lock changed")
    root = lab / "source"
    # Only restore a pair that we recognize after an interrupted local build.
    prev = identity(load(root))
    if prev in [x["edited"] for x in LOCK["builds"].values()]:
        put_files(lab, source)
    before = select(lab, "1111")
    check(before["tree"] == LOCK["base_tree"] and source == load(root), "unmodified source")

    def variant(where, label):
        check(where == lab, "lab")
        expected = LOCK["builds"][label]
        modified = edit(source, label)
        check(identity(modified) == expected["edited"], "unlocked edit")
        put_files(lab, modified)
        check(fingerprint(inputs_tree(root)) == expected["tree"], "background changed")
        return expected.copy()

    os.sched_setaffinity(0, set(cores))
    try:
        for label in labels:
            pack(lab, label, out / "builds", out / "packs", len(cores), selector=variant)
    finally:
        check(
            identity(load(root)) in [LOCK["before"], *(q["edited"] for q in LOCK["builds"].values())],
            "unrecognized edit",
        )
        put_files(lab, source)
        check(fingerprint(inputs_tree(root)) == LOCK["base_tree"], "restore original")


def version(rec, label):
    if label == "1111":
        check_build(rec, label)
        check(rec == read(ROOT / "controls/166613/builds/1111.json"), "baseline build")
    else:
        check(all(rec["source"][k] == v for k, v in LOCK["builds"][label].items()), "source lock")


def dirs(a, label):
    return (a.base, a.packs) if label == "1111" else (a.out / "builds", a.out / "packs")


def one_command(cmd, env, root, marked):
    if marked:
        env = dict(env, KSR_CHECK_SITES="1")
    p = subprocess.run(
        cmd, env=env, cwd=root, capture_output=True, timeout=900, stdin=subprocess.DEVNULL
    )
    events, stderr = split_output(p.stderr)
    check(marked or not events, "unexpected check")
    return dict(status=p.returncode, records=events, stdout=sha(p.stdout), stderr=sha(stderr))


def behavior(a):
    os.sched_setaffinity(0, {a.cores[0]})
    for label in ("1111", *NAMES):
        target = a.out / "diagnostics" / (label + ".json")
        base, bins = dirs(a, label)
        info = read(base / (label + ".json"))
        version(info, label)
        if target.is_file():
            check(read(target)["binaries"] == info["binaries"], "stale diagnostics")
            continue
        with workspace(a.lab / "scan-tests") as folder:
            prepare_compiler(a.lab, folder, bins, info, label, verify_source=version)
            env = system(a.lab)
            compiler = folder / "sysroot/bin/rustc"
            result = dict(label=label, started=stamp(), cpu=a.cores[0], binaries=info["binaries"])
            if label in TIMED:
                result["field"] = diagnostic(compiler, a.lab, env, folder, "B")
                result["tests"] = [
                    diagnostic_record(a.lab, folder, env, compiler, x) for x in UI["ui"]
                ]
            if label == "1111":
                other = read(a.indexed / "diagnostics/1111.json")
                check(
                    other["binaries"] == info["binaries"] and other["label"] == label,
                    "indexed reference",
                )
                result["reference"] = sha((a.indexed / "diagnostics/1111.json").read_bytes())
            result["shapes"] = {}
            for name, data in fixtures().items():
                with workspace(folder / "shape") as wd:
                    (wd / "check.rs").write_bytes(data)
                    obs = one_command([compiler, *FLAGS], env, wd, label == "verify")
                    result["shapes"][name] = dict(input=sha(data), **obs)
                    print(stamp(), label, name, obs["status"], obs["records"], flush=True)
            check(details(folder / "sysroot", with_rustdoc=False) == info["binaries"], "test tool")
            store_json(target, dict(result, ended=stamp()))


def inspect(a, sources):
    os.sched_setaffinity(0, {a.cores[0]})
    info = read(a.out / "builds/verify.json")
    version(info, "verify")
    for key, row in workloads().items():
        target = a.out / "checks" / f"{key}.json"
        if target.is_file():
            check(read(target)["binaries"] == info["binaries"], "stale checker")
            continue
        with fresh(a.lab / f"job-{key}") as root:
            env = prepare_compiler(
                a.lab, root, a.out / "packs", info, "verify", verify_source=version
            )
            args, leaf = capture(a.lab, root, row, env)
            check(
                all(leaf["env"].get(k) == v for k, v in VERSION_CONTROLS.items()),
                "missing version control",
            )
            rec = dict(
                label="verify",
                cell=key,
                started=stamp(),
                input=sources[row["benchmark"]],
                cpu=[a.cores[0]],
                cargo=call([a.lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip(),
                tool=leaf["tool"],
                argv=[v.replace(str(a.lab), "$LAB") for v in leaf["args"]],
                cargo_args=args,
                controls=VERSION_CONTROLS,
                binaries=info["binaries"],
            )
            # Fresh, untimed process. Match the incremental preparation exactly.
            obs = measure(
                a.lab,
                root,
                row,
                leaf,
                0,
                accumulated=True,
                inspect_final=lambda cmd, cwd, e, _: one_command(cmd, e, cwd, True),
            )
            check(
                details(root / "sysroot", with_rustdoc=False) == info["binaries"], "checker identity"
            )
            store_json(target, dict(rec, ended=stamp(), **obs))
            print(stamp(), "verify", key, obs["status"], obs["records"], flush=True)


def timed(a, sources):
    os.sched_setaffinity(0, set(a.cores))
    tasks = workloads()
    pairs = [(label, cell) for label in TIMED for cell in tasks]
    random.Random("166613:sites").shuffle(pairs)
    locks = {cell: threading.Lock() for cell in tasks}
    pool = SimpleQueue()
    for cpu in a.cores:
        pool.put(cpu)

    def worker():
        os.sched_setaffinity(0, {pool.get()})

    def job(pair):
        role, key = pair
        folder, bins = dirs(a, role)
        with locks[key]:
            record_one(
                a.lab,
                folder,
                bins,
                a.out / "observations",
                role,
                key,
                sources,
                tasks=tasks,
                verify_source=version,
            )

    with ThreadPoolExecutor(max_workers=len(a.cores), initializer=worker) as team:
        list(team.map(job, pairs))


def run(a):
    check(
        STUDY.event == 166613
        and len(set(a.cores)) == len(a.cores)
        and set(a.cores) <= os.sched_getaffinity(0),
        "study setup",
    )
    mark(a.lab)
    check(
        not a.out.is_relative_to(ROOT)
        and all(not a.out.is_relative_to(p) for p in (a.lab, a.base, a.packs, a.indexed)),
        "external output",
    )
    for tag in ("builds", "packs", "diagnostics", "checks", "observations"):
        (a.out / tag).mkdir(parents=True, exist_ok=True)
    if a.phase in ("all", "build"):
        build_group(a.lab, a.out, a.cores)
    if a.phase in ("all", "tests"):
        behavior(a)
    if a.phase in ("all", "check", "profile"):
        sources = prepare_older(a.lab, a.earlier_suite)
        if a.phase != "profile":
            inspect(a, sources)
        if a.phase != "check":
            timed(a, sources)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("lab", "base", "packs", "indexed", "out"):
        p.add_argument(name, type=lambda arg: Path(arg).resolve())
    p.add_argument("--cores", type=int, nargs="+", required=True)
    p.add_argument("--earlier-suite", type=Path)
    p.add_argument("--phase", choices=("all", "build", "tests", "check", "profile"), default="all")
    run(p.parse_args())
