"""Prepare opt-in offline snmalloc timing builds and check outputs on valid inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

if __package__:
    from . import ctest_build as native
else:
    import ctest_build as native

WORK = Path("runs/copy-phases")
OLD, NEW = native.CASES[native.KEYS.index("copy")][1:3]
ARMS = {0: "parent", 1: "S", 4: "L", 5: "SL"}
MODES = {"debug": [], "opt": ["-O2"]}
PERF = "src/test/perf/memcpy/memcpy.cc"
FUNC = "src/test/func/memcpy/func-memcpy.cc"
IMPL = "src/override/memcpy.cc"
UNIT = "src/kernsight_oracle.cc"
CHECKED = "src/kernsight_driver.cc"
DRIVERS = {"stock": PERF, "checked": CHECKED}
PROGRAMS = {"oracle": UNIT, "functional": FUNC, **DRIVERS}
COMMON = [
    "/usr/bin/g++",
    "-DMALLOC_USABLE_SIZE_QUALIFIER=const",
    '-DSNMALLOC_BACKTRACE_HEADER="execinfo.h"',
    "-DSNMALLOC_CHECK_CLIENT",
    "-DSNMALLOC_NO_REALLOCARR",
    "-DSNMALLOC_NO_REALLOCARRAY",
    "-DSNMALLOC_PLATFORM_HAS_GETENTROPY",
    "-DSNMALLOC_USE_PTHREAD_DESTRUCTORS",
    "-I/src/src",
    "-g0",
    "-std=gnu++20",
    "-fno-exceptions",
    "-fno-rtti",
    "-Wall",
    "-Wextra",
    "-Werror",
    "-Wundef",
    "-mcx16",
]


def sizes():
    values = list(range(64))
    rest = [
        *range(64, 256, 16),
        *range(256, 1024, 64),
        *range(1024, 8192, 256),
        *(2**i for i in range(13, 18)),
    ]
    values.extend(x + j for x in rest for j in (0, 5))
    if len(values) != 178 or values != sorted(set(values)):
        raise ValueError("Expected 178 strictly increasing lengths")
    return tuple(values)


def oracle_sizes():
    return sorted(
        {*sizes(), *range(1025), *(2**i + j for i in range(10, 18) for j in (-1, 0, 1, 5))}
    )


def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Stock fragment not found uniquely")
    return text.replace(old, new)


def implementation(before, after, arm):
    # The upstream tokens in this substitution are MIT licensed. See
    # results/copy-phases/LICENSE. Do not modify the bounds checks.
    if arm not in ARMS:
        raise ValueError("Unknown edit")
    checks = "if constexpr (checked)"
    assert before.count(checks) == after.count(checks) == 1
    if arm in (0, 5):
        return after if arm == 5 else before
    start = after.index("    // If this is a small size, use a jump table")
    original_start = before.index("    // If this is a small size, do byte-by-byte copies.")
    if (
        before[before.index(checks) : original_start].strip()
        != after[after.index(checks) : start].strip()
    ):
        raise ValueError("Bounds logic differs across snapshots")
    if "len >= 512" not in after or "LargestRegisterSize = 16;" not in after:
        raise ValueError("Unexpected architecture boundaries")
    if arm == 1:
        # S. Keep the new short branch and continue directly into the
        # original 16-byte loop for medium and long requests.
        guard = "    else if (!Arch::copy(dst, src, len))"
        end = after.index(guard, start)
        code = (
            after[:start]
            + after[start : after.index("    // If there's", start)]
            + "    else"
            + after[end + len(guard) :]
        )
    else:
        # L. Restore the parent's short-copy branch with the new spelling
        # of the register width. Leave the upstream x86 hook in place.
        old_part = before[
            original_start : before.index("    block_copy<LargestRegisterSize>", original_start)
        ]
        old_part = replace_one(
            old_part, "if (len < LargestRegisterSize)", "if (len < Arch::LargestRegisterSize)"
        )
        code = after[:start] + old_part + after[after.index("    // If there's", start) :]
    if not code.startswith(after[:start]) or code.count("check_bounds") != after.count(
        "check_bounds"
    ):
        raise ValueError("A shared check changed")
    return code


def checked_driver(source):
    return replace_one(
        source, "    memcpy_unchecked(dst, src, len);", "    memcpy_checked(dst, src, len);"
    )


def commands(mode):
    return {
        name: [
            *COMMON,
            *MODES[mode],
            "/src/" + path,
            "-Wl,--no-undefined",
            "-rdynamic",
            "-o",
            "/build/" + name,
            "-latomic",
        ]
        for name, path in PROGRAMS.items()
    }


def identity():
    return {
        p.name: native.digest(p)
        for p in (
            Path(__file__),
            Path(__file__).with_name("copy_oracle.cpp"),
            Path(native.__file__),
            native.MANIFEST,
        )
    }


def hashes(src):
    return {path: native.digest(src / path) for path in (IMPL, *PROGRAMS.values())}


def run(work, name, cmd, seconds, *, building=False):
    t = time.monotonic_ns()
    try:
        step = subprocess.run(
            native.launch(work, name, cmd, writable=building),
            env=native.variables(),
            capture_output=True,
            check=False,
            timeout=seconds,
        )
        stdout, stderr, code = step.stdout, step.stderr, step.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, code = exc.stdout or b"", exc.stderr or b"", None
    dur = time.monotonic_ns() - t
    return (
        {
            "code": code,
            "ns": dur,
            "stdout": hashlib.sha256(stdout).hexdigest(),
            "stderr": hashlib.sha256(stderr).hexdigest(),
        },
        stdout,
        stderr,
    )


def compile_one(work, mode, arm, prepared):
    token = mode + "-" + ARMS[arm]
    folder = work / token
    folder.mkdir()
    # The launcher mounts a volatile CTest directory on a read-only build.
    (folder / "build" / "Testing").mkdir(parents=True)
    (folder / "source").symlink_to(Path("..") / prepared.name, target_is_directory=True)
    job = {
        "arm": arm,
        "mode": mode,
        "input": hashes(prepared),
        "commands": commands(mode),
        "compiler": {},
        "tests": {},
        "binaries": {},
    }
    for name, cmd in job["commands"].items():
        log, out, err = run(work, token, cmd, 180, building=True)
        job["compiler"][name] = log
        (folder / (name + ".log")).write_bytes(out + b"\n" + err)
        if log["code"] != 0:
            print("Compilation stopped", token, name, flush=True)
            break
        job["binaries"][name] = native.digest(folder / "build" / name)
    if len(job["binaries"]) == 4:
        for name in ("oracle", "functional"):
            log, stdout, stderr = run(work, token, ["/build/" + name], 90)
            ok = log["code"] == 0
            (folder / (name + ".test")).write_bytes(stdout + b"\n" + stderr)
            if name == "oracle":
                n = len(oracle_sizes())
                ok = ok and stdout.strip() == f"bytes and returns OK {n} x 2".encode()
                log["lengths"] = n
            log["ok"] = ok
            job["tests"][name] = log
    job["ok"] = len(job["tests"]) == 2 and all(v["ok"] for v in job["tests"].values())
    print(
        token, job["ok"], round(sum(v["ns"] for v in job["compiler"].values()) / 1e9, 2), flush=True
    )
    return job


def build_all(root, folder, fetch=False):
    if len(os.sched_getaffinity(0)) != 1 or platform.machine() != "x86_64":
        raise ValueError("Pin to one x86-64 CPU")
    root.mkdir(parents=True, exist_ok=True)
    work = root / "build"
    work.mkdir()
    (work / "cmake").mkdir()
    parents = [native.sources(folder, work, key + ".tar.gz", fetch) for key in (OLD, NEW)]
    originals = [(p / IMPL).read_text() for p in parents]
    if (parents[0] / PERF).read_bytes() != (parents[1] / PERF).read_bytes() or (
        parents[0] / FUNC
    ).read_bytes() != (parents[1] / FUNC).read_bytes():
        raise ValueError("Different drivers")
    inputs = {}
    for arm, name in ARMS.items():
        target = work / ("source-" + name)
        shutil.copytree(parents[int(arm != 0)], target)
        (target / IMPL).write_text(implementation(*originals, arm))
        (target / CHECKED).write_text(checked_driver((target / PERF).read_text()))
        shutil.copyfile(Path(__file__).with_name("copy_oracle.cpp"), target / UNIT)
        inputs[arm] = target
    meta = {
        "sources": identity(),
        "archives": {k: native.META["archives"][k + ".tar.gz"]["sha256"] for k in (OLD, NEW)},
        "cpu": sorted(os.sched_getaffinity(0)),
        "compiler": subprocess.check_output(["/usr/bin/g++", "--version"], text=True).splitlines()[
            0
        ],
        "compiler_sha": native.digest(Path("/usr/bin/g++")),
    }
    with (root / "builds.json").open("x") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")
    with (root / "checks.jsonl").open("x") as f:
        for mode in MODES:
            for arm in ARMS:
                record = compile_one(work, mode, arm, inputs[arm])
                print(json.dumps(record), file=f, flush=True)
                if not record["ok"] and len(record["binaries"]) != 4:
                    raise ValueError("Incomplete build")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=WORK)
    cli.add_argument("--data", type=Path, default=Path("data/cppperf"))
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    build_all(args.out, args.data, args.fetch)
