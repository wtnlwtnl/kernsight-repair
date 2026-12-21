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
from liveness import spot
from measure import details, install, workspace
from rerun import stamp
from runner import BUNDLE as SUITE_URL
from runner import SUITE_DIGEST, resource
from suite import BASES, LOCK, ORDER, libraries, material, patched
from syntax import save as save_syntax
from trees import build, fingerprint, inputs_tree, prepare_reference, select, setup

from records import check


@contextmanager
def apply(lab, label, manifest):
    base = select(lab, BASES[spot.BASELINE.get(label, label)])
    if label in spot.BASELINE:
        target, delta = spot.alter(lab, label)
    else:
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
    n = 21 if label in spot.BASELINE else 75
    check(result["label"] == label and len(result["runs"]) == n, "record count")
    check(result["build"]["tree"] == manifest["builds"][label]["tree"], "source mismatch")
    check(len(result["diagnostics"]) == len(manifest["ui"]), "UI coverage")
    more = result["additional"]
    check(len(more["syntax"]) == len(manifest["syntax"]["files"]), "syntax coverage")
    check(len(more["link"]) == 6 and len(more["metadata"]) == 18, "transfer coverage")


def profile(lab, output, spec, raw, label, info, core, lint, syntax):
    target = output / (label + ".json")
    if target.exists():
        # In case the additional diagnostics were interrupted, resume only
        # if rebuilding produced exactly the same compiler.
        record = spot.read(target)
        check(record["binaries"] == details(lab / "repair-frozen"), "resumed compiler differs")
        os.sched_setaffinity(0, {core})
    else:
        record = run(lab, output, spec, raw, label, info, core)
    if lint:
        target = lint / (label + ".json")
        data = spot.read(target) if target.exists() else spot.collect(lab, lint, label)
        check(data["binaries"] == record["binaries"], "mismatched secondary compiler")
    if syntax is not None:
        target = syntax / (label + ".json")
        data = (
            spot.read(target)
            if target.exists()
            else save_syntax(lab, lab / "repair-frozen", syntax, label)
        )
        check(
            data["label"] == label and data["binaries"] == record["binaries"],
            "mismatched parser compiler",
        )
    return record


def pipeline(lab, output, jobs, profile_core, archive, lint=None, extension=False, syntax=None):
    check(lab != output and lab not in output.parents, "separate build and output directories")
    setup(lab)
    if not (lab / "reference.json").exists():
        prepare_reference(lab)
    # A snapshot experiment may have left a different audited state (e.g. P).
    # Both input manifests read files from the unedited rollup.
    initial = select(lab, BASES["whole"])
    check(
        initial["tree"] == json.loads(LOCK.read_bytes())["builds"]["whole"]["tree"],
        "unexpected baseline before constructing the manifests",
    )
    if archive is None:
        archive = resource(lab / "transfer.tgz", SUITE_URL, SUITE_DIGEST)
    spec, raw = material(lab, archive)
    check(spec == json.loads(LOCK.read_bytes()), "input manifest")
    if lint is not None:
        check(lint != output and lint != lab and lab not in lint.parents, "separate lint output")
        check(spot.lock(lab) == spot.read(spot.LOCK), "liveness manifest")
    if syntax is not None:
        check(
            not extension and syntax not in (lab, output, lint) and lab not in syntax.parents,
            "separate parser outputs for six builds",
        )
    if extension:
        check(lint is not None, "provide --liveness for follow-up builds")
        spec["builds"] = spot.read(spot.LOCK)["builds"]
        spec["inputs"] = {k: v for k, v in spec["inputs"].items() if v["kind"] != "file"}
    libraries(lab, spec)
    output.mkdir(exist_ok=True, parents=True)
    all_cores = os.sched_getaffinity(0)
    check(profile_core in all_cores and jobs >= 1, "bad affinity or concurrency")
    compile_cores = all_cores - {profile_core} or all_cores
    with ExitStack() as active, ThreadPoolExecutor(max_workers=1) as pool:
        previous = ""
        pending = None
        for label in tuple(spot.BASELINE) if extension else ORDER:
            extra = lint if label in (*spot.BASELINE, *spot.BASELINE.values()) else None
            file = output / (label + ".json")
            if file.is_file():
                prior = spot.read(file)
                verify(prior, label, spec)
                complete = True
                for directory in (extra, syntax):
                    if directory is not None:
                        tests = directory / (label + ".json")
                        if tests.exists():
                            check(spot.read(tests)["binaries"] == prior["binaries"], "prior compiler")
                        else:
                            complete = False
                if complete:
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
            pending = pool.submit(
                profile, lab, output, spec, raw, label, info, profile_core, extra, syntax
            )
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
    p.add_argument("--liveness", type=Path, help="separate lint-context and UI output directory")
    p.add_argument(
        "--syntax", type=Path, help="targeted syntax and macro outputs for the original six builds"
    )
    p.add_argument("--extension", action="store_true", help="run the two liveness edits only")
    a = p.parse_args()
    pipeline(
        a.lab.resolve(),
        a.output.resolve(),
        a.jobs,
        a.profile_core,
        a.archive,
        a.liveness.resolve() if a.liveness else None,
        a.extension,
        a.syntax.resolve() if a.syntax else None,
    )
