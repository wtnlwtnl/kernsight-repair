"""Build three single-walk compiler variants and a separate equal-output checker."""

from __future__ import annotations

import argparse
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, sha256
from exercise import run
from fusion.compare import probe
from liveness import spot
from measure import details, install, system, workspace
from rerun import stamp
from runner import BUNDLE as SUITE_URL
from runner import SUITE_DIGEST, resource
from snapshots import save, snapshot
from suite import libraries, material
from trees import (
    build,
    desired,
    digest,
    fingerprint,
    inputs_tree,
    prepare_reference,
    select,
    setup,
    verify_lab,
)

from fusion_cases import cases
from records import ROOT, check
from repair_results import EXTRA, SPEC, TREES

HERE = Path(__file__).resolve().parent
LOCK = HERE / "inputs.json"
DIR = "compiler/rustc_codegen_ssa/src/"
FILES = [DIR + v for v in ("base.rs", "back/linker.rs")]
PREDECESSORS = {"fuse": "joint", "walk-w": "A-111", "walk-z": "Z-111", "checked": "joint"}


def construct(lab, label):
    before = PREDECESSORS[label]
    if before == "joint":
        base = "R-111"
        target, edited = spot.alter(lab, before)
        source = EXTRA["builds"][before]["tree"]
    else:
        base = before
        target, _ = desired(lab, base, spot.read(lab / "reference.json"))
        edited = {}
        source = TREES[base]
    check(fingerprint(target) == source, "unverified background")
    files = {}
    with TemporaryDirectory(dir=lab) as tmp:
        for name in FILES:
            original = (lab / "source" / name).read_bytes()
            check(digest(original) == target[name] and name not in edited, "unexpected input")
            path = Path(tmp) / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(original)
            files[name] = dict(original=digest(original))
        for patch in ["fuse", "check"] if label == "checked" else ["fuse"]:
            subprocess.run(
                ["git", "apply", "--whitespace=error"],
                input=(HERE / (patch + ".patch")).read_bytes(),
                cwd=tmp,
                check=True,
            )
            paths = {p.relative_to(tmp).as_posix() for p in Path(tmp).rglob("*") if p.is_file()}
            check(paths == set(FILES), "unexpected file touched")
            for name in FILES:
                edited[name] = (Path(tmp) / name).read_bytes()
                files[name][patch] = target[name] = digest(edited[name])
    rec = dict(
        before=before, base=TREES[base], previous_tree=source, files=files, tree=fingerprint(target)
    )
    return base, target, edited, rec


def lock(lab):
    verify_lab(lab)
    return dict(
        builds={k: construct(lab, k)[-1] for k in PREDECESSORS},
        bootstrap=sha256(ROOT / "factorial/boot.toml.in"),
        patches={k: sha256(HERE / (k + ".patch")) for k in ("fuse", "check")},
        probes=[
            dict(name=name, sha256=digest(content), args=args) for name, content, args in cases()
        ],
    )


@contextmanager
def installed_source(lab, label, manifest):
    base, expected, edited, rec = construct(lab, label)
    check(manifest["builds"][label] == rec, "different edits")
    check(select(lab, base)["tree"] == rec["base"], "incorrect initial tree")
    root = lab / "source"
    originals = {n: (root / n).read_bytes() for n in edited}
    try:
        for name, data in edited.items():
            p = root / name
            check(p.resolve().is_relative_to(root) and not p.is_symlink(), "nonlocal edit")
            p.write_bytes(data)
        check(inputs_tree(root) == expected, "actual edit")
        yield dict(rec)
        check(inputs_tree(root) == expected, "compiler sources changed")
    finally:
        for name, data in originals.items():
            (root / name).write_bytes(data)
        check(fingerprint(inputs_tree(root)) == rec["base"], "failed to restore initial tree")


def evaluate(lab, output, spec, raw, label, rec, cpu):
    os.sched_setaffinity(0, {cpu})
    if label != "checked":
        return run(lab, output, spec, raw, label, rec, cpu)
    frozen = lab / "repair-frozen"
    result = dict(label=label, build=rec, core=cpu, started=stamp(), binaries=details(frozen))
    with workspace(lab / "repair-probe") as root:
        result["cases"] = list(probe(root, frozen, system(lab)))
    check(details(frozen) == result["binaries"], "installation changed")
    result["ended"] = stamp()
    save(output / "checked.json", result)
    return result


def verify(label, result, manifest):
    check(
        result["label"] == label
        and all(result["build"][k] == v for k, v in manifest["builds"][label].items()),
        "build",
    )
    if label == "checked":
        check(len(result["cases"]) == len(manifest["probes"]), "matrix")
        check(all(x["status"] == 0 for x in result["cases"]), "collector check or compilation failed")
    else:
        check(len(result["runs"]) == 21 and len(result["additional"]["link"]) == 6, "diagnostics")


def study(lab, output, builds, packs, cores, cpu, archive):
    for path in (output, builds, packs):
        path.mkdir(exist_ok=True, parents=True)
    setup(lab)
    if not (lab / "reference.json").exists():
        prepare_reference(lab)
    select(lab, "A-111")
    spec, raw = material(lab, archive or resource(lab / "transfer.tgz", SUITE_URL, SUITE_DIGEST))
    check(spec == SPEC and spot.lock(lab) == EXTRA, "original experiments changed")
    manifest = lock(lab)
    check(manifest == spot.read(LOCK), "fusion inputs changed")
    spec["inputs"] = {k: v for k, v in spec["inputs"].items() if v["kind"] != "file"}
    libraries(lab, spec)
    with ExitStack() as active, ThreadPoolExecutor(max_workers=1) as pool:
        pending = None
        previous = ""
        for label in PREDECESSORS:
            file = output / (label + ".json")
            pack = packs / "fuse.tar.zst"
            marker = builds / "fuse.json"
            if file.exists():
                prior = spot.read(file)
                verify(label, prior, manifest)
                if label == "fuse":
                    seal = spot.read(marker)
                    check(
                        sha256(pack) == seal["pack"] and prior["binaries"] == seal["binaries"],
                        "missing or wrong pack",
                    )
                continue
            print(stamp(), "build", label, flush=True)
            os.sched_setaffinity(0, set(cores))
            with installed_source(lab, label, manifest) as rec:
                rec.update(started=stamp(), jobs=len(cores), cores=cores)
                build(lab, len(cores))
                rec["ended"] = stamp()
            os.sched_setaffinity(0, {*cores, cpu})
            if pending:
                verify(previous, pending.result(), manifest)
                active.close()
            frozen = active.enter_context(workspace(lab / "repair-frozen"))
            install(lab / "source/build" / TARGET / "stage1", frozen)
            if label == "fuse":
                if marker.exists():
                    seal = spot.read(marker)
                    check(
                        sha256(pack) == seal["pack"]
                        and seal["binaries"] == details(frozen)
                        and seal["tree"] == rec["tree"],
                        "different repeat installation",
                    )
                else:
                    snapshot(lab, builds, packs, label, frozen, dict(method="rebuilt", **rec))
            pending = pool.submit(evaluate, lab, output, spec, raw, label, rec, cpu)
            previous = label
        if pending:
            verify(previous, pending.result(), manifest)
    print(stamp(), "fusion experiment complete", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("lab", "output", "builds", "packs"):
        p.add_argument(k, type=Path)
    p.add_argument("--archive", type=Path, help="existing pinned benchmark tarball")
    p.add_argument("--build-cores", type=int, nargs="+", required=True)
    p.add_argument("--profile-core", type=int, required=True)
    a = p.parse_args()
    dirs = [d.resolve() for d in (a.lab, a.output, a.builds, a.packs)]
    check(
        all(
            not d.is_relative_to(ROOT)
            and not any(d.is_relative_to(q) for j, q in enumerate(dirs) if i != j)
            for i, d in enumerate(dirs)
        ),
        "use separate external scratch directories",
    )
    cpus = [*a.build_cores, a.profile_core]
    check(len(set(cpus)) == len(cpus) and set(cpus) <= os.sched_getaffinity(0), "cores")
    study(*dirs, a.build_cores, a.profile_core, a.archive)
