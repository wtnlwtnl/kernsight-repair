"""Run the pinned Rust compiletest harness on immutable compiler snapshots."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

from assets import TARGET, sha256
from measure import details
from rerun import stamp
from runner import digest, fresh
from snapshots import expected
from trees import LOCK, verify_lab

from records import ROOT, check
from runtime_pass import positive_batches, verify_sources
from ui_results import (
    DIRECTORIES,
    EDITION,
    EXCLUDED,
    FILES,
    HERE,
    IGNORED_DIR,
    LABELS,
    LIBRARY,
    batches,
    command,
    evaluate,
    panic_files,
    panic_options,
    read,
    stream,
)


def catalog(lab):
    verify_lab(lab)
    source = lab / "source"
    ui = source / "tests/ui"
    markers = [
        f.parent.relative_to(ui).as_posix() + "/"
        for d in DIRECTORIES
        for f in (ui / d).rglob("compiletest-ignore-dir")
    ]
    check(markers == [IGNORED_DIR], "upstream discovery markers")
    names = list(FILES)
    for name in DIRECTORIES:
        for p in (ui / name).rglob("*.rs"):
            path = p.relative_to(ui)
            if (
                "auxiliary" in path.parts
                or p.name.startswith((".", "#", "~"))
                or path.as_posix() == EXCLUDED
            ):
                continue
            check(p.is_file() and not p.is_symlink(), "unexpected file")
            names.append(path.as_posix())
    check(len(set(names)) == len(names) and all((ui / n).is_file() for n in names), "test roster")
    panic_names = {name for name in names if b"run-fail" in (ui / name).read_bytes()}
    check(panic_names == (panic_files().keys() | EDITION.keys()), "runtime directive list")
    stage0 = source / "build" / TARGET / "stage0/bin"
    llvm = lab / "llvm/bin/llvm-config"

    def config(name):
        return subprocess.check_output([llvm, name], env={"PATH": "/usr/bin:/bin"}, text=True).strip()

    return dict(
        files=sorted(names),
        source=LOCK["src.tgz"]["sha256"],
        ui=digest(ui),
        driver=digest(source / "src/tools/compiletest"),
        auxiliary=digest(source / "tests/auxiliary"),
        lock=sha256(source / "Cargo.lock"),
        cargo=sha256(stage0 / "cargo"),
        rustc=sha256(stage0 / "rustc"),
        llvm=config("--version"),
        components=config("--components"),
    )


def native(source, root, env):
    shared = root / "native"
    shared.mkdir()
    subprocess.run(
        ["cc", "-c", "-fPIC", "-o", "helpers.o", source / "tests/auxiliary/rust_test_helpers.c"],
        cwd=shared,
        env=env,
        check=True,
    )
    subprocess.run(
        ["ar", "rcs", "librust_test_helpers.a", "helpers.o"], cwd=shared, env=env, check=True
    )
    return sha256(shared / "librust_test_helpers.a")


def check_batch(root, source, env, key, files, spec, driver, out, info):
    if key.startswith("run-pass-"):
        check(
            info.get("library") == LIBRARY and files == positive_batches()[key],
            "expected linked, pinned positive test batch",
        )
        options = panic_options(spec)
    elif key in ("panic", "edition"):
        pins = panic_files() if key == "panic" else EDITION
        check(
            files == list(pins)
            and all(sha256(source / "tests/ui" / n) == h for n, h in pins.items()),
            "runtime source mismatch",
        )
        options = panic_options(spec)
    else:
        options = command(spec)
    dest = out / f"{info['label']}-{key}.json.gz"
    record = dict(**info, batch=key, options=options)
    if dest.exists():
        prior = read(dest)
        check(
            all(prior[k] == v for k, v in record.items())
            and prior.get("library") == record.get("library"),
            "changed prior run",
        )
        evaluate(files, prior["events"], prior["status"])
        return
    print(stamp(), info["label"], key, len(files), flush=True)
    with fresh(root / "work") as work:
        (work / "test/ui").mkdir(parents=True)
        paths = dict(
            root=root,
            sysroot=root / "sysroot",
            source=source,
            work=work,
            llvm=source.parent / "llvm/bin",
            stage0=source / "build" / TARGET / "stage0/bin",
        )
        args = [arg.format_map(paths) for arg in options]
        record["start"] = stamp()
        process = subprocess.run(
            [driver, *args, *files], cwd=source, env=env, timeout=1800, capture_output=True
        )
        record["finish"] = stamp()
        record["status"] = process.returncode
        if process.returncode:
            print(process.stderr.decode(errors="replace")[:1300], flush=True)
        output = process.stdout.decode()
        if process.returncode:
            (out / f"{info['label']}-{key}.raw").write_text(output)
        events = stream(output)
        evaluate(files, events, process.returncode)
        if process.returncode:
            print([r["name"] for r in events if r["event"] == "failed" and "name" in r], flush=True)
        record["events"] = events
        record["stderr_sha256"] = hashlib.sha256(process.stderr).hexdigest()
        print(stamp(), key, events[-1], flush=True)
    part = dest.with_suffix(".partial")
    part.write_bytes(gzip.compress(json.dumps(record, sort_keys=True).encode(), mtime=0))
    part.replace(dest)


def run(
    lab,
    builds,
    packs,
    driver,
    scratch,
    out,
    labels,
    only,
    panic_controls,
    rust_src,
    edition_controls,
    positive_controls=False,
):
    spec = read(HERE)
    check(catalog(lab) == spec, "inputs changed")
    source = lab / "source"
    if positive_controls:
        check(rust_src and not (panic_controls or edition_controls), "need linked source condition")
        verify_sources(source / "tests/ui")
    check(
        not out.is_relative_to(ROOT) and not scratch.is_relative_to(ROOT), "use private directories"
    )
    for folder in (scratch, out):
        folder.mkdir(exist_ok=True, parents=True)
    for label in labels:
        check(
            label not in {"fuse", "inline"} or rust_src, "Fuse and Inline use the linked comparison"
        )
        package = packs / (label + ".tar.zst")
        data = read(builds / (label + ".json"))
        check(
            data["label"] == label
            and data["tree"] == expected(label)
            and sha256(package) == data["pack"],
            "foreign snapshot",
        )
        with fresh(scratch / "suite") as root:
            sysroot = root / "sysroot"
            for folder in (sysroot, root / "tmp", root / "home"):
                folder.mkdir()
            subprocess.run(["tar", "--zstd", "-xf", package, "-C", sysroot], check=True)
            check(details(sysroot) == data["binaries"], "compiler identity")
            env = dict(
                PATH="/usr/bin:/bin",
                HOME=str(root / "home"),
                TMPDIR=str(root / "tmp"),
                LC_ALL="C.UTF-8",
                TZ="UTC",
                LD_LIBRARY_PATH=str(lab / "llvm/lib"),
                RUST_TEST_THREADS="1",
                RAYON_NUM_THREADS="1",
                CARGO_NET_OFFLINE="true",
                NO_COLOR="1",
            )
            helper = native(source, root, env)
            info = dict(
                inputs=sha256(HERE),
                label=label,
                harness=sha256(driver),
                helper=helper,
                binaries=data["binaries"],
                pack=data["pack"],
            )
            if rust_src:
                location = sysroot / "lib/rustlib/src/rust"
                location.parent.mkdir()
                check(digest(source / "library") == LIBRARY, "unexpected library tree")
                location.symlink_to(source, target_is_directory=True)
                info["library"] = LIBRARY
                check((location / "library/std/src/lib.rs").is_file(), "missing std source")
            if positive_controls:
                menu = positive_batches().items()
            elif panic_controls:
                menu = [("panic", list(panic_files()))]
            elif edition_controls:
                menu = [("edition", list(EDITION))]
            else:
                menu = batches(spec["files"])
            for key, files in menu:
                if not only or key in only:
                    check_batch(root, source, env, key, files, spec, driver, out, info)
            if rust_src:
                check(
                    location.readlink() == source and digest(source / "library") == LIBRARY,
                    "changed standard library",
                )
            check(details(sysroot) == data["binaries"], "compiler changed")
    check(catalog(lab) == spec, "source changed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("lab", "builds", "packs", "driver", "scratch", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--labels", choices=(*LABELS, "fuse", "inline"), nargs="+", default=LABELS)
    p.add_argument("--only", nargs="+")
    controls = p.add_mutually_exclusive_group()
    controls.add_argument(
        "--edition-controls",
        action="store_true",
        help="include execution of the two edition-dependent panic tests only",
    )
    controls.add_argument(
        "--panic-controls",
        action="store_true",
        help="run the separate 20-file panic experiment, including execution of the test binaries",
    )
    controls.add_argument(
        "--positive-controls",
        action="store_true",
        help="use --rust-src and run pinned run-pass inputs only",
    )
    p.add_argument(
        "--rust-src",
        action="store_true",
        help="repeat with the standard library sources linked into the sysroot",
    )
    a = p.parse_args()
    run(
        *(f.resolve() for f in (a.lab, a.builds, a.packs, a.driver, a.scratch, a.out)),
        a.labels,
        a.only,
        a.panic_controls,
        a.rust_src,
        a.edition_controls,
        a.positive_controls,
    )
