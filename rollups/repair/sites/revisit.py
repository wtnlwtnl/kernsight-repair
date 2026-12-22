"""Rebuild #165760 Fuse, then make the identical field-site edit and rerun the seven probes."""

from __future__ import annotations

import argparse
import os
from contextlib import contextmanager
from pathlib import Path

from assets import TARGET, sha256
from early_lock import verify
from exercise import run
from fusion.replay import LOCK, installed_source, lock
from liveness import spot
from measure import details, install, workspace
from rerun import stamp
from site_edit import edit, identity, load, read
from snapshots import snapshot
from suite import libraries, material
from trees import build, fingerprint, inputs_tree, prepare_reference, select, setup

from records import ROOT, check
from repair_results import EXTRA, SPEC

CONTROL = ROOT / "repair/fusion/builds/fuse.json"


@contextmanager
def compiler(lab, label, reference, request):
    source = lab / "source"
    with installed_source(lab, "fuse", reference) as same:
        if label == "fuse":
            yield same
            return
        before = load(source)
        changed = edit(before, "inline")
        check(
            label == "inline"
            and identity(before) == request["inputs"]
            and identity(changed) == request["edited"],
            "wrong starting files or change",
        )
        try:
            for path, content in changed.items():
                f = source / path
                check(f.resolve().is_relative_to(source) and not f.is_symlink(), "path")
                f.write_bytes(content)
            check(fingerprint(inputs_tree(source)) == request["tree"], "modified tree")
            yield dict(request)
            check(fingerprint(inputs_tree(source)) == request["tree"], "mutation")
        finally:
            for path, content in before.items():
                (source / path).write_bytes(content)


def obtain(lab, folder, packs, label, reference, request, cores):
    marker = folder / (label + ".json")
    if not marker.exists():
        os.sched_setaffinity(0, set(cores))
        with compiler(lab, label, reference, request) as rec:
            rec.update(started=stamp(), jobs=len(cores), cores=cores, method="rebuilt")
            print(stamp(), "building", label, rec["tree"], flush=True)
            build(lab, len(cores))
            rec.update(ended=stamp())
        with workspace(lab / "site-stage") as frozen:
            install(lab / "source/build" / TARGET / "stage1", frozen)
            snapshot(lab, folder, packs, label, frozen, rec)
    info = read(marker)
    ref = request if label == "inline" else reference["builds"]["fuse"]
    check(
        info["label"] == label
        and info["tree"] == ref["tree"]
        and all(info["build"][k] == v for k, v in ref.items())
        and sha256(packs / (label + ".tar.zst")) == info["pack"],
        "build or cache mismatch",
    )
    return info


def study(lab, root, archive, cores, cpu, preparation):
    folders = [root / name for name in ("builds", "packs", "profiles")]
    folder, packs, output = folders
    for part in folders:
        part.mkdir(exist_ok=True, parents=True)
    setup(lab)
    if not (lab / "reference.json").exists():
        prepare_reference(lab)
    select(lab, "A-111")
    spec, raw = material(lab, archive)
    check(spec == SPEC and spot.lock(lab) == EXTRA, "probe or source version")
    reference = lock(lab)
    check(reference == read(LOCK), "different Fuse variant")
    request = verify(lab)
    spec["inputs"] = {k: v for k, v in spec["inputs"].items() if v["kind"] != "file"}
    libraries(lab, spec)
    if preparation:
        for label in ("fuse", "inline"):
            with compiler(lab, label, reference, request) as rec:
                print(label, "verified", rec["tree"])
        return
    previous = obtain(lab, folder, packs, "fuse", reference, request, cores)
    old = read(CONTROL)
    changes = [key for key in old["binaries"] if old["binaries"][key] != previous["binaries"][key]]
    print("Changed installation fingerprints:", changes, flush=True)
    # A different control must be measured separately before any comparison to it.
    check(not changes and old["tree"] == previous["tree"], "repeat changed, retain both controls")
    updated = obtain(lab, folder, packs, "inline", reference, request, cores)
    marker = output / "inline.json"
    if not marker.exists():
        import subprocess

        os.sched_setaffinity(0, {cpu})
        with workspace(lab / "repair-frozen") as frozen:
            subprocess.run(
                ["tar", "--zstd", "-xf", packs / "inline.tar.zst", "-C", frozen], check=True
            )
            check(details(frozen) == updated["binaries"], "wrong probe installation")
            run(lab, output, spec, raw, "inline", updated["build"], cpu)
            check(details(frozen) == updated["binaries"], "installation changed")
    result = read(marker)
    check(
        result["binaries"] == updated["binaries"] and result["build"] == updated["build"],
        "probe versions",
    )
    print(stamp(), "Complete", len(result["runs"]), len(result["additional"]["link"]), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("suite", type=Path)
    p.add_argument("--cores", type=int, nargs="+", required=True)
    p.add_argument("--profile-core", type=int, required=True)
    p.add_argument("--prepare-only", action="store_true")
    args = p.parse_args()
    a, b = args.lab.resolve(), args.out.resolve()
    check(
        not any(path.is_relative_to(ROOT) for path in (a, b))
        and not a.is_relative_to(b)
        and not b.is_relative_to(a),
        "use two dedicated external paths",
    )
    cpus = [*args.cores, args.profile_core]
    check(len(set(cpus)) == len(cpus) and set(cpus) <= os.sched_getaffinity(0), "CPU assignment")
    study(a, b, args.suite.resolve(), args.cores, args.profile_core, args.prepare_only)
