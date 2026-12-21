"""Compare the rollup, D removal, global inline, ordered path extension and lookahead repairs."""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path

from design import TARGET
from exercise import direct_check, run
from measure import install, workspace
from rerun import stamp
from runner import BUNDLE as SUITE_URL
from runner import SUITE_DIGEST, resource
from suite import BASES, LOCK, ORDER, libraries, material, patched
from trees import build, fingerprint, inputs_tree, prepare_reference, select, setup

from records import check


@contextmanager
def apply(lab, label, manifest):
    base = select(lab, BASES[label])
    ref = json.loads((lab / "reference.json").read_bytes())
    target, delta = patched(lab, label, ref)
    expected = manifest["builds"][label]
    check(fingerprint(target) == expected["tree"], "source tree lock")
    src = lab / "source"
    originals = {n: (src / n).read_bytes() for n in delta}
    try:
        for name, blob in delta.items():
            dest = src / name
            check(not dest.is_symlink() and dest.resolve().is_relative_to(src), "unexpected source")
            dest.write_bytes(blob)
        check(inputs_tree(src) == target, "wrong inputs")
        yield dict(**expected, base=base["tree"])
        check(inputs_tree(src) == target, "source changed during build")
    finally:
        for name, blob in originals.items():
            (src / name).write_bytes(blob)
        check(fingerprint(inputs_tree(src)) == base["tree"], "failed to restore original baseline")


def verify(result, label, manifest):
    check(result["label"] == label and len(result["runs"]) == 75, "record count")
    check(result["build"]["tree"] == manifest["builds"][label]["tree"], "source mismatch")
    check(len(result["diagnostics"]) == len(manifest["ui"]), "UI coverage")
    more = result["additional"]
    check(len(more["syntax"]) == len(manifest["syntax"]["files"]), "syntax coverage")
    check(len(more["link"]) == 6 and len(more["metadata"]) == 18, "transfer coverage")


def pipeline(lab, output, jobs, profile_core, archive):
    check(lab != output and lab not in output.parents, "separate build and output directories")
    setup(lab)
    if not (lab / "reference.json").exists():
        prepare_reference(lab)
    if archive is None:
        archive = resource(lab / "transfer.tgz", SUITE_URL, SUITE_DIGEST)
    spec, raw = material(lab, archive)
    check(spec == json.loads(LOCK.read_bytes()), "input manifest")
    libraries(lab, spec)
    output.mkdir(exist_ok=True, parents=True)
    all_cores = os.sched_getaffinity(0)
    check(profile_core in all_cores and jobs >= 1, "bad affinity or concurrency")
    compile_cores = all_cores - {profile_core} or all_cores
    with ExitStack() as active, ThreadPoolExecutor(max_workers=1) as pool:
        previous = ""
        pending = None
        for label in ORDER:
            file = output / (label + ".json")
            if file.is_file():
                verify(json.loads(file.read_bytes()), label, spec)
                continue
            print(stamp(), "build", label, flush=True)
            os.sched_setaffinity(0, compile_cores)
            try:
                with apply(lab, label, spec) as info:
                    info.update(started=stamp(), jobs=jobs)
                    build(lab, jobs)
                    info.update(ended=stamp())
                    if label == "ordered":
                        info["differential"] = direct_check(lab)
            finally:
                os.sched_setaffinity(0, all_cores)
            if pending:
                verify(pending.result(), previous, spec)
                active.close()
            frozen = active.enter_context(workspace(lab / "repair-frozen"))
            install(lab / "source/build" / TARGET / "stage1", frozen)
            pending = pool.submit(run, lab, output, spec, raw, label, info, profile_core)
            previous = label
        if pending:
            verify(pending.result(), previous, spec)
    print(stamp(), "repair experiment complete", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--profile-core", type=int, default=max(os.sched_getaffinity(0)))
    p.add_argument("--archive", type=Path, help="existing pinned benchmark tarball")
    a = p.parse_args()
    pipeline(a.lab.resolve(), a.output.resolve(), a.jobs, a.profile_core, a.archive)
