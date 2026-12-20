"""Record a fresh evaluation of lexical path reuse and guarded resolved keys."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import lookup_runtime as rt
import lookup_trial as historical

from kernsight import refresh

HERE = Path(__file__).resolve().parent
WORKER = HERE / "refresh_child.py"
SEED = 94781409
ARMS = ("installed", "L", "K", "LK")
ASSESS = (*ARMS, "D")
ALL = (*ASSESS, "previous")
PANELS = ("probe", "suite", "mutation")
ARCHIVE = "sessions.jsonl.gz"


def identity():
    files = [Path(__file__), WORKER, Path(refresh.__file__)]
    return {
        **historical.signature(),
        **{p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }


def schedule():
    rng = random.Random(SEED)
    seeds = iter(rng.sample(range(2**31), 512))
    for phase in PANELS:
        for i in range(2):
            seed = next(seeds)
            for role in rng.sample(ALL, len(ALL)):
                yield [phase, i, "", seed, role]
    for layout in rt.LAYOUTS:
        for phase, count in historical.PHASES:
            for i in range(count):
                seed = next(seeds)
                if phase == "monitor":
                    group = ["previous" if i < historical.CHANGE else "installed"]
                else:
                    roles = ASSESS if phase == "assess" else ARMS
                    group = rng.sample(roles, len(roles))
                for role in group:
                    yield [phase, i, layout, seed, role]


@contextmanager
def builds(args):
    with rt.builds(args.data, args.reports) as (old, tests, prior):
        installed = old["installed"]
        base = (installed / rt.FOCUS).read_bytes()
        code = {x: old[x] for x in ("installed", "previous", "D")}
        for key in ARMS[1:]:
            path = installed.parents[1] / ("guarded-" + key)
            shutil.copytree(installed, path, copy_function=os.link)
            rt.fi.place(path / rt.FOCUS, refresh.propose(base, key))
            code[key] = path
        hashes = {key: rt.sha(rt.fi.tree_map(path)) for key, path in code.items()}
        if len(set(hashes.values())) != len(ALL) or any(
            hashes[k] != prior["builds"][k] for k in ("installed", "previous", "D")
        ):
            raise ValueError("Unexpected overlay")
        yield code, tests, {"builds": hashes, "tests": prior["tests"]}


def mutation(python, path, seed, *, diagnose=False):
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / "suite"
        work.mkdir()
        dest = work / "result.json"
        env = {
            "HOME": folder,
            "XDG_CACHE_HOME": folder,
            "TMPDIR": folder,
            "LANG": "C.UTF-8",
            "PYTHONHASHSEED": str(seed),
            "PYTHONPATH": str(path.absolute()),
            "PATH": str(python.parent) + os.pathsep + os.defpath,
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "LOOKUP_REPORT": str(dest),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        try:
            result = subprocess.run(
                [str(python), "-B", "-s", str(WORKER), str(path)],
                cwd=work,
                env=env,
                timeout=180,
                check=False,
                capture_output=True,
                text=True,
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return {"failure": "timeout"}
        if diagnose:
            print(result.stderr[-1600:])
        if result.returncode or not dest.is_file():
            return {"failure": f"exit {result.returncode}"}
        return json.loads(dest.read_text())


def read(out):
    meta = json.loads((out / "machine.json").read_text())
    if (
        meta["source"] != identity()
        or meta["schedule"] != rt.sha(list(schedule()))
        or len(meta["affinity"]) != 1
        or sorted(meta["overlay"]["builds"]) != sorted(ALL)
    ):
        raise ValueError("Unexpected source, composition or allocation")
    rows = {}
    with gzip.open(out / ARCHIVE, "rt") as f:
        for spec, line in zip(schedule(), f, strict=True):
            row = json.loads(line)
            if row["spec"] != spec:
                raise ValueError("Changed trial or role order")
            phase, i, layout, _, role = spec
            rows.setdefault((phase, layout, i), {})[role] = row["answer"]
    return meta, rows


def record(args, py, version, code, tests, overlay):
    meta = {
        "source": identity(),
        "overlay": overlay,
        "python": version,
        "schedule": rt.sha(list(schedule())),
        "arch": platform.machine(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "platform": platform.system(),
    }
    out = args.out
    info, log, archive = out / "machine.json", out / "progress.jsonl", out / ARCHIVE
    if archive.exists() or len(meta["affinity"]) != 1:
        raise ValueError("Use one CPU and an empty destination")
    if args.resume:
        if json.loads(info.read_text()) != meta:
            raise ValueError("Environment changed")
    else:
        out.mkdir(exist_ok=False, parents=True)
        info.write_text(json.dumps(meta, indent=2) + "\n")
    old = [json.loads(x) for x in log.read_text().splitlines()] if log.is_file() else []
    start = time.perf_counter()
    with log.open("a") as dest:
        for n, spec in enumerate(schedule()):
            if n < len(old):
                if old[n]["spec"] != spec:
                    raise ValueError("Corrupted schedule")
                continue
            phase, i, layout, seed, role = spec
            if phase == "mutation":
                answer = mutation(py, code[role], seed)
            else:
                mode = phase if phase in PANELS else "time"
                answer = rt.call(py, code, tests, role, mode, layout, seed)
            dest.write(json.dumps({"spec": spec, "answer": answer}, allow_nan=False) + "\n")
            dest.flush()
            os.fsync(dest.fileno())
            if n < 36 or n % 10 == 0 or "failure" in answer:
                print(
                    n,
                    phase,
                    layout,
                    i,
                    answer.get("failure", ""),
                    round(time.perf_counter() - start, 2),
                    flush=True,
                )
    temp = out / "archive.tmp"
    with log.open("rb") as source, gzip.open(temp, "wb", compresslevel=9) as f:
        shutil.copyfileobj(source, f)
    temp.replace(archive)
    print("Completed", sum(len(v) for v in read(out)[1].values()), "launches")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    rt.arguments(cli)
    cli.add_argument("--out", type=Path, default=Path("runs/refresh"))
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify-source", action="store_true")
    group.add_argument("--resume", action="store_true")
    group.add_argument("--probe", action="store_true")
    args = cli.parse_args()
    with builds(args) as (code, tests, overlay):
        if args.verify_source:
            if overlay != read(args.out)[0]["overlay"]:
                raise ValueError("Different code or test tree")
            print("Verified archived source overlays")
            return
        py, version = rt.environment(args.envs)
        if args.probe:
            info = mutation(py, code["installed"], 109193, diagnose=True)
            print(info.get("live"), info.get("retarget_directory"))
            if not info.get("capacity"):
                raise ValueError("Installed probe did not run")
        else:
            record(args, py, version, code, tests, overlay)


if __name__ == "__main__":
    main()
