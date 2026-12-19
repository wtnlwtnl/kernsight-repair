"""Matched forward edits preserving fixture names. See docs/fixture-index.md for assumptions."""

from __future__ import annotations

import argparse
import difflib
import gzip
import hashlib
import json
import math
import os
import random
import shutil
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import fixture_calls as fc
import fixture_inputs as fi
import fixture_trial as ft

from kernsight import fixture_index as index

HERE = Path(__file__).resolve().parent
SOURCE = "_pytest/fixtures.py"
SEED = 2419635
SESSIONS = (13991899, 1346812357)
PROFILES = ft.MEASURES
STUDIES = ("early", "later")
ROLES = (0, 1, 2, 3, "alternative")
ARCHIVE = "observations.json.gz"


def version():
    hashes = [ft.version()]
    for path in [Path(__file__), HERE / "index_child.py", Path(index.__file__)]:
        hashes.append(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest())
    return hashes


def build(root, era):
    base = root["installed" if era == "early" else 0]
    src = (base / SOURCE).read_bytes()
    digest = hashlib.sha256(src).hexdigest()
    if index.SUPPORTED.get(digest) != era:
        raise ValueError("Unexpected installed fixture manager")
    arms = {0: base, "alternative": root["local" if era == "early" else 3]}
    sizes = {}
    if era == "early":
        arms["previous"] = root["previous"]
    for m in range(1, 4):
        dest = base.parent / f"edit-{era}-{m}"
        data = index.propose(src, m)
        changes = list(difflib.ndiff(src.decode().splitlines(), data.decode().splitlines()))
        sizes[str(m)] = {
            "insertions": sum(s.startswith("+ ") for s in changes),
            "deletions": sum(s.startswith("- ") for s in changes),
        }
        shutil.copytree(base, dest, copy_function=os.link)
        fi.place(dest / SOURCE, data)
        if fi.changed(fi.tree_map(base), fi.tree_map(dest)) != [SOURCE]:
            raise ValueError("The edit must affect one file")
        arms[m] = dest
    stamp = {
        str(k): hashlib.sha256(json.dumps(fi.tree_map(v), sort_keys=True).encode()).hexdigest()
        for k, v in arms.items()
    }
    if len(set(stamp.values())) != len(arms):
        raise ValueError("Different versions required")
    return arms, {"files": stamp, "scope": sizes}


@contextmanager
def materialize(data, reports):
    with fi.materialize(data, reports) as (roots, panels, original):
        builds = {}
        signatures = {}
        for era in STUDIES:
            builds[era], signatures[era] = build(roots[era], era)
            for after, before in [
                (0, "installed" if era == "early" else 0),
                ("alternative", "local" if era == "early" else 3),
            ]:
                if signatures[era]["files"][str(after)] != original[era][str(before)]:
                    raise ValueError("Unrelated contrast")
        yield builds, panels, signatures


def schedule():
    rng = random.Random(SEED)
    used = set(SESSIONS)

    def ticket():
        value = rng.getrandbits(32)
        if value in used:
            raise ValueError("Repeated request")
        used.add(value)
        return value

    # Precede intervention trials with the observed transition in 2019.
    for label in PROFILES:
        for i in range(-3, rng.randint(20, 28)):
            yield "monitor", i, ("early", "previous", "measure", label, 1000, ticket(), "early")
        for i in range(12):
            yield "monitor", i, ("early", 0, "measure", label, 1000, ticket(), "early")
        seed = ticket()
        for era, arm in (("early", "previous"), ("early", 0), ("later", 0)):
            yield "hot", 0, (era, arm, "profile", label, 1000, seed, era)
    for era in STUDIES:
        for i, name in enumerate(ft.PROBES):
            for arm in ROLES:
                yield "check", i, (era, arm, "probe", name, 0, SESSIONS[0], era)
        for i, seed in enumerate(SESSIONS):
            for label in fi.PANELS[era]:
                for arm in ROLES:
                    yield "panel", i, (era, arm, "module", label, 0, seed, era)
    # Interleave the six large workloads with the two ordinary suite controls.
    queue = [(era, label) for era in STUDIES for label in PROFILES for _ in range(49)]
    queue.extend([(era, "control") for era in STUDIES for _ in range(12)])
    rng.shuffle(queue)
    block = {}
    for era, label in queue:
        idx = block.get((era, label), 0)
        block[era, label] = idx + 1
        small = label == "control"
        seed = ticket()
        order = list(ROLES[:4] if small else ROLES)
        rng.shuffle(order)
        for arm in order:
            yield (
                ("ordinary" if small else "large"),
                idx,
                (
                    era,
                    arm,
                    "project" if small else "measure",
                    label,
                    0 if small else 1000,
                    seed,
                    era,
                ),
            )


def call(py, roots, panels, job, show=False):
    era, role, mode, label, n, seed, suite = job
    if mode not in ("profile", "project"):
        return fc.call(py, roots, panels, job, diagnose=show)
    with tempfile.TemporaryDirectory() as d:
        src = roots[era][role].absolute()
        cwd = Path(d) / "suite"
        cwd.mkdir()
        report = cwd / "verdict.json"
        if mode == "project":
            shutil.copytree(panels[suite] / "testing", cwd / "testing")
        env = {
            "PYTHONPATH": str(src),
            "PYTHONHASHSEED": str(seed),
            "PYTHONDONTWRITEBYTECODE": "1",
            "HOME": d,
            "TMPDIR": d,
            "XDG_CACHE_HOME": d,
            "LANG": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PATH": str(py[era].parent) + os.pathsep + os.defpath,
            "FIXTURE_REPORT": str(report),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }
        cmd = [
            str(py[era]),
            "-B",
            "-s",
            str(HERE / "index_child.py"),
            str(src),
            mode,
            label,
            str(n),
            json.dumps(fi.PANELS[suite]),
        ]
        with subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        ) as p:
            try:
                log, _ = p.communicate(timeout=180)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.communicate()
                return {"failure": "timeout"}
            if show:
                print(log[-1000:])
            if p.returncode or not report.is_file():
                return {"failure": f"process {p.returncode}"}
            return json.loads(report.read_text())


def inspect(task, ans):
    phase, i, request = task
    if phase not in ("hot", "ordinary") or "failure" in ans:
        ft.inspect(task, ans)
        return
    data = dict(ans)
    peak = data.pop("peak_kib")
    if type(peak) is not int or peak <= 0:
        raise ValueError("Missing peak process memory")
    if phase == "hot":
        for entry in data.pop("profile").values():
            if sorted(entry) != ["calls", "cumulative_s", "line", "self_s"] or not all(
                math.isfinite(v) and v >= 0 for v in entry.values()
            ):
                raise ValueError("Invalid profile")
    else:
        if len(bytes.fromhex(data.pop("names"))) != 32:
            raise ValueError("Invalid fixture signature")
    ft.inspect((phase, i, (*request[:2], "measure", *request[3:])), data)


def record(out, data, envs, reports, resume):
    out.mkdir(parents=True, exist_ok=True)
    marker = out / "plan.json"
    journal = out / "progress.jsonl"
    if (out / ARCHIVE).exists() or (marker.exists() and not resume):
        raise FileExistsError("Use a new folder, or --resume on interruption")
    py = fi.interpreters(envs)
    plan = list(schedule())
    start = time.perf_counter()
    with materialize(data, reports) as (roots, panels, signature):
        doc = {"signature": signature, "version": version(), "seed": SEED}
        if marker.exists():
            if json.loads(marker.read_text()) != doc:
                raise ValueError("Different sources")
        else:
            with marker.open("x") as f:
                json.dump(doc, f, sort_keys=True)
        calls = (
            [json.loads(row) for row in journal.read_text().splitlines()]
            if journal.exists()
            else []
        )
        if len(calls) > len(plan):
            raise ValueError("Unexpected journal length")
        with journal.open("a") as log:
            for pos, task in enumerate(plan):
                if pos < len(calls):
                    if json.dumps(calls[pos]["task"]) != json.dumps(task):
                        raise ValueError("Unexpected observation")
                    inspect(task, calls[pos]["answer"])
                    continue
                answer = call(py, roots, panels, task[2])
                inspect(task, answer)
                row = {"task": task, "answer": answer}
                log.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
                log.flush()
                calls.append(row)
                if pos % 10 == 0 or "failure" in answer:
                    print(
                        pos + 1,
                        len(plan),
                        task[0],
                        task[1],
                        task[2][:4],
                        answer.get("exit", answer.get("failure")),
                        round(time.perf_counter() - start, 1),
                        flush=True,
                    )
        doc["calls"] = calls
        tmp = out / (ARCHIVE + ".partial")
        with gzip.open(tmp, "wt") as f:
            json.dump(doc, f, separators=(",", ":"), allow_nan=False)
        tmp.replace(out / ARCHIVE)


def read(out):
    with gzip.open(out / ARCHIVE, "rt") as f:
        doc = json.load(f)
    if doc["version"] != version() or doc["seed"] != SEED:
        raise ValueError("Unrecognized experiment")
    for task, row in zip(schedule(), doc["calls"], strict=True):
        if json.dumps(task) != json.dumps(row["task"]):
            raise ValueError("Unexpected observation")
        inspect(task, row["answer"])
    return doc


def smoke(data, envs, reports):
    py = fi.interpreters(envs)
    with materialize(data, reports) as (roots, panels, signature):
        print(signature)
        for era in STUDIES:
            references = {}
            for role in ROLES:
                for mode, label in [("project", "control"), ("profile", "mixed")]:
                    job = (era, role, mode, label, 20 if mode == "profile" else 0, 91023795, era)
                    ans = call(py, roots, panels, job)
                    print(era, role, label, ans.get("exit"), ans.get("n"), ans.get("failure"))
                    if (
                        ans.get("exit") != 0
                        or ans["ran"]
                        or ans["collection_errors"]
                        or not ans["n"]
                        or ans["order"] != references.setdefault(label, ans["order"])
                    ):
                        print(call(py, roots, panels, job, True))
                        raise ValueError("Setup failure")
                    inspect(("hot" if mode == "profile" else "ordinary", 0, job), ans)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/index"))
    cli.add_argument("--reports", type=Path, default=Path("results/reports"))
    cli.add_argument("--data", type=Path, default=Path("data/reports"))
    cli.add_argument("--envs", type=Path, default=Path("runs/report-env"))
    group = cli.add_mutually_exclusive_group()
    for flag in ("smoke", "verify", "verify-source", "resume"):
        group.add_argument("--" + flag, action="store_true")
    args = cli.parse_args()
    if args.smoke:
        smoke(args.data, args.envs, args.reports)
        return
    if not args.verify and not args.verify_source:
        record(args.out, args.data, args.envs, args.reports, args.resume)
    doc = read(args.out)
    if args.verify_source:
        with materialize(args.data, args.reports) as (_, _, stamp):
            if stamp != doc["signature"]:
                raise ValueError("Candidate build differs")
    print("Checked", len(doc["calls"]), "planned observations")


if __name__ == "__main__":
    main()
