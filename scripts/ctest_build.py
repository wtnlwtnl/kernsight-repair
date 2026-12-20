"""Compile the four frozen CppPerf comparisons offline, without running their test suites."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifests/cppperf.json"
META = json.loads(MANIFEST.read_bytes())
CASES = tuple(META["cases"])
KEYS = ("prime", "power", "copy", "pool")
SIDES = ("old", "new")


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        while block := f.read(2**20):
            h.update(block)
    return h.hexdigest()


def download(folder, key, fetch):
    info = META["archives"][key]
    path = folder / key
    if fetch and not path.is_file():
        import requests

        r = requests.get(info["url"], timeout=120)
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != info["sha256"]:
            raise ValueError("Download failed verification")
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(r.content)
    if digest(path) != info["sha256"]:
        raise ValueError("Archive failed verification")
    return path


def sources(folder, work, key, fetch):
    archive = download(folder, key, fetch)
    out = work / ("source-" + key.removesuffix(".tar.gz"))
    if out.exists():
        return out
    with tempfile.TemporaryDirectory(dir=work) as tmp, tarfile.open(archive, "r:gz") as t:
        if not all(x.isdir() or x.isfile() for x in t):
            raise ValueError("Unexpected link in source")
        t.extractall(tmp, filter="data")
        (root,) = Path(tmp).iterdir()
        if not (root / "CMakeLists.txt").is_file():
            raise ValueError("Incomplete source")
        root.rename(out)
    return out


def cmake(folder, work, fetch):
    wheel = download(folder, "cmake.whl", fetch)
    out = work / "cmake"
    if out.exists():
        return out
    with tempfile.TemporaryDirectory(dir=work) as tmp, zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            if name.startswith(("cmake/data/bin/", "cmake/data/share/")):
                z.extract(name, tmp)
        base = Path(tmp) / "cmake/data"
        for name in ["cmake", "ctest", "cpack"]:
            (base / "bin" / name).chmod(0o755)
        base.rename(out)
    return out


def launch(work, token, params, *, writable=False, dependency=False):
    work = work.resolve(strict=True)
    p = work / token
    source = p / "source"
    args = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--cap-drop",
        "ALL",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/dev/shm",
    ]
    for folder in ("/usr", "/bin", "/lib", "/lib64"):
        if Path(folder).exists():
            args.extend(("--ro-bind", folder, folder))
    for name in ("cc", "c++", "awk"):
        link = Path("/usr/bin", name).resolve(strict=True)
        if link.parent != Path("/usr/bin"):
            raise ValueError("Unknown compiler location")
        args.extend(("--symlink", str(link), "/etc/alternatives/" + name))
    for root in ("system/cpu",):
        path = "/sys/devices/" + root
        if Path(path).exists():
            args.extend(("--ro-bind", path, path))
    args.extend(
        (
            "--ro-bind",
            str(work / "cmake"),
            "/tools",
            "--ro-bind",
            str(source.resolve(strict=True)),
            "/src",
        )
    )
    args.extend(("--bind" if writable else "--ro-bind", str(p / "build"), "/build"))
    if not writable:
        args.extend(("--tmpfs", "/build/Testing"))
    if token == "gtest" or dependency:
        args.extend(
            ("--bind" if token == "gtest" else "--ro-bind", str(work / "gtest/install"), "/gtest")
        )
    args.extend(("--chdir", "/build", "--", *params))
    return args


def variables():
    return {
        "HOME": "/tmp",
        "PATH": "/tools/bin:/usr/bin:/bin",
        "LANG": "C",
        "TZ": "UTC",
        "TMPDIR": "/tmp",
        "OMP_NUM_THREADS": "1",
        "OMP_THREAD_LIMIT": "1",
        "CTEST_PARALLEL_LEVEL": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "CC": "/usr/bin/gcc",
        "CXX": "/usr/bin/g++",
    }


def run_step(work, token, step, params, dependency=False):
    args = launch(work, token, params, writable=True, dependency=dependency)
    print(token, step, flush=True)
    start = time.monotonic()
    log = work / token / (step + ".log")
    try:
        with log.open("wb") as f:
            code = subprocess.run(
                args, check=False, env=variables(), stdout=f, stderr=f, timeout=4000
            ).returncode
    except subprocess.TimeoutExpired:
        code = "timeout"
    elapsed = round(time.monotonic() - start, 3)
    result = {"params": params, "code": code, "wall_s": elapsed, "log_sha256": digest(log)}
    print(token, step, code, elapsed, flush=True)
    if code != 0:
        tail = log.read_bytes().decode(errors="replace").splitlines()
        selected = [
            l
            for l in tail
            if re.search(
                r"error:|fatal|Error|Could not|Permission denied|not found|incompatible",
                l,
                re.IGNORECASE,
            )
        ]
        result["messages"] = [l[:240] for l in (selected[:8] or tail[-8:])]
        print("\n".join(result["messages"][:4]), flush=True)
    return result


def build(folder, work, case, side, fetch, *, extra=()):
    dependency = case == "pool"
    if dependency and not build(folder, work, "gtest", "new", fetch):
        return False
    if case == "gtest":
        token = "gtest"
        key = "gtest.tar.gz"
        flags = ["-DCMAKE_INSTALL_PREFIX=/gtest", "-DBUILD_GMOCK=OFF"]
    else:
        token = f"{case}-{side}"
        key = CASES[KEYS.index(case)][1 + SIDES.index(side)] + ".tar.gz"
        flags = {
            "prime": ["-DBUILD_TESTS=ON"],
            "pool": [
                "-DBUILD_TESTING=ON",
                "-DHWY_ENABLE_TESTS=ON",
                "-DHWY_SYSTEM_GTEST=ON",
                "-DCMAKE_PREFIX_PATH=/gtest",
            ],
        }.get(case, [])
    p = work / token
    p.mkdir(parents=True, exist_ok=True)
    if token == "gtest":
        (p / "install").mkdir(exist_ok=True)
    src = sources(folder, work, key, fetch)
    if not (p / "source").exists():
        (p / "source").symlink_to(Path("..") / src.name, target_is_directory=True)
    if (p / "source").resolve() != src.resolve():
        raise ValueError("Wrong project binding")
    (p / "build").mkdir(exist_ok=True)
    commands = {
        "configure": [
            "cmake",
            "-S",
            "/src",
            "-B",
            "/build",
            "-DCMAKE_BUILD_TYPE=Debug",
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            "-DCMAKE_C_FLAGS_DEBUG=-g0",
            "-DCMAKE_CXX_FLAGS_DEBUG=-g0",
            *flags,
            *extra,
        ],
        "compile": ["cmake", "--build", "/build", "--parallel", "1"],
    }
    if token == "gtest":
        commands["install"] = ["cmake", "--install", "/build"]
    status = p / "build.json"
    if status.exists():
        previous = json.loads(status.read_bytes())
        if previous["ok"]:
            if previous["commands"] != commands or previous["source"] != key:
                raise ValueError("Do not reuse a build under different options")
            return True
    result = {"token": token, "source": key, "commands": commands, "steps": {}, "ok": False}
    for step, params in commands.items():
        current = run_step(work, token, step, params, dependency)
        result["steps"][step] = current
        if current["code"]:
            break
    else:
        result["ok"] = True
    status.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result["ok"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, default=Path("runs/ctest/build"))
    p.add_argument("--data", type=Path, default=Path("data/cppperf"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--cases", nargs="+", choices=KEYS, default=KEYS)
    p.add_argument("--sides", nargs="+", choices=SIDES, default=SIDES)
    a = p.parse_args()
    a.work.mkdir(exist_ok=True, parents=True)
    cmake(a.data, a.work, a.fetch)
    print("available CPUs", sorted(os.sched_getaffinity(0)), flush=True)
    ok = True
    for key in a.cases:
        for s in a.sides:
            ok = build(a.data, a.work, key, s, a.fetch) and ok
    if not ok:
        raise SystemExit("At least one unsuccessful build")


if __name__ == "__main__":
    main()
