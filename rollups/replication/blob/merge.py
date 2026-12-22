"""Run the five input variants on #166613. Reuse the exact CI and source installations."""

import argparse
import os
from pathlib import Path

from bench import shim
from measure_all import prepare_compiler
from rerun import stamp
from revisions import MARKER, mark
from run import sweep
from runner import VERSION_CONTROLS, call, capture, digest, env_for, fresh, toolchain

from blob_inputs import NAME, hashes
from merge_blob import CI, ROLES, SOURCE, SOURCE_HASH, earlier, order
from records import ROOT, check
from transfer_results import read


def measure(a, method, role, sizes):
    identity, prior = earlier(method, role, a.bridge, a.source)
    stem = method + "-" + role
    target = a.out / (stem + ".json.gz")
    if target.exists():
        return
    progress = a.out / (stem + ".progress")
    lab = a.lab
    print(stamp(), stem, "preparing", flush=True)
    with fresh(lab / ("task" if method == "ci" else "job-243")) as root:
        if method == "ci":
            archive = toolchain(root, prior["sha"], prior["archives"])
            env = env_for(lab, root)
            env.update(VERSION_CONTROLS, CARGO_NET_OFFLINE="true")
            compiler = call([root / "sysroot/bin/rustc", "-vV"], root, env).stdout
            info = dict(archives=archive, sha=prior["sha"], compiler=compiler)
        else:
            label = prior["label"]
            build = read(a.source / "builds" / (label + ".json"))
            env = prepare_compiler(lab, root, a.packs, build, label)
            mark(a.compiler_lab)
            lib = a.compiler_lab / "llvm/lib"
            check(lib.is_dir(), "missing LLVM")
            env["LD_LIBRARY_PATH"] = str(lib)
            info = dict(binaries=build["binaries"], label=label)
        task = dict(profile="check", scenario="full", benchmark=NAME)
        args, leaf = capture(lab, root, task, env)
        check(all(leaf["env"][k] == v for k, v in VERSION_CONTROLS.items()), "version controls")
        info.update(
            cargo=call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip(),
            valgrind=call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
            controls=VERSION_CONTROLS,
            tool=leaf["tool"],
            cargo_args=args,
            argv=[x.replace(str(lab), "$LAB") for x in leaf["args"]],
        )
        check(info == identity, "original tool or arguments changed")
        info.update(
            method=method,
            role=role,
            source=SOURCE_HASH,
            hashes=sizes,
            cpu=sorted(os.sched_getaffinity(0)),
        )
        sweep(lab, root, leaf, info, order(method, role), target, progress)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("compiler_lab", type=Path, nargs="?")
    parser.add_argument("packs", type=Path, nargs="?")
    parser.add_argument("out", type=Path)
    parser.add_argument("--arm", choices=["build", "ci", "both"], default="both")
    parser.add_argument("--bridge", type=Path, default=CI)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    if args.arm != "ci" and (not args.compiler_lab or not args.packs):
        parser.error("the source arm requires compiler_lab and packs")
    for name in ("lab", "compiler_lab", "packs", "out"):
        path = getattr(args, name)
        if path is not None:
            setattr(args, name, path.resolve())
    mark(args.lab)
    check(
        (args.lab / ".bridge").read_text() == MARKER and os.environ["KSR_ROLLUP"] == "166613",
        "use the CI comparison lab",
    )
    check(len(os.sched_getaffinity(0)) == 1, "pin worker to one CPU")
    check(
        not any(
            args.out.is_relative_to(d)
            for d in (ROOT, args.lab, args.compiler_lab, args.packs)
            if d is not None
        ),
        "write outside inputs",
    )
    args.out.mkdir(exist_ok=True, parents=True)
    check(digest(args.lab / "benchmarks" / NAME) == SOURCE_HASH, "benchmark files")
    shim(args.lab, 1)
    sizes = hashes()
    for key, roles in ROLES.items():
        if args.arm not in ("both", key):
            continue
        for role in roles:
            measure(args, key, role, sizes)
