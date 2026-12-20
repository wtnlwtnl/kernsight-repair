"""New schedule covering live revalidation of project-relative paths."""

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

import refresh_trial as earlier

from kernsight import live_path

rt = earlier.rt
historical = earlier.historical
CHILD = Path(__file__).with_name("live_child.py").absolute()
SEED = 94781507
ARMS = ("installed", "P", "V", "PV")
ASSESS = (*ARMS, "LK")
ALL = (*ASSESS, "previous")


def identity():
    files = (Path(__file__), CHILD, Path(live_path.__file__))
    return earlier.identity() | {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def schedule():
    rng = random.Random(SEED)
    seeds = iter(rng.sample(range(2**31), 512))
    for phase in earlier.PANELS:
        for i in range(2):
            seed = next(seeds)
            for arm in rng.sample(ALL, len(ALL)):
                yield [phase, i, "", seed, arm]
    for layout in rt.LAYOUTS:
        for phase, n in historical.PHASES:
            for i in range(n):
                seed = next(seeds)
                selected = ASSESS if phase == "assess" else ARMS
                arms = (
                    ["previous" if i < historical.CHANGE else "installed"]
                    if phase == "monitor"
                    else rng.sample(selected, len(selected))
                )
                for arm in arms:
                    yield [phase, i, layout, seed, arm]


@contextmanager
def builds(args):
    with earlier.builds(args) as (code, tests, source):
        base = code["installed"]
        data = (base / rt.FOCUS).read_bytes()
        selected = {k: code[k] for k in ("installed", "previous", "LK")}
        for k in ARMS[1:]:
            path = base.parents[1] / ("live-" + k)
            shutil.copytree(base, path, copy_function=os.link)
            rt.fi.place(path / rt.FOCUS, live_path.propose(data, k))
            selected[k] = path
        hashes = {k: rt.sha(rt.fi.tree_map(p)) for k, p in selected.items()}
        if len(set(hashes.values())) != len(ALL) or any(
            hashes[k] != source["builds"][k] for k in ("installed", "previous", "LK")
        ):
            raise ValueError("Unexpected overlay construction")
        yield selected, tests, {"builds": hashes, "tests": source["tests"]}


def mutation(py, path, seed, *, diagnose=False):
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / "tree"
        work.mkdir()
        dest = work / "answer.json"
        env = {
            "HOME": folder,
            "XDG_CACHE_HOME": folder,
            "TMPDIR": folder,
            "LANG": "C.UTF-8",
            "PYTHONHASHSEED": str(seed),
            "PYTHONPATH": str(path.absolute()),
            "PATH": str(py.parent) + os.pathsep + os.defpath,
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "LOOKUP_REPORT": str(dest),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        try:
            result = subprocess.run(
                [str(py), "-B", "-s", str(CHILD), str(path)],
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
        if diagnose and result.stderr:
            print(result.stderr[-1200:])
        if result.returncode or not dest.is_file():
            return {"failure": f"exit {result.returncode}"}
        return json.loads(dest.read_text())


def read(out):
    meta = json.loads((out / "machine.json").read_text())
    if (
        meta["source"] != identity()
        or meta["schedule"] != rt.sha(list(schedule()))
        or sorted(meta["overlay"]["builds"]) != sorted(ALL)
        or len(meta["affinity"]) != 1
    ):
        raise ValueError("Inconsistent sources or schedule")
    rows = {}
    with gzip.open(out / earlier.ARCHIVE, "rt") as f:
        for expected, line in zip(schedule(), f, strict=True):
            record = json.loads(line)
            if record["spec"] != expected:
                raise ValueError("Unexpected launch")
            phase, i, layout, _, name = expected
            rows.setdefault((phase, layout, i), {})[name] = record["answer"]
    return meta, rows


def record(args, py, version, code, tests, overlay):
    manifest = {
        "source": identity(),
        "schedule": rt.sha(list(schedule())),
        "overlay": overlay,
        "affinity": sorted(os.sched_getaffinity(0)),
        "python": version,
        "platform": platform.system(),
        "arch": platform.machine(),
    }
    out = args.out
    meta, progress, archive = out / "machine.json", out / "progress.jsonl", out / earlier.ARCHIVE
    if len(manifest["affinity"]) != 1 or archive.exists():
        raise ValueError("Use a new archive on one CPU")
    if args.resume:
        if json.loads(meta.read_text()) != manifest:
            raise ValueError("Source or environment changed")
    else:
        out.mkdir(parents=True)
        meta.write_text(json.dumps(manifest, indent=2) + "\n")
    prior = (
        [json.loads(q)["spec"] for q in progress.read_text().splitlines()]
        if progress.exists()
        else []
    )
    expected = list(schedule())
    if prior != expected[: len(prior)]:
        raise ValueError("Incomplete prior work")
    start = time.perf_counter()
    with progress.open("a") as f:
        for n, spec in enumerate(expected[len(prior) :], len(prior)):
            phase, i, layout, seed, arm = spec
            if phase == "mutation":
                answer = mutation(py, code[arm], seed)
            else:
                mode = phase if phase in earlier.PANELS else "time"
                answer = rt.call(py, code, tests, arm, mode, layout, seed)
            f.write(json.dumps({"spec": spec, "answer": answer}, allow_nan=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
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
    tmp = out / "sessions.partial"
    tmp.write_bytes(gzip.compress(progress.read_bytes(), mtime=0))
    tmp.replace(archive)
    print("Completed", sum(map(len, read(out)[1].values())), "sessions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rt.arguments(parser)
    parser.add_argument("--out", type=Path, default=Path("runs/live"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-source", action="store_true")
    mode.add_argument("--probe", action="store_true")
    mode.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    with builds(args) as (code, tests, overlay):
        if args.verify_source:
            if read(args.out)[0]["overlay"] != overlay:
                raise ValueError("Source tree mismatch")
            print("Verified sources")
            return
        py, version = rt.environment(args.envs)
        if args.probe:
            check = mutation(py, code["installed"], 401570, diagnose=True)
            print(check["extra"], check["retarget_directory"])
        else:
            record(args, py, version, code, tests, overlay)


if __name__ == "__main__":
    main()
