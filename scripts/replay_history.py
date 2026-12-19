"""Recheck historical performance issues on the suspected commit and its first parent."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import asdict
from functools import partial
from pathlib import Path
from statistics import median

from package_data import REPO, churn, extract, obtain

from kernsight import source_edits as edits
from kernsight.jobs import GATE, WARM, Job
from kernsight.packages import threshold
from kernsight.verification import Pair, check, required_wins

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SEED = 314159
LIMITS = {"panel": 60, "time": 300, "test": 300, "profile": 1200}


def manifest():
    return json.loads((ROOT / "manifests/history.json").read_text())


def prepare(data, fetch):
    meta = manifest()
    for name, h in meta["sources"].items():
        url = meta["benchmark"] if name == "sum.py" else REPO + name.removesuffix(".tar.gz")
        obtain(data / name, url, h, fetch)
    if (
        hashlib.sha256((ROOT / "manifests/series-input.json").read_bytes()).hexdigest()
        != meta["arithmetic_sha256"]
    ):
        raise ValueError("Incorrect polynomial")
    print("Verified the six snapshots, benchmark and arithmetic input", flush=True)


@contextmanager
def workspace(data, case):
    with tempfile.TemporaryDirectory(prefix="revision-", dir=data) as folder:
        roots = {tag: Path(folder).resolve() / tag for tag in ("before", "after", "narrow")}
        for role in ("before", "after"):
            sha = case[role]
            extract(data / (sha + ".tar.gz"), sha, roots[role])
        yield roots


def tests(module):
    if not module.is_file():
        return {}
    return {
        f.name: f
        for f in ast.parse(module.read_bytes()).body
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith("test_")
    }


def panel(before, after):
    used = []
    excluded = []
    for new in sorted((after / "sympy").rglob("test_*.py")):
        k = new.relative_to(after)
        if "tests" not in k.parts:
            continue
        old = before / k
        if old.exists() and old.read_bytes() == new.read_bytes():
            continue
        previous = tests(old)
        for key, f in tests(new).items():
            if key in previous and ast.dump(previous[key]) == ast.dump(f):
                continue
            name = k.as_posix() + "::" + key
            args = f.args
            skipped = (
                isinstance(f, ast.AsyncFunctionDef)
                or f.decorator_list
                or args.args
                or args.posonlyargs
                or args.kwonlyargs
                or args.vararg
                or args.kwarg
            )
            (excluded if skipped else used).append(name)
    return {"used": used, "excluded": excluded}


def design(roots):
    old, new = roots["before"], roots["after"]
    changed = churn(old, new)
    defs = []
    for name, key, a, b in edits.differences(old, new, changed):
        defs.append(
            {
                "path": name,
                "symbol": key,
                "name": b.name,
                "start": b.start,
                "old": None if a is None else a.start,
                "compatible": a is not None and a.signature == b.signature,
            }
        )
    return {"changed": changed, "definitions": defs, "panel": panel(old, new)}


def worker(root, source, task, mode, seed):
    command = [
        sys.executable,
        "-B",
        "-s",
        "-P",
        "-W",
        "ignore",
        str(HERE / "history_worker.py"),
        str(root),
        str(source.resolve()),
        task,
        mode,
    ]
    env = {
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "HOME": str(root.parent),
        "PYTHONHASHSEED": str(seed),
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
    }
    try:
        r = subprocess.run(
            command,
            cwd=root.parent,
            env=env,
            timeout=LIMITS[mode],
            capture_output=True,
            errors="replace",
            text=True,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"failure": "timeout"}
    msg = r.stdout.strip().splitlines()
    if r.returncode or not msg or not msg[-1].startswith("RESULT "):
        return {"failure": "worker_exit_" + str(r.returncode)}
    doc = json.loads(msg[-1][7:])
    if "failure" in doc and r.stderr:
        print(
            "diagnostic",
            task,
            mode,
            r.stderr.strip().splitlines()[-1][:130],
            file=sys.stderr,
            flush=True,
        )
    return doc


def choose(defs, profiles):
    if any("failure" in v for v in profiles.values()):
        return None
    a, b = (edits.counters(profiles[k]["frames"]) for k in ["before", "after"])
    proposals = []
    for f in defs:
        first = 0.0 if f["old"] is None else a[f["path"], f["old"], f["name"]]
        curr = b[f["path"], f["start"], f["name"]]
        if curr > first:
            proposals.append(
                edits.Candidate(f["path"], f["symbol"], f["start"], first, curr, f["compatible"])
            )
    if not proposals:
        return None
    return min(proposals, key=lambda z: (-z.increase, z.path, z.symbol, z.start))


def transplant(roots, target, profiles, paths):
    if not target:
        return None
    ranked = edits.rank(
        roots["before"],
        roots["after"],
        paths,
        profiles["before"]["frames"],
        profiles["after"]["frames"],
    )
    if ranked[0] != target:
        raise RuntimeError("Ranking and recorded syntax disagree")
    edit = edits.propose(roots["before"], roots["after"], target)
    if edit is None:
        return None
    shutil.copytree(roots["after"], roots["narrow"], copy_function=os.link)
    edits.stage(edit, roots["narrow"])
    return {
        "path": edit.path,
        "scope": edit.scope,
        "symbol": edit.symbol,
        "before_edit": edit.expected,
        "after_edit": hashlib.sha256(edit.restored).hexdigest(),
        "diff_sha256": hashlib.sha256(edit.preview.encode()).hexdigest(),
        "changed_lines": churn(roots["after"], roots["narrow"]),
    }


class Record:
    """Run once and replay calls, seeds, orders, dispatch and stopping offline."""

    def __init__(self, trace, data=None, roots=None, journal=None):
        self.journal = journal
        self.data = data
        self.roots = roots
        self.doc = trace
        self.pos = 0

    def call(self, role, task, mode, seed):
        calls = self.doc["calls"]
        request = [role, task, mode, seed]
        if self.roots is None or self.pos < len(calls):
            if self.pos >= len(calls) or calls[self.pos]["request"] != request:
                raise ValueError("Inconsistent execution order or input seed")
            answer = calls[self.pos]["answer"]
        else:
            source = self.roots["after"] if mode == "panel" else self.data
            answer = worker(self.roots[role], source, task, mode, seed)
            if "frames" in answer:
                answer["frames"] = [x for x in answer["frames"] if x[0] in self.doc["changed"]]
            calls.append({"request": request, "answer": answer})
            if self.journal is not None:
                with self.journal.open("a") as f:
                    f.write(json.dumps(calls[-1], allow_nan=False) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            if self.pos % 20 == 0:
                print(self.doc["case"], self.pos, mode, role, flush=True)
        self.pos += 1
        if not isinstance(answer, dict) or (
            "failure" not in answer
            and (
                mode == "panel"
                and answer != {"passed": True}
                or mode == "time"
                and (type(answer.get("ns")) is not int or answer["ns"] <= 0)
                or mode == "profile"
                and "frames" not in answer
            )
        ):
            raise ValueError("Malformed worker result")
        return answer

    def overlay(self, target, profiles):
        if self.roots is not None:
            self.doc["edit"] = transplant(self.roots, target, profiles, self.doc["changed"])
        edit = self.doc["edit"]
        if edit and (
            target is None
            or edit["path"] != target.path
            or edit["symbol"] != target.symbol
            or edit["scope"] != ("function" if target.compatible else "module")
            or set(edit["changed_lines"]) != {edit["path"]}
            or edit["after_edit"] == edit["before_edit"]
        ):
            raise ValueError("Reported edit disagrees with profile")
        return edit


def assess(control, proposal, task, limit, rng):
    log = []
    goal = required_wins(GATE)
    wins = 0
    for _ in range(GATE.samples):
        seed = rng.getrandbits(32)
        first = bool(rng.getrandbits(1))
        fns = (proposal, control) if first else (control, proposal)
        a = fns[0](task, "time", seed)
        if "failure" in a:
            return {
                "accepted": False,
                "pairs": len(log),
                "reason": a["failure"],
                "failed": "proposal" if first else "control",
            }
        b = fns[1](task, "time", seed)
        if "failure" in b:
            return {
                "accepted": False,
                "pairs": len(log),
                "reason": b["failure"],
                "failed": "control" if first else "proposal",
            }
        new, old = (a, b) if first else (b, a)
        pair = Pair(old["ns"], new["ns"], True, first)
        log.append(pair)
        wins += int(pair.edited_ns < (1 - GATE.gain) * pair.control_ns)
        if wins + GATE.samples - len(log) < goal:
            return {"accepted": False, "pairs": len(log), "wins": wins, "reason": "futile"}
    result = check(log, limit)
    return {
        "accepted": result.accepted,
        "reason": result.reason,
        "pairs": len(log),
        **asdict(result),
    }


def preservation(executors, panel, seed):
    rows = {}
    for i, task in enumerate(panel):
        draw = (seed + i) % (1 << 32)
        rows[task] = {
            name: fn(task, "panel", draw).get("failure", "pass") for name, fn in executors.items()
        }
    witnesses = [r for r in rows.values() if r["after"] == "pass"]
    return {
        "all": len(rows),
        "witnesses": len(witnesses),
        "losses": {k: sum(r[k] != "pass" for r in witnesses) for k in executors},
    }


def run(episode, seed):
    info = episode.doc
    issue = info["case"]
    rng = random.Random(seed)
    switch = rng.randint(18, 22)
    live = {role: partial(episode.call, role) for role in ("before", "after")}
    job = Job((live["before"],))
    series = []
    summary = {
        "issue": issue,
        "switch": switch,
        "calls": 0,
        "early": False,
        "timely": False,
        "screen": {},
        "audit": None,
        "candidate": None,
        "decision": "abstain",
        "panel": {},
    }
    alarm = None
    for i in range(switch + 12):
        if i == switch:
            job.live = (live["after"],)
        result = job.live[0](issue, "time", rng.getrandbits(32))
        if "failure" in result:
            summary["failure"] = result["failure"]
            break
        series.append(result["ns"])
        if len(series) >= WARM:
            alarm = threshold(series)
            if alarm.alarm is not None:
                break
    if len(series) >= WARM:
        summary["warm_ns"] = median(series[:WARM])
    if len(series) > switch:
        summary["observed_ns"] = median(series[switch:])
    if alarm is not None and alarm.alarm is not None:
        summary.update(early=alarm.alarm < switch, timely=alarm.alarm >= switch, at=alarm.alarm)
    seed_profile = rng.getrandbits(32)
    if "failure" not in summary:
        profiles = {role: fn(issue, "profile", seed_profile) for role, fn in live.items()}
        target = choose(info["definitions"], profiles)
        summary["target"] = asdict(target) if target else None
        edit = episode.overlay(target, profiles)
        if edit:
            live["narrow"] = partial(episode.call, "narrow")
            summary["scope"] = edit["scope"]
    panel_seed = rng.getrandbits(32)

    def inspect():
        return preservation(live, info["panel"]["used"], panel_seed)

    if summary["timely"]:
        for role in ["narrow", "before"] if "narrow" in live else ["before"]:
            result = assess(live["after"], live[role], issue, alarm.limit_ns, rng)
            summary["screen"][role] = result
            if not result["accepted"]:
                continue
            summary["candidate"] = role

            def confirmation(role=role):
                audit = assess(live["after"], job.live[0], issue, alarm.limit_ns, rng)
                summary["audit"] = audit
                panel = inspect()
                summary["panel"] = panel
                return audit["accepted"] and panel["witnesses"] and not panel["losses"][role]

            held = job.commit(job.live, (live[role],), confirmation)
            summary["decision"] = "kept" if held else "rolled_back"
            if job.live[0] is not live[role if held else "after"]:
                raise AssertionError("Dispatch not restored")
            break
    if not summary["panel"]:
        summary["panel"] = inspect()
    summary["calls"] = episode.pos
    if episode.pos != len(info["calls"]):
        raise ValueError("Extra observations")
    return summary


def revision_id():
    state = hashlib.sha256()
    for path in (
        Path(__file__),
        HERE / "history_worker.py",
        HERE / "package_data.py",
        ROOT / "manifests/history.json",
        ROOT / "kernsight/source_edits.py",
        ROOT / "kernsight/verification.py",
        ROOT / "kernsight/jobs.py",
        ROOT / "kernsight/packages.py",
    ):
        state.update(path.read_bytes())
    return state.hexdigest()


def replay_and_save(out, case, roots, data, seed, resume):
    name = case["issue"]
    journal = out / (name + ".calls.jsonl")
    version = out / (name + ".version")
    record = {"case": name, "version": revision_id(), **design(roots), "calls": [], "edit": None}
    if journal.exists():
        if not resume or version.read_text().strip() != record["version"]:
            raise FileExistsError("Use a separate output path or resume with unchanged code")
        record["calls"] = [json.loads(r) for r in journal.read_text().splitlines()]
    else:
        version.write_text(record["version"] + "\n")
    result = run(Record(record, data, roots, journal), seed)
    if run(Record(record), seed) != result:
        raise ValueError("Decision replay failed")
    final = out / (name + ".json.gz")
    tmp = final.with_suffix(".partial")
    with gzip.open(tmp, "wt") as f:
        json.dump(record, f, allow_nan=False)
    tmp.replace(final)
    return result


def reviewed_snapshot(data, case, record, seed):
    """Optionally check code/profile alignment against the actual snapshots."""
    with workspace(data, case) as roots:
        if any(record[k] != v for k, v in design(roots).items()):
            raise ValueError("Definition or panel coverage changed")
        p = {r["request"][0]: r["answer"] for r in record["calls"] if r["request"][2] == "profile"}
        if p:
            target = choose(record["definitions"], p)
            if transplant(roots, target, p, record["changed"]) != record["edit"]:
                raise ValueError("Edit could not be reconstructed")
        elif record["edit"] is not None:
            raise ValueError("Missing profile")
    return run(Record(record), seed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/history"))
    parser.add_argument("--out", type=Path, default=Path("runs/history"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--resume", action="store_true")
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument("--verify", action="store_true")
    commands.add_argument("--verify-source", action="store_true")
    commands.add_argument("--check-only", action="store_true")
    commands.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        prepare(args.data, args.fetch)
    if not args.verify and not args.verify_source:
        args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    stamp = time.monotonic()
    rng = random.Random(SEED)
    for case in manifest()["cases"]:
        key = case["issue"]
        seed = rng.getrandbits(32)
        print(key, "elapsed", round(time.monotonic() - stamp, 3), flush=True)
        path = args.out / (key + ".json.gz")
        if args.check_only or args.preflight:
            with workspace(args.data, case) as roots:
                info = design(roots)
                print(
                    len(info["changed"]),
                    "files,",
                    len(info["definitions"]),
                    "definitions,",
                    len(info["panel"]["used"]),
                    "tests and",
                    len(info["panel"]["excluded"]),
                    "exclusions",
                )
                if args.preflight:
                    for role in ("before", "after"):
                        print(role, worker(roots[role], args.data, key, "test", SEED), flush=True)
            continue
        if args.verify or args.verify_source or (args.resume and path.is_file()):
            with gzip.open(path, "rt") as f:
                record = json.load(f)
            if record["case"] != key:
                raise ValueError("Wrong issue")
            row = (
                reviewed_snapshot(args.data, case, record, seed)
                if args.verify_source
                else run(Record(record), seed)
            )
        else:
            if path.exists():
                raise FileExistsError("Use a fresh output directory or --resume")
            with workspace(args.data, case) as roots:
                row = replay_and_save(args.out, case, roots, args.data, seed, args.resume)
        print(row, flush=True)
        rows.append(row)
    if args.check_only or args.preflight:
        return
    report = args.out / "history.json"
    doc = {"seed": SEED, "units": rows}
    if args.verify or args.verify_source:
        if json.loads(report.read_text()) != doc:
            raise ValueError("Summary not reproducible")
        print("Verified", len(rows), "reported regressions")
    else:
        report.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
