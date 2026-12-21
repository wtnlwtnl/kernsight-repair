"""Build and measure the locked source variants. Requires a fresh dedicated scratch directory."""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

from design import HERE, TARGET, variants
from measure import install, profile, workspace
from output_mode import linked
from rerun import stamp
from trees import build, fingerprint, inputs_tree, prepare_reference, select, setup

from records import check

EXPECTED_TREES = json.loads((HERE / "tree_hashes.json").read_bytes())


def verify(r, label):
    check(r["label"] == label and r["source"]["tree"] == EXPECTED_TREES[label], "wrong variant")
    check(len(r["observations"]) == 18, "incomplete profile")
    check(all(u["status"] == 0 for u in r["observations"]), "inspect unsupported profile")


def paired(result, directory):
    label = result["label"]
    if directory and label != "A-111":
        target = directory / (label + ".json")
        check(target.is_file(), f"{label} lacks paired run. Rebuild in two fresh output directories.")
        record = json.loads(target.read_bytes())
        check(record["binaries"] == result["binaries"] and record["label"] == label, "link compiler")
        check(record["source"] == result["inputs"]["helloworld.rs"], "source differs")
        check(
            len(record["runs"]) == 6 and all(u["status"] == 0 for u in record["runs"]), "link failed"
        )


def collect(lab, label, source, output, core, link_output):
    result = profile(lab, label, source, output, core)
    if link_output:
        linked(lab, label, link_output)
        paired(result, link_output)
    return result


def pipeline(lab, output, jobs, profile_core, only, link_output=None):
    check(output != link_output, "use distinct output directories")
    setup(lab)
    if not (lab / "reference.json").exists():
        print(prepare_reference(lab), flush=True)
    output.mkdir(exist_ok=True, parents=True)
    cores = os.sched_getaffinity(0)
    check(jobs >= 1 and profile_core in cores, "check jobs or CPU affinity")
    compile_cores = cores - {profile_core} or cores
    check(not only or set(only) <= set(variants()), "unknown variant")
    with ExitStack() as active, ThreadPoolExecutor(max_workers=1) as pool:
        running = None
        previous = ""
        for label in variants():
            if only and label not in only:
                continue
            target = output / (label + ".json")
            if target.exists():
                existing = json.loads(target.read_bytes())
                verify(existing, label)
                paired(existing, link_output)
                continue
            print(stamp(), "build", label, flush=True)
            os.sched_setaffinity(0, compile_cores)
            try:
                source = select(lab, label)
                check(source["tree"] == EXPECTED_TREES[label], "input mismatch")
                source.update(started=stamp(), jobs=jobs)
                build(lab, jobs)
                source.update(ended=stamp())
                check(
                    fingerprint(inputs_tree(lab / "source")) == source["tree"],
                    "tree changed mid-build",
                )
            finally:
                os.sched_setaffinity(0, cores)
            if running:
                verify(running.result(), previous)
                active.close()
            snapshot = active.enter_context(workspace(lab / "frozen"))
            install(lab / "source/build" / TARGET / "stage1", snapshot)
            print(stamp(), "profile", label, flush=True)
            running = pool.submit(collect, lab, label, source, output, profile_core, link_output)
            previous = label
        if running:
            verify(running.result(), previous)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "lab", type=Path, help="dedicated scratch tree for archives, compilation and temporary files"
    )
    p.add_argument("output", type=Path, help="keep outside the scratch tree")
    p.add_argument("--jobs", type=int, default=max(1, min(3, len(os.sched_getaffinity(0)) - 1)))
    p.add_argument("--profile-core", type=int, default=max(os.sched_getaffinity(0)))
    p.add_argument("--only", nargs="+", choices=tuple(variants()))
    p.add_argument(
        "--link-output", type=Path, help="fresh directory for the additional link-mode exercise"
    )
    p.add_argument("--prepare-only", action="store_true")
    args = p.parse_args()
    if args.prepare_only:
        setup(args.lab.resolve())
        print(prepare_reference(args.lab.resolve()))
    else:
        pipeline(
            args.lab.resolve(),
            args.output.resolve(),
            args.jobs,
            args.profile_core,
            args.only,
            args.link_output and args.link_output.resolve(),
        )
