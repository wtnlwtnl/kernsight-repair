"""Measure the same number of reads by one or two distinct readers per field.

Reuse the unmodified #167996 compiler of the scan experiment. None of the
actual scan edits are present in the field comparison.
"""

import argparse
import os
import re
import subprocess
from pathlib import Path

from experiment import invoke, tool
from measure import system, workspace
from rerun import stamp
from site_edit import FILES, edit, identity, patch
from snapshots import save
from trees import index_archive, inputs_tree
from versions import all_files, build_locked, identify, prepare, verify_folder

from reader_shapes import LABELS, LOCK, METER, SILENCED, SITES, fixture, menu, specification
from records import ROOT, check
from scaling_inputs import TEMP, fingerprint, sha
from scaling_results import installed, load, verify_lock
from site_inputs import FLAGS, split_output


def manifest(path):
    verify_folder(path)
    raw, files = index_archive(path / "src.tgz", collect=FILES)
    more, _ = index_archive(path / "backtrace.tgz", prefix="library/backtrace/")
    raw.update(more)
    fixed = specification()
    check(fingerprint(raw) == fixed["base"], "wrong base")
    variants = {"base": verify_lock()["variants"]["base"]}
    inputs = {"base": files}
    for name in LABELS[1:]:
        inputs[name] = edit(files, name)
        check(
            patch(files, inputs[name]) == (SITES / (name + ".patch")).read_bytes(), "different edit"
        )
        delta = identity(inputs[name])
        variants[name] = dict(tree=fingerprint(raw | delta), files=delta)
    return dict(fixed=fixed, original=identity(files), variants=variants), inputs


def restore(src, allowed):
    check(not (src / ".git").exists(), "private source tree required")
    for name, raw in allowed["base"].items():
        f = src / name
        check(not f.is_symlink() and f.resolve().is_relative_to(src), "path")
        current = f.read_bytes()
        check(any(current == q[name] for q in allowed.values()), "unrecognized source")
        if current != raw:
            f.write_bytes(raw)


def build(lab, earlier, out, cpus):
    state, inputs = manifest(lab)
    check(state == load(LOCK), "different patch manifest")
    scan, old = identify(lab)
    check(scan == verify_lock() and (lab / "prepared").read_text() == TEMP, "scan setup")
    src = lab / "source"
    initial = earlier / "builds/base.json"
    baseline = load(initial)
    check(
        baseline["source"] == state["variants"]["base"]
        and baseline["cpus"] == cpus
        and baseline["files"] == all_files(lab / "version-base"),
        "reference compiler",
    )
    dst = out / "builds/base.json"
    dst.parent.mkdir(exist_ok=True, parents=True)
    if not dst.exists():
        with dst.open("xb") as f:
            f.write(initial.read_bytes())
    check(dst.read_bytes() == initial.read_bytes(), "base identity")
    restore(src, old)
    restore(src, inputs)
    check(fingerprint(inputs_tree(src)) == state["fixed"]["base"], "mixed sources")
    try:
        build_locked(lab, out, cpus, state, inputs, LABELS)
    finally:
        restore(src, inputs)
        check(fingerprint(inputs_tree(src)) == state["fixed"]["base"], "failed to restore")


def trial(lab, folder, name, data, flags=FLAGS):
    with workspace(folder / "work") as root:
        (root / "check.rs").write_bytes(data)
        compiler = tool(root, lab, name)
        env = system(lab)
        if name == "verify":
            env["KSR_CHECK_SITES"] = "1"
        cmd = [] if name == "verify" else [lab / "vg/usr/bin/valgrind", *METER]
        t = stamp()
        try:
            res = invoke([*cmd, compiler, *flags], root, env)
        except subprocess.TimeoutExpired:
            return dict(version=name, started=t, ended=stamp(), status="timeout")
        snapshots, err = split_output(res.stderr)
        log = dict(
            version=name,
            started=t,
            ended=stamp(),
            status=res.returncode,
            stdout=sha(res.stdout),
            stderr=sha(err),
            stderr_bytes=len(err),
            snapshots=snapshots,
        )
        if res.returncode:
            print(stamp(), "compile error", name, err[-500:], flush=True)
            return log
        if name == "verify":
            check(not (root / "counter").exists(), "instrumented checker")
        else:
            check(not snapshots, "unexpected instrumentation")
            summary = [
                int(row.split()[1])
                for row in (root / "counter").read_text().splitlines()
                if row.startswith("summary: ")
            ]
            other = [
                int(t.replace(b",", b""))
                for t in re.findall(rb"I\s+refs:\s+([\d,]+)", (root / "profile").read_bytes())
            ]
            check(len(summary) == 1 and summary == other and other[0] > 0, "profiler")
            log["instructions"] = summary[0]
        return log


def run(lab, out, cpu, quiet=False):
    os.sched_setaffinity(0, {cpu})
    _, tools = installed(out / "builds", load(LOCK), LABELS)

    def check_tools():
        for name in LABELS:
            check(
                load(out / "builds" / (name + ".json"))["files"]
                == all_files(lab / ("version-" + name)),
                "compiler changed",
            )

    check_tools()
    flags = SILENCED if quiet else FLAGS
    dest = out / ("quiet" if quiet else "observations")
    if quiet:
        for setting in menu():
            source = load(out / "observations" / (setting["id"] + ".json"))
            check(
                source["setting"] == setting
                and source["cpu"] == cpu
                and source["tools"] == tools
                and source["argv"] == list(FLAGS),
                "original run",
            )
    dest.mkdir(exist_ok=True)
    for setting in menu():
        path = dest / (setting["id"] + ".json")
        if path.exists():
            d = load(path)
            check(
                d["argv"] == list(flags)
                and d["setting"] == setting
                and d["tools"] == tools
                and d["cpu"] == cpu,
                "changed setting",
            )
            continue
        print(stamp(), "testing", setting["id"], flush=True)
        data = fixture(setting["shape"], setting["width"])
        with workspace(lab / "roles") as folder:
            records = [trial(lab, folder, name, data, flags) for name in setting["order"]]
        save(
            path,
            dict(
                setting=setting, tools=tools, argv=list(flags), collector=METER, cpu=cpu, runs=records
            ),
        )
    check_tools()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("--cpus", nargs="+", type=int)
    p.add_argument("--earlier", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--mode", choices=("freeze", "check", "build", "all", "quiet"), default="all")
    a = p.parse_args()
    lab = a.lab.resolve()
    check(not lab.is_relative_to(ROOT) and not ROOT.is_relative_to(lab), "dedicated lab required")
    if a.mode in {"freeze", "check"}:
        lock, _ = manifest(lab)
        if a.mode == "freeze":
            check(not LOCK.exists(), "existing manifest")
            save(LOCK, lock)
        check(lock == load(LOCK), "different inputs")
    else:
        out, earlier = a.out.resolve(), a.earlier.resolve()
        check(
            not any(
                p.is_relative_to(q) or q.is_relative_to(p)
                for p, q in ((lab, earlier), (out, lab), (out, ROOT), (out, earlier), (earlier, ROOT))
            ),
            "disjoint directories",
        )
        check(
            a.cpus and len(a.cpus) == len(set(a.cpus)) and set(a.cpus) <= os.sched_getaffinity(0),
            "available CPUs",
        )
        check((lab / ".scan").is_file(), "use the earlier workspace")
        prepare(lab, None)
        if a.mode != "quiet":
            build(lab, earlier, out, a.cpus)
        if a.mode in ("all", "quiet"):
            run(lab, out, a.cpus[0], a.mode == "quiet")
    print(stamp(), "complete", a.mode, flush=True)
