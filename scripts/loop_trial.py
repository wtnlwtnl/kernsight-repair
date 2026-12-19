"""Isolated follow-up on the failed module restoration for SymPy 14240.

The chosen intervention is fixed in docs/loop-cache.md. Panel outcomes,
ablations and later requests cannot select an alternative. Offline
verification never imports SymPy or executes a source snapshot.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import replay_history as h

from kernsight import loopcache, source_edits

SEED = 883091
ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
CASE = "14240"
TEMPLATE = "sympy/functions/elementary/piecewise.py"
SYMBOL = "Piecewise.eval"
ROLES = ("slice", "delete", "method")


def version():
    digest = hashlib.sha256()
    digest.update(h.revision_id().encode())
    for f in (__file__, HERE / "loop_worker.py", loopcache.__file__):
        digest.update(Path(f).read_bytes())
    return digest.hexdigest()


def historical(folder):
    with gzip.open(folder / (CASE + ".json.gz"), "rt") as f:
        doc = json.load(f)
    if doc["version"] != h.revision_id():
        raise ValueError("History implementation differs")
    unit = next(
        u for u in json.loads((folder / "history.json").read_text())["units"] if u["issue"] == CASE
    )
    if (
        unit["target"]["symbol"] != SYMBOL
        or unit["target"]["path"] != TEMPLATE
        or unit["decision"] != "rolled_back"
        or unit["panel"]["all"] != 39
        or unit["panel"]["witnesses"] != 39
    ):
        raise ValueError("Historical hypothesis does not match this study")
    if h.run(h.Record(doc), random.Random(h.SEED).getrandbits(32)) != unit:
        raise ValueError("Historical data do not reproduce")
    seeds = {r["request"][-1] for r in doc["calls"]}
    return unit, doc, seeds


def schedule(original):
    _, doc, used = original
    used = set(used) | {12457395}
    r = random.Random(SEED)

    def new():
        k = r.getrandbits(32)
        if k in used:
            raise ValueError("Repeated measurement seed")
        used.add(k)
        return k

    sequence = []
    for group, total in (("original", 13), ("panel", 39), ("boundary", 1), ("variant", 20)):
        for j in range(total):
            test = ""
            if group == "original":
                roles = ["after", "slice", "delete"]
                if j < 3:
                    roles.append("method")
            elif group == "variant":
                roles = ["before", "after", "slice"]
            elif group == "boundary":
                roles = ["after", "slice", "delete"]
            else:
                roles = ["after", "slice", "delete"]
                test = doc["panel"]["used"][j]
            r.shuffle(roles)
            seed = new()
            for role in roles:
                sequence.append([group, j, seed, role, test])
    return sequence


@contextmanager
def runner(data, original):
    h.prepare(data, False)
    case = next(c for c in h.manifest()["cases"] if c["issue"] == CASE)
    _, doc, _ = original
    with h.workspace(data, case) as roots:
        if any(doc[k] != v for k, v in h.design(roots).items()):
            raise ValueError("Test panel or definitions changed")
        raw = source_edits.resolve(roots["after"], TEMPLATE).read_bytes()
        meta = {}
        for role in ROLES:
            edit = loopcache.propose(raw, TEMPLATE, SYMBOL, role)
            if edit.expected != doc["edit"]["before_edit"]:
                raise ValueError("Different source")
            root = roots["after"].parent / role
            roots[role] = root
            shutil.copytree(roots["after"], root, copy_function=os.link)
            source_edits.stage(edit, root)
            meta[role] = {
                "scope": edit.scope,
                "expected": edit.expected,
                "replacement": hashlib.sha256(edit.restored).hexdigest(),
                "preview": hashlib.sha256(edit.preview.encode()).hexdigest(),
            }
        if source_edits.resolve(roots["after"], TEMPLATE).read_bytes() != raw:
            raise RuntimeError("Unexpected change to the control")
        yield roots, meta


def invoke(roots, data, group, seed, role, test=""):
    if group == "panel":
        return h.worker(roots[role], roots["after"], test, "panel", seed)
    root = roots[role]
    cmd = [
        sys.executable,
        "-B",
        "-s",
        "-P",
        "-W",
        "ignore",
        str(HERE / "loop_worker.py"),
        str(root),
        str(data.resolve()),
        group,
    ]
    env = {
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "HOME": str(root.parent),
        "PYTHONHASHSEED": str(seed),
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    }
    try:
        status = subprocess.run(
            cmd,
            env=env,
            cwd=root.parent,
            capture_output=True,
            text=True,
            timeout=300,
            errors="replace",
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"failure": "timeout"}
    lines = status.stdout.splitlines()
    if status.returncode or not lines or not lines[-1].startswith("RESULT "):
        return {"failure": f"exit:{status.returncode}"}
    answer = json.loads(lines[-1][7:])
    if "failure" in answer:
        print("outcome", role, group, answer["failure"], flush=True)
    return answer


def check(group, x):
    if set(x) == {"failure"} and isinstance(x["failure"], str) and x["failure"]:
        return
    if group == "panel":
        valid = set(x) == {"passed"} and x["passed"] is True
    elif group == "boundary":
        valid = (
            set(x) == {"sha256", "cases", "points"}
            and x["cases"] == 320
            and x["points"] == 2880
            and len(x["sha256"]) == 64
            and len(bytes.fromhex(x["sha256"])) == 32
        )
    else:
        valid = set(x) == {"ns"} and type(x["ns"]) is int and x["ns"] > 0
    if not valid:
        raise ValueError("Invalid historical worker answer")


def timing(blocks, role, limit):
    pairs = [(v["after"].get("ns"), v[role].get("ns")) for v in blocks if role in v]
    gains = [1 - b / a for a, b in pairs if a is not None and b is not None]

    def median(values):
        vals = [x for x in values if x is not None]
        return statistics.median(vals) if vals else None

    return {
        "blocks": len(pairs),
        "valid_pairs": len(gains),
        "wins": sum(
            a is not None and b is not None and b * 100 < a * 80 and b <= limit for a, b in pairs
        ),
        "median_original_ns": median(a for a, b in pairs),
        "median_candidate_ns": median(b for a, b in pairs),
        "median_paired_gain": median(gains),
    }


def rebuild(doc, original):
    if doc["version"] != version() or doc["seed"] != SEED:
        raise ValueError("Different source revision")
    if set(doc["edits"]) != set(ROLES):
        raise ValueError("Incomplete set of edits")
    for role, e in doc["edits"].items():
        if (
            e["expected"] != original[1]["edit"]["before_edit"]
            or e["scope"] != "loop-" + role
            or e["replacement"] == e["expected"]
            or any(len(bytes.fromhex(e[k])) != 32 for k in ("replacement", "preview"))
        ):
            raise ValueError("Malformed edit")
    blocks = {k: [] for k in ("original", "variant", "panel", "boundary")}
    for plan, obs in zip(schedule(original), doc["calls"], strict=True):
        if obs["request"] != plan:
            raise ValueError("Perturbed trial schedule")
        group, j, _, role, _ = plan
        check(group, obs["answer"])
        rows = blocks[group]
        if len(rows) == j:
            rows.append({})
        rows[j][role] = obs["answer"]
    limit = 1.5 * original[0]["warm_ns"]
    first = {k: timing(blocks["original"], k, limit) for k in ROLES}
    assessment = {k: timing(blocks["variant"], k, limit) for k in ("slice", "before")}
    panel = blocks["panel"]
    status = {
        k: dict(Counter(row[k].get("failure", "passed") for row in panel))
        for k in ("after", "slice", "delete")
    }
    boundary = blocks["boundary"][0]
    same = {
        r: "failure" not in boundary["after"] and boundary[r] == boundary["after"]
        for r in ("slice", "delete")
    }
    proposed = first["slice"]
    confirmed = proposed["valid_pairs"] == 13 and proposed["wins"] >= 10
    retained = (
        confirmed
        and all(status[k].get("passed", 0) == 39 for k in ("after", "slice"))
        and same["slice"]
    )
    return {
        "seed": SEED,
        "requests": len(doc["calls"]),
        "issue": CASE,
        "limit_ns": limit,
        "original": first,
        "panel": status,
        "boundary_identical": same,
        "timing_confirmed": confirmed,
        "review_candidate": retained,
        "held_out": assessment,
    }


def preflight(roots, data):
    for n in (19006211, 19006212):
        for role in ("before", "slice"):
            answer = invoke(roots, data, "preflight", n, role)
            print("check", role, n, answer)
            if answer != {"passed": True}:
                raise RuntimeError("Check the variant oracle and syntax before any timing")


def produce(out, data, original, resume):
    out.mkdir(exist_ok=True, parents=True)
    journal = out / "journal.jsonl"
    marker = out / "meta.json"
    with runner(data, original) as (roots, edits):
        doc = {"seed": SEED, "version": version(), "edits": edits}
        if marker.exists():
            if not resume or json.loads(marker.read_text()) != doc:
                raise FileExistsError("Resume only with the same code and sources")
        else:
            if journal.exists():
                raise FileExistsError("Unidentified journal")
            marker.write_text(json.dumps(doc))
        rows = [json.loads(z) for z in journal.read_text().splitlines()] if journal.exists() else []
        start = time.monotonic()
        with journal.open("a", encoding="utf8") as stream:
            for i, q in enumerate(schedule(original)):
                group, j, seed, role, test = q
                if i < len(rows):
                    if rows[i]["request"] != q:
                        raise ValueError("Different schedule")
                    check(group, rows[i]["answer"])
                    continue
                if i % 10 == 0 or group in ("original", "variant"):
                    print(i, group, j, role, round(time.monotonic() - start, 1), flush=True)
                x = invoke(roots, data, group, seed, role, test)
                check(group, x)
                obs = {"request": q, "answer": x}
                print(json.dumps(obs, allow_nan=False), file=stream, flush=True)
                rows.append(obs)
        return {**doc, "calls": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/loop"))
    p.add_argument("--history", type=Path, default=Path("results/history"))
    p.add_argument("--data", type=Path, default=Path("data/history"))
    g = p.add_mutually_exclusive_group()
    for flag in ("verify", "verify-source", "preflight", "resume"):
        g.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    history = historical(args.history)
    if args.preflight:
        with runner(args.data, history) as (roots, _):
            preflight(roots, args.data)
        return
    ledger = args.out / "loop.json.gz"
    summary = args.out / "loop.json"
    if args.verify or args.verify_source:
        with gzip.open(ledger, "rt") as f:
            doc = json.load(f)
        if args.verify_source:
            with runner(args.data, history) as (_, edits):
                if doc["edits"] != edits:
                    raise ValueError("Source replay error")
        result = rebuild(doc, history)
        if json.loads(summary.read_text()) != result:
            raise ValueError("Results changed")
    else:
        if ledger.exists() or summary.exists():
            raise FileExistsError("Use a new output directory")
        doc = produce(args.out, args.data, history, args.resume)
        result = rebuild(doc, history)
        with gzip.open(ledger, "xt", encoding="utf8") as f:
            print(json.dumps(doc, allow_nan=False), file=f)
        summary.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
