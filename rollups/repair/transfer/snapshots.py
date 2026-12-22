"""Freeze compiler installations for the #165760 workload and removal panels."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from assets import TARGET, sha256
from measure import details, install, system, workspace
from rebuild import apply
from rerun import stamp
from runner import call
from trees import build, fingerprint, inputs_tree, prepare_reference, select, setup, verify_lab

from records import ROOT, check
from repair_results import EXTRA, SPEC, TREES
from transfer_inputs import FACTORIAL as LABELS

PATCHES = {"both": SPEC, "joint": EXTRA}


def expected(label):
    if label == "inline":
        return json.loads((ROOT / "repair/sites/early/inputs.json").read_bytes())["tree"]
    if label == "fuse":
        spec = json.loads((ROOT / "repair/fusion/inputs.json").read_bytes())
        return spec["builds"][label]["tree"]
    return TREES[LABELS[label]] if label in LABELS else PATCHES[label]["builds"][label]["tree"]


def save(path, record):
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def snapshot(lab, folder, packs, label, frozen, info):
    path = packs / (label + ".tar.zst")
    tmp = path.with_suffix(".partial")
    before = details(frozen)
    version = call([frozen / "bin/rustc", "-vV"], lab, system(lab)).stdout
    docs = call([frozen / "bin/rustdoc", "-vV"], lab, system(lab)).stdout
    check(TARGET in version and TARGET in docs, "wrong host")
    subprocess.run(["tar", "--zstd", "-cf", tmp, "-C", frozen, "bin", "lib"], check=True)
    check(details(frozen) == before, "compiler changed while archiving")
    tmp.replace(path)
    row = dict(
        label=label,
        tree=expected(label),
        build=info,
        binaries=before,
        compiler=version,
        rustdoc=docs,
        pack=sha256(path),
        bytes=path.stat().st_size,
        sealed=stamp(),
    )
    save(folder / (label + ".json"), row)
    print(stamp(), label, "frozen", row["bytes"], before["driver"], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "builds", "packs"):
        p.add_argument(name, type=Path)
    p.add_argument("--jobs", type=int, default=2)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--build", nargs="+", choices=[*LABELS, *PATCHES])
    choice.add_argument("--seal", choices=PATCHES, help="copy the active immutable repair snapshot")
    a = p.parse_args()
    lab, folder, packs = [d.resolve() for d in (a.source, a.builds, a.packs)]
    check(
        len({lab, folder, packs}) == 3
        and all(not p.is_relative_to(ROOT) for p in (lab, folder, packs)),
        "separate scratch locations outside the replication package",
    )
    for d in [folder, packs]:
        check(not d.is_relative_to(lab), "results outside source scratch")
        d.mkdir(parents=True, exist_ok=True)
    if a.seal:
        verify_lab(lab)
        check(not (folder / (a.seal + ".json")).exists(), "already sealed")
        snapshot(lab, folder, packs, a.seal, lab / "repair-frozen", dict(method="shared"))
        return
    setup(lab)
    prepare_reference(lab)
    for label in a.build:
        dest = folder / (label + ".json")
        if dest.exists():
            prior = json.loads(dest.read_bytes())
            check(
                prior["label"] == label
                and prior["tree"] == expected(label)
                and sha256(packs / (label + ".tar.zst")) == prior["pack"],
                "invalid previous compiler",
            )
            continue
        print(stamp(), "building", label, flush=True)
        rec = dict(
            method="rebuilt", started=stamp(), jobs=a.jobs, cores=sorted(os.sched_getaffinity(0))
        )
        if label in LABELS:
            check(select(lab, LABELS[label])["tree"] == expected(label), "base source")
            build(lab, a.jobs)
            check(fingerprint(inputs_tree(lab / "source")) == expected(label), "source changed")
        else:
            with apply(lab, label, PATCHES[label]) as manifest:
                check(manifest["tree"] == expected(label), "edited source")
                build(lab, a.jobs)
        rec["ended"] = stamp()
        with workspace(lab / "transfer-frozen") as frozen:
            install(lab / "source/build" / TARGET / "stage1", frozen)
            snapshot(lab, folder, packs, label, frozen, rec)


if __name__ == "__main__":
    main()
