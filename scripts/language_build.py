"""Isolated non-PGO builds of the six CPython bindings on a common compiler."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import language_data as data
from dbregress_build import MULTI, isolate, variables

ADD_ONE = b"int int_foo_int(int a) { return a + 1; }\n"
INCLUDE = f"/sdk/usr/include/{MULTI}"
LIBS = f"/sdk/usr/lib/{MULTI}"
TOOLS = ("gcc", "make", "ld", "bwrap")
SYSTEM_LIBS = (
    "libffi.so.8",
    "libbz2.so.1",
    "liblzma.so.5",
    "libz.so.1",
    "libc.so.6",
    "libcrypto.so.3",
)


def sdk(folder):
    base = folder / "sdk"
    libs = Path("usr/lib") / MULTI
    if not base.exists():
        with tempfile.TemporaryDirectory(dir=folder) as d:
            target = Path(d) / "sdk"
            for name, r in data.manifest().items():
                if r["category"] == "headers":
                    subprocess.run(["dpkg-deb", "-x", folder / name, target], check=True)
            for lib in ("ffi", "lzma", "bz2"):
                link = target / libs / ("lib" + lib + ".so")
                actual = link.readlink()
                if actual.parent != Path("."):
                    raise ValueError("Unexpected development link")
                source = Path("/") / libs / actual
                if not source.is_file():
                    raise ValueError("Missing system library " + actual.name)
                (target / libs / actual).symlink_to(source)
            target.rename(base)
    for name in ("ffi", "lzma", "bz2"):
        link = base / libs / ("lib" + name + ".so")
        if not link.is_file() or link.resolve().parent != (Path("/") / libs).resolve():
            raise ValueError("Unresolved system dependencies")
    for name in ("ffi.h", "ffitarget.h"):
        include = base / "usr/include"
        header = include / name
        if not header.exists():
            header.symlink_to(Path(MULTI) / name)
        if header.resolve(strict=True) != (include / MULTI / name).resolve(strict=True):
            raise ValueError("Incomplete libffi include directory")
    return base.resolve()


def plain():
    env = variables()
    del env["DBR_SQLITE_PATH"]
    env.update(
        {
            "LC_ALL": "C.UTF-8",
            "LANG": "C.UTF-8",
            "TZ": "UTC",
            "PYTHONHASHSEED": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return env


def build_env():
    return {
        **plain(),
        "CC": "gcc",
        "CFLAGS": "-O2 -g0",
        "CPPFLAGS": f"-I{INCLUDE} -I/sdk/usr/include",
        "C_INCLUDE_PATH": f"{INCLUDE}:/sdk/usr/include",
        "LIBRARY_PATH": LIBS,
        "LDFLAGS": f"-L{LIBS}",
        "PKG_CONFIG_PATH": f"{LIBS}/pkgconfig",
        "PKG_CONFIG_SYSROOT_DIR": "/sdk",
        "SOURCE_DATE_EPOCH": "1700000000",
    }


def commands():
    return [
        ["sh", "./configure", "--prefix=/build/local", "--without-ensurepip", "--with-system-ffi"],
        ["make", "-j1"],
        ["gcc", "-shared", "-O2", "-fPIC", "-o", "increment.so", "increment.c"],
    ]


def host():
    system_dir = Path("/usr/lib") / MULTI
    return {
        "machine": platform.machine(),
        "system": platform.system(),
        "compiler": subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
        "compiler_host": {f: data.sha(Path(shutil.which(f)).read_bytes()) for f in TOOLS},
        "libraries": {f: data.sha((system_dir / f).read_bytes()) for f in SYSTEM_LIBS},
        "build_program": data.sha(Path(__file__).read_bytes()),
        "sources": data.sha(Path(data.__file__).read_bytes()),
        "env": build_env(),
        "commands": commands(),
        "increment": data.sha(ADD_ONE),
        "manifest": data.sha(data.MANIFEST.read_bytes()),
    }


def wrapper(tree, sdk):
    return [
        *isolate(),
        "--symlink",
        str(Path("/usr/bin/which").resolve()),
        "/etc/alternatives/which",
        "--ro-bind",
        sdk,
        "/sdk",
        "--bind",
        tree,
        "/build",
        "--chdir",
        "/build",
        "--",
    ]


def runtime(tree, path=None, files=None):
    """An isolated root with a fresh temporary directory. No writable input or build tree."""
    mounts = []
    env = plain()
    if path is not None:
        mounts += ["--ro-bind", path, "/module"]
        env["PYTHONPATH"] = "/module"
    for target, src in (files or {}).items():
        mounts += ["--ro-bind", src, target]
    return [
        *isolate(),
        "--ro-bind",
        tree,
        "/build",
        *mounts,
        "--chdir",
        "/tmp",
        "--",
        "/build/python",
        "-B",
        "-s",
    ], env


def probe(tree, role):
    cmd, env = runtime(tree)
    modules = (
        ("ctypes", "_ctypes", "_ctypes_test", "_testcapi", "hashlib", "zlib", "_bz2", "_lzma")
        if role != "tarnew"
        else ("tarfile", "bz2", "lzma", "hashlib", "zlib", "_testcapi", "math", "_asyncio")
    )
    program = (
        "import json,sys," + ",".join(modules) + "\n"
        "print(json.dumps(dict(version=sys.version,executable=sys.executable,"
        f"modules={{m:__import__(m).__file__ for m in {modules!r}}},"
        "digest=hashlib.sha256.__module__)))"
    )
    result = subprocess.run(
        [*cmd, "-c", program], capture_output=True, env=env, timeout=60, check=False
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf8", "replace")[-1300:])
    r = json.loads(result.stdout)
    if r["executable"] != "/build/python" or any(
        not v.startswith("/build/") for v in r["modules"].values()
    ):
        raise ValueError("Runtime provenance mismatch")
    return r


def artifacts(tree, report):
    files = [
        "python",
        "increment.so",
        "Makefile",
        "pyconfig.h",
        *[f.removeprefix("/build/") for f in report["modules"].values()],
    ]
    for p in ("Lib", "build"):
        for f in sorted((tree / p).rglob("*")):
            if f.is_file() and f.suffix in (".so", ".py"):
                files.append(str(f.relative_to(tree)))
    records = {k: data.sha((tree / k).read_bytes()) for k in sorted(set(files))}
    return {
        "files": len(records),
        "runtime": data.sha(json.dumps(records, sort_keys=True).encode()),
        "executable": records["python"],
        "increment": records["increment.so"],
    }


def entry(folder, sdk, cache, specs, role, machine):
    target = cache / "cpython" / role
    account = cache / "cpython" / (role + ".json")
    revision = "intro" if role == "repair" else role
    header = {
        "role": role,
        "source": data.manifest()[revision + ".tar.gz"]["rev"],
        "host": data.sha(json.dumps(machine, sort_keys=True).encode()),
        "body": specs["patches"]["tar"]["7"]
        if role == "tarnew"
        else specs["patches"]["ctypes"][role],
    }
    if account.exists():
        info = json.loads(account.read_text())
        if (
            info["id"] != header
            or probe(target.resolve(), role) != info["probe"]
            or artifacts(target, info["probe"]) != info["artifacts"]
        ):
            raise ValueError("Build cache does not match")
        return info
    if target.exists():
        raise ValueError("Unrecorded cache entry")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        tree = Path(temp).resolve() / "build"
        tree.mkdir()
        data.cpython(folder, revision, tree)
        if role == "tarnew":
            # Modern libc declares sinpi in math.h. Rename the private
            # helper in this 2018 interpreter, common to all eight masks.
            unit = tree / "Modules" / "mathmodule.c"
            old = unit.read_bytes()
            if old.count(b"sinpi(") != 4 or old.count(b"sinpi") != 4:
                raise ValueError("Changed math helper")
            unit.write_bytes(old.replace(b"sinpi(", b"ks_local_sinpi("))
        if role == "repair":
            src = tree / data.CTR
            src.write_bytes(data.repair(src.read_bytes()))
        if (
            data.sha((tree / (data.TAR if role == "tarnew" else data.CTR)).read_bytes())
            != header["body"]
        ):
            raise ValueError("Unexpected runtime source")
        (tree / "increment.c").write_bytes(ADD_ONE)
        for j, cmd in enumerate(commands()):
            logfile = cache / f"{role}-{j}.log"
            with logfile.open("wb") as f:
                proc = subprocess.run(
                    [*wrapper(tree, sdk), *cmd],
                    env=build_env(),
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    timeout=1800,
                    check=False,
                )
            if proc.returncode:
                print(logfile.read_text(errors="replace")[-1700:], flush=True)
                raise RuntimeError(f"Build of {role} at stage {j} failed")
            print(role, cmd[0], round(time.monotonic() - start, 1), flush=True)
        check = probe(tree, role)
        info = {"id": header, "probe": check, "artifacts": artifacts(tree, check)}
        target.parent.mkdir(exist_ok=True, parents=True)
        tree.rename(target)
    data.save(account, info)
    print(role, check["version"], check["digest"], flush=True)
    return info


def verify(cache, specs, doc):
    if doc["host"] != host():
        raise ValueError("Changed build environment")
    for i in range(8):
        if (
            data.sha((cache / "tar" / str(i) / "tarfile.py").read_bytes())
            != specs["patches"]["tar"][str(i)]
        ):
            raise ValueError("Tar module differs")
    for role in data.BUILDS:
        info = doc["bindings"][role]
        tree = (cache / "cpython" / role).resolve()
        if (
            probe(tree, role) != info["probe"]
            or artifacts(tree, info["probe"]) != info["artifacts"]
        ):
            raise ValueError("Runtime cache differs")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    data.options(cli)
    cli.add_argument("--only", choices=data.BUILDS, nargs="+")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data.acquire(args.data)
    target = args.out / "build.json"
    specs = json.loads((args.out / "inputs.json").read_text())
    data.validate(specs)
    if args.verify:
        verify(args.cache, specs, json.loads(target.read_text()))
        return
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Select a single logical CPU before building")
    args.cache.mkdir(exist_ok=True, parents=True)
    headers = sdk(args.data)
    machine = host()
    doc = {"host": machine, "bindings": {}}
    for role in args.only or ("tarnew", *data.CTYPES):
        doc["bindings"][role] = entry(args.data, headers, args.cache, specs, role, machine)
    if args.only is None:
        verify(args.cache, specs, doc)
        data.save(target, doc)


if __name__ == "__main__":
    main()
