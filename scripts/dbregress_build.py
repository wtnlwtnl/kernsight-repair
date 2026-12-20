"""Compile isolated historical SQLite runners. Compilation selects the partition, never timing."""

from __future__ import annotations

import argparse
import functools
import json
import platform
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import dbregress_data as data

SDK = "tcl8.6-dev_8.6.16+dfsg-1_amd64.deb"
TCL_URL = "https://deb.debian.org/debian/pool/main/t/tcl8.6/" + SDK
TCL_SHA = "678693f4e23a5f42323f28820204f85ef85c12a0502362d89f796365b45f5d2f"
MULTI = "x86_64-linux-gnu"
TCL_DIR = f"/sdk/usr/lib/{MULTI}/tcl8.6"


def sdk(folder, fetch):
    deb = data.obtain(folder / SDK, TCL_URL, TCL_SHA, fetch)
    base = folder / "tcl"
    if not base.exists():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            dest = Path(tmp) / "sdk"
            subprocess.run(["dpkg-deb", "-x", deb, dest], check=True)
            dest.rename(base)
    if not (base / "usr/lib" / MULTI / "tcl8.6/tclConfig.sh").is_file():
        raise ValueError("Tcl configuration missing")
    return base.resolve()


def isolate():
    args = [
        "bwrap",
        "--unshare-all",
        "--new-session",
        "--die-with-parent",
        "--cap-drop",
        "ALL",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
    ]
    for system in ("/usr", "/bin", "/lib", "/lib64"):
        if Path(system).exists():
            args.extend(["--ro-bind", system, system])
    for alias in ("awk", "cc"):
        target = Path("/usr/bin", alias).resolve(strict=True)
        if target.parent != Path("/usr/bin"):
            raise ValueError("Unexpected compiler tool")
        args += ["--symlink", str(target), "/etc/alternatives/" + alias]
    return args


def variables():
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": "/tmp",
        "TMPDIR": "/tmp",
        "LANG": "C",
        "LC_ALL": "C",
        "TZ": "UTC",
        "DBR_SQLITE_PATH": "/tmp/case.db",
    }


def build_cmd(tree, sdk, *cmd, timeout=360):
    args = [
        *isolate(),
        "--ro-bind",
        sdk,
        "/sdk",
        "--bind",
        tree,
        "/build",
        "--chdir",
        "/build",
        "--",
        *cmd,
    ]
    env = {
        **variables(),
        "C_INCLUDE_PATH": "/sdk/usr/include/tcl8.6",
        "LIBRARY_PATH": f"/sdk/usr/lib/{MULTI}",
        "SOURCE_DATE_EPOCH": "1700000000",
    }
    return subprocess.run(args, env=env, capture_output=True, timeout=timeout, check=False)


def restore(folder, item, version, tree, units=()):
    rev = item["versions"][version]
    _, candidate = data.unpack(folder / (rev + ".tar.gz"), rev, tree)
    if not units:
        return
    if version != "candidate":
        raise ValueError("Restore only from the parent")
    _, base = data.unpack(folder / (item["versions"]["base"] + ".tar.gz"), item["versions"]["base"])
    split = data.units(base, candidate)
    if split != item["units"]:
        raise ValueError("Source inventory changed")
    for name, raw in data.replace(base, candidate, split, units).items():
        target = tree / name
        if raw is None:
            target.unlink()
        else:
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(raw)


def build_steps(item):
    flags = ["-O2", "-DNDEBUG", *item["flags"]]
    return [
        [
            "sh",
            "./configure",
            "--disable-shared",
            "--with-tcl=" + TCL_DIR,
            "CFLAGS=" + " ".join(flags),
        ],
        ["make", "-j1", "sqlite3.c"],
        ["gcc", *flags, "-I.", "driver.c", "sqlite3.c", "-lm", "-ldl", "-lpthread", "-o", "runner"],
    ]


def make(tree, sdk, item, driver, until=3):
    if data.digest(driver) != item["fixtures"]["driver.c"]:
        raise ValueError("Driver changed")
    with (tree / "driver.c").open("xb") as f:
        f.write(driver)
    for cmd in build_steps(item)[:until]:
        proc = build_cmd(tree, sdk, *cmd)
        if proc.returncode:
            log = (proc.stdout + b"\n" + proc.stderr).decode("utf8", "replace")
            return {
                "ok": False,
                "step": cmd[0],
                "code": proc.returncode,
                "tail": "\n".join(log.splitlines()[-24:])[-1800:],
            }
    files = ["sqlite3.c", "sqlite3.h"] if until >= 2 else []
    if until >= 3:
        files.append("runner")
    if any((tree / name).is_symlink() or not (tree / name).is_file() for name in files):
        raise ValueError("Unexpected build output")
    return {
        "ok": True,
        "artifacts": {name: data.digest((tree / name).read_bytes()) for name in files},
    }


def choose(n, attempt):
    """Return the finest prescribed partition whose entire binary table builds."""
    for k in range(min(n, 3), 0, -1):
        groups = data.partitions(n, k)
        cells = {}
        for mask in range(1, 1 << k):
            selected = tuple(j for i, g in enumerate(groups) if (1 << i) & mask for j in g)
            entry = attempt(selected)
            if not entry["ok"]:
                break
            cells[str(mask)] = entry["key"]
        else:
            return groups, cells
    return [], {}


def materialize(folder, sdk, item, inputs, dest, cache):
    """Construction and memoization are independent of measurement and test outcomes."""
    name = item["name"]
    keys = {}
    records = []
    directory = cache / name
    directory.mkdir(exist_ok=True, parents=True)
    for k in data.STAGES + ("setup",):
        file = directory / k
        if not file.exists():
            file.write_bytes(inputs[k])
        if data.digest(file.read_bytes()) != item["fixtures"][k]:
            raise ValueError("Wrong input")

    @functools.cache
    def compile_one(role, units):
        key = role if not units else "r-" + "-".join(map(str, units))
        log = directory / (key + ".json")
        target = directory / key
        header = {"key": key, "role": role, "units": list(units), "input": data.signature(item)}
        if log.exists():
            r = json.loads(log.read_text())
            if any(r[k] != v for k, v in header.items()):
                raise ValueError("Inconsistent cache record")
            if r["ok"] and data.digest(target.read_bytes()) != r["artifacts"]["runner"]:
                raise ValueError("Cached executable differs")
        else:
            started = time.monotonic()
            with tempfile.TemporaryDirectory(dir=cache) as d:
                tree = Path(d).resolve()
                restore(folder, item, role, tree, units)
                status = make(tree, sdk, item, inputs["driver.c"])
                if not status["ok"]:
                    print(name, key, status["step"], status["tail"][-250:], flush=True)
                    if status["step"] == "sh" or "bwrap:" in status["tail"] or not units:
                        raise RuntimeError("Check environmental failure before continuing")
                else:
                    shutil.copy2(tree / "runner", target)
                r = {**header, **status}
            data.save(log, r)
            print(name, key, r["ok"], round(time.monotonic() - started, 1), flush=True)
        records.append(r)
        return r

    for role in data.BOUNDARY:
        entry = compile_one(role, ())
        keys[role] = entry["key"]
    groups, cells = choose(len(item["units"]), lambda units: compile_one("candidate", units))
    result = {"name": name, "groups": groups, "versions": {**keys, **cells}, "builds": records}
    data.save(dest / "builds" / (name + ".json"), result)
    return result


def host():
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "compiler": subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
        "compiler_sha": data.digest(Path(shutil.which("gcc")).read_bytes()),
        "sdk": TCL_SHA,
        "recipe": data.digest(Path(__file__).read_bytes()),
        "sources": data.digest(Path(data.__file__).read_bytes()),
    }


def options(cli):
    cli.add_argument("--data", type=Path, default=Path("data/dbregress"))
    cli.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    cli.add_argument("--cache", type=Path, default=Path("runs/dbregress-bin"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options(parser)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--probe", choices=data.BOUNDARY)
    parser.add_argument("--rows", type=int, nargs="+", choices=range(12))
    args = parser.parse_args()
    archive = data.acquire(args.data, args.fetch)
    headers = sdk(args.data, args.fetch)
    records = json.loads((args.out / "sources.json").read_text())
    data.validate(records)
    args.cache.mkdir(parents=True, exist_ok=True)
    if not args.probe:
        data.save(args.cache / "host.json", host())
    completed = []
    for i, (item, (spec, inputs)) in enumerate(zip(records, data.fixtures(archive), strict=True)):
        if args.rows and i not in args.rows:
            continue
        if any(item[k] != v for k, v in spec.items()):
            raise ValueError("Changed case")
        if args.probe:
            with tempfile.TemporaryDirectory(dir=args.cache) as d:
                tree = Path(d).resolve()
                restore(args.data, item, args.probe, tree)
                m = make(tree, headers, item, inputs["driver.c"], 2)
                print(i, item["name"], m["ok"], m.get("tail", ""), flush=True)
            continue
        completed.append(materialize(args.data, headers, item, inputs, args.out, args.cache))
    if len(completed) == len(records):
        data.save(args.out / "build.json", {"host": host(), "cases": completed})


if __name__ == "__main__":
    main()
