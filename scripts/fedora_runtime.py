"""Prepare two historical pytest releases and run whole package tests without network."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import fedora_data as data
import live_trial as live

CHILD = Path(__file__).absolute().with_name("fedora_child.py")
LIMIT = 90
ARMS = ("installed", "P", "V", "PV")
ASSESS = (*ARMS, "D")
ALL = (*ASSESS, "previous")
HASH = 94782022
MARK = "@@fedora-test@@"


def arguments(p):
    live.rt.arguments(p)
    p.add_argument("--root", type=Path, default=Path("data/fedora"))
    p.add_argument("--live", type=Path, default=Path("results/live"))
    p.add_argument("--out", type=Path, default=Path("runs/fedora"))


def signature(r):
    return tuple(r[k] for k in ("n", "unique", "order", "outcomes", "events"))


def acceptable(r):
    return (
        "failure" not in r
        and r["exit"] == 0
        and r["n"] > 0
        and r["deselected"] == 0
        and r["steps"].get("call/passed", 0) > 0
        and not r["collection"].get("failed", 0)
        and all(not k.endswith("/failed") for k in r["steps"])
        and r["ns"][0] > 0
        and r["ns"][1] > 0
        and sum(r["ns"][:2]) <= r["ns"][2]
    )


def base(envs):
    py, packages = live.rt.environment(envs)
    path = Path(
        subprocess.check_output(
            [str(py), "-IB", "-c", "import sys;print(sys.base_prefix)"], text=True
        ).strip()
    ).resolve()
    if not path.is_absolute() or path == Path("/") or not (path / "bin/python3.10").is_file():
        raise ValueError("Use the locked CPython environment")
    return path, packages


@contextmanager
def setup(args):
    inputs = data.recover(args.root, verify=True)
    packages = data.installed(args.root)
    python, versions = base(args.envs)
    with live.builds(args) as (variants, _, identity), tempfile.TemporaryDirectory() as tmp:
        # D is constructed separately to preserve the exact earlier comparison.
        folder = Path(tmp) / "D"

        shutil.copytree(variants["installed"], folder, copy_function=os.link)
        file = folder / live.rt.FOCUS
        live.rt.fi.place(file, live.rt.edit(file.read_text(), "D").encode())
        code = {k: variants[k] for k in ALL if k != "D"} | {"D": folder}
        hashes = {k: live.rt.sha(live.rt.fi.tree_map(p)) for k, p in code.items()}
        if any(hashes[k] != identity["builds"][k] for k in code if k != "D"):
            raise ValueError("Unexpected source identity")
        metadata = {
            "trees": inputs,
            "wheels": packages,
            "builds": hashes,
            "python": versions[0],
            "bwrap": subprocess.check_output(["bwrap", "--version"], text=True).strip(),
            "platform": platform.system(),
            "machine": platform.machine(),
        }
        # Never pass a host account database into an untrusted package test.
        passwd = Path(tmp) / "passwd"
        passwd.write_text(f"runner:x:{os.getuid()}:{os.getgid()}:Test runner:/tmp/home:/bin/sh\n")
        yield Runner(python, code, args.root, passwd), metadata


class Runner:
    def __init__(self, py, code, root, passwd):
        self.passwd = passwd
        self.python = py
        self.code = code
        self.root = root.absolute()
        self.packages = data.load()

    def command(self, name, arm):
        spec = self.packages[name]
        args = [
            "bwrap",
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
        ]
        for p in (
            "/usr",
            "/lib",
            "/lib64",
            "/bin",
            "/etc/localtime",
            "/etc/ld.so.cache",
            "/etc/services",
        ):
            if Path(p).exists():
                args += ["--ro-bind", p, p]
        roots = [
            (self.python, "/runtime"),
            (self.root / "trees" / name, "/installed-suite"),
            (self.code[arm], "/framework"),
            (CHILD, "/runner.py"),
            (self.passwd, "/etc/passwd"),
            (self.root / "trees/sh", "/sh"),
            (self.root / "trees/func-timeout", "/func-timeout"),
            (self.root / "trees/scspell3k", "/spelling"),
            *(
                (self.root / b, f"/{b}")
                for b in data.BUNDLES
                if b in ("extra", "core", *spec["bundles"]) or (b == "numeric" and spec["numeric"])
            ),
        ]
        for source, mount in roots:
            args += ["--ro-bind", str(source.absolute()), mount]
        setting = {
            "plugins": spec["plugins"],
            "paths": spec["paths"],
            "distribution": spec["distribution"],
        }
        return args + [
            "--chdir",
            "/",
            "--",
            "/runtime/bin/python3.10",
            "-B",
            "-s",
            "/runner.py",
            json.dumps(setting),
        ]

    def launch(self, name, arm, *, log=None):
        # All paths are inside a fresh sandbox with no inherited home or network.
        order = [
            "/framework",
            "/tmp/tree/src",
            "/tmp/tree",
            *("/" + b for b in self.packages[name]["bundles"]),
            "/extra",
            "/core",
            "/func-timeout",
            "/spelling",
        ]
        if name == "uamqp":
            order.remove("/extra")
            order.insert(1, "/extra")
        if name == "yarl":
            order.remove("/compat")
            order.insert(1, "/compat")
        if name == "dotenv":
            order.insert(3, "/sh")
        if self.packages[name]["numeric"]:
            order.append("/numeric")
        env = {
            "HOME": "/tmp/home",
            "TMPDIR": "/tmp",
            "PYTHONPATH": os.pathsep.join(order),
            "PATH": "/tmp/bin:/runtime/bin:/core/bin:/extra/bin:/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONHASHSEED": str(HASH),
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "MPLBACKEND": "Agg",
        }
        if name == "pytest-subprocess":
            env["PYTEST_PLUGINS"] = ",".join(self.packages[name]["plugins"])
        args = self.command(name, arm)
        begin = time.perf_counter_ns()
        try:
            result = subprocess.run(
                args,
                env=env,
                timeout=LIMIT,
                check=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
            )
            report = result.stdout
        except subprocess.TimeoutExpired:
            return {"failure": "timeout", "elapsed": time.perf_counter_ns() - begin}
        elapsed = time.perf_counter_ns() - begin
        if log:
            log.mkdir(parents=True, exist_ok=True)
            (log / f"{name}-{arm}.txt").write_text(report[-80000:])
        raw = [s[len(MARK) :] for s in report.splitlines() if s.startswith(MARK)]
        if result.returncode or len(raw) != 1:
            return {"failure": f"runner {result.returncode}", "elapsed": elapsed}
        row = json.loads(raw[0])
        row["elapsed"] = elapsed
        return row


def preflight(runner, name, logs):
    records = {}
    for arm in ("previous", "installed"):
        rec = runner.launch(name, arm, log=logs)
        records[arm] = rec
        print(
            name,
            arm,
            rec.get("failure", rec.get("exit")),
            rec.get("n"),
            rec.get("steps", {}).get("call/passed", 0),
            acceptable(rec),
            flush=True,
        )
    if not all(acceptable(row) for row in records.values()):
        reason = "unusable"
    elif signature(records["previous"]) != signature(records["installed"]):
        reason = "changed"
    else:
        reason = "eligible"
    return {"name": name, "records": records, "status": reason}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument("--names", nargs="+")
    parser.add_argument("--logs", type=Path)
    parser.add_argument("--attempt", type=str, required=True)
    args = parser.parse_args()
    if not args.attempt.isidentifier():
        parser.error("Use a single attempt name")
    with setup(args) as (runner, meta):
        args.out.mkdir(parents=True, exist_ok=True)
        target = args.out / f"{args.attempt}.jsonl"
        with target.open("x") as f:
            f.write(json.dumps(meta) + "\n")
            for name in args.names or runner.packages:
                outcome = preflight(runner, name, args.logs)
                f.write(json.dumps(outcome) + "\n")
                f.flush()
                os.fsync(f.fileno())
                print(name, outcome["status"], flush=True)


if __name__ == "__main__":
    main()
