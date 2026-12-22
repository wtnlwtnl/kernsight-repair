"""Verify the later source, lock patch application and make three isolated compiler installations."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import fetch, sha256
from measure import details, install, system, workspace
from rerun import stamp
from snapshots import save
from toolchain import extract_pinned
from trees import build, index_archive, inputs_tree

from records import ROOT, check
from scaling_inputs import FILES, HERE, LABELS, LOCK, TARGET, TEMP, fingerprint, sha, study

RESOURCES = json.loads((HERE / "resources.json").read_bytes())["resources"]


def verify_folder(path):
    for name, r in RESOURCES.items():
        check(sha256(path / name) == r["sha256"], "archive changed " + name)


def prepare(lab, archives):
    check(
        not lab.is_relative_to(ROOT) and not ROOT.is_relative_to(lab), "external directory required"
    )
    lab.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not any(lab.iterdir()):
        (lab / ".scan").write_text(TEMP)
    check(
        (lab / ".scan").read_text() == TEMP and not (lab / "source/.git").exists(),
        "dedicated workspace",
    )
    for name, r in RESOURCES.items():
        item = lab / name
        if item.exists():
            continue
        if archives and (archives / name).is_file():
            shutil.copyfile(archives / name, item)
        else:
            fetch(item, r["url"])
    verify_folder(lab)


def identify(path):
    """Derive all three source-tree digests from the very same bytes."""
    verify_folder(path)
    index, data = index_archive(path / "src.tgz", collect=(*FILES, "src/stage0"))
    additional, _ = index_archive(path / "backtrace.tgz", prefix="library/backtrace/")
    index.update(additional)
    for component in ("cargo", "rustc", "rust-std"):
        item = RESOURCES[component + ".tar.xz"]
        check(
            item["url"].split(".org/")[-1] + "=" + item["sha256"]
            in data["src/stage0"].decode().splitlines(),
            "stage0",
        )
    variants = {}
    inputs = {}
    with TemporaryDirectory(dir=path) as tmp:
        folder = Path(tmp)
        for f in FILES:
            (folder / f).parent.mkdir(parents=True, exist_ok=True)
            (folder / f).write_bytes(data[f])
        for version, patch in zip(LABELS, ("", "fuse", "check"), strict=True):
            if patch:
                subprocess.run(
                    ["git", "apply", "--whitespace=error", "-"],
                    cwd=folder,
                    check=True,
                    input=(ROOT / f"repair/fusion/{patch}.patch").read_bytes(),
                )
            check(
                {f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()}
                == set(FILES),
                "new file",
            )
            inputs[version] = {f: (folder / f).read_bytes() for f in FILES}
            delta = {k: sha(v) for k, v in inputs[version].items()}
            variants[version] = dict(tree=fingerprint(index | delta), files=delta)
    return dict(fixed=study(), variants=variants), inputs


def all_files(root):
    return {p.relative_to(root).as_posix(): sha256(p) for p in root.rglob("*") if p.is_file()}


def compile_versions(lab, output, cpus):
    record, inputs = identify(lab)
    check(record == json.loads(LOCK.read_bytes()), "unlocked sources")
    build_locked(lab, output, cpus, record, inputs, LABELS)


def build_locked(lab, output, cpus, record, inputs, labels):
    """Compile a checked list of variants against the same immutable resources."""
    extract_pinned(lab, RESOURCES, TEMP)
    check((lab / "prepared").read_text() == TEMP, "unknown prepared folder")
    os.sched_setaffinity(0, cpus)
    source = lab / "source"
    target = output / "builds"
    target.mkdir(exist_ok=True, parents=True)
    for name in labels:
        path = target / (name + ".json")
        installed = lab / ("version-" + name)
        expected = record["variants"][name]
        if path.exists():
            ready = json.loads(path.read_bytes())
            check(
                ready["version"] == name
                and ready["source"] == expected
                and ready["files"] == all_files(installed),
                "missing or new binaries",
            )
            continue
        print(stamp(), "compiling", name, flush=True)
        check(not installed.exists(), "unpaired snapshot")
        for f, data in inputs[name].items():
            path_in = source / f
            check(
                not path_in.is_symlink() and path_in.read_bytes() in [d[f] for d in inputs.values()],
                "unexpected source",
            )
            if path_in.read_bytes() != data:
                path_in.write_bytes(data)
        check(fingerprint(inputs_tree(source)) == expected["tree"], "source before build")
        start = stamp()
        build(lab, len(cpus), with_rustdoc=False)
        check(fingerprint(inputs_tree(source)) == expected["tree"], "source after build")
        with workspace(lab / "assembling") as folder:
            root = folder / "snapshot"
            install(source / "build" / TARGET / "stage1", root, with_rustdoc=False)
            files = all_files(root)
            binary = details(root, with_rustdoc=False)
            check(binary["sysroot"] == fingerprint(files), "snapshot audit")
            report = subprocess.check_output(
                [root / "bin/rustc", "-vV"], cwd=folder, env=system(lab), text=True
            )
            vg = subprocess.check_output(
                [lab / "vg/usr/bin/valgrind", "--version"], cwd=folder, env=system(lab), text=True
            ).strip()
            root.rename(installed)
        save(
            path,
            dict(
                version=name,
                source=expected,
                binaries=binary,
                files=files,
                rustc=report,
                valgrind=vg,
                cpus=cpus,
                started=start,
                ended=stamp(),
            ),
        )
        print(stamp(), "installed", name, binary["driver"], flush=True)
