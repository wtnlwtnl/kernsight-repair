"""Check changed tests, in both directions, on the retained SWE-Perf deployments."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from package_data import churn, designs, snapshots
from replay_history import panel, worker
from replay_packages import restore_module

from kernsight.preservation import ROLES, summary

SEED = 274813


def tasks(roots, endpoint, case):
    other = "head" if endpoint == "base" else "base"
    p = panel(roots[other], roots[endpoint])
    if case["test"] in p["used"]:
        p["used"].remove(case["test"])
        p["excluded"].append(case["test"])
    return p


def measure(roots, side, case, narrow):
    plan = tasks(roots, side, case)
    roles = (*ROLES, "narrow") if narrow else ROLES
    outcomes = {}
    for i, test in enumerate(sorted(plan["used"])):
        seed = SEED + i
        answer = {}
        for role in roles:
            o = worker(roots[role], roots[side], test, "panel", seed)
            if o.get("passed") is not True and "failure" not in o:
                raise ValueError("No test outcome")
            answer[role] = o.get("failure", "pass")
        outcomes[test] = {"seed": seed, **answer}
    return {"excluded": plan["excluded"], "tests": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/swe"))
    parser.add_argument("--out", type=Path, default=Path("runs/packages"))
    parser.add_argument("--resume", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--verify-source", action="store_true")
    args = parser.parse_args()
    sources = args.out / "packages.json"
    h = hashlib.sha256(sources.read_bytes()).hexdigest()
    kept = {r["id"]: r for r in json.loads(sources.read_text())["units"] if r["kept"]}
    file = args.out / "panel.json"
    check = args.verify or args.verify_source
    if file.exists() and not check:
        raise FileExistsError("Use --verify or a fresh run")
    if check:
        d = json.loads(file.read_text())
        results = d["observations"]
    else:
        results = {}
    started = time.monotonic()
    if not args.verify:
        for case, _ in designs():
            k = case["id"]
            if k not in kept:
                continue
            dest = args.out / (k + ".panel.json")
            print(k, "elapsed", round(time.monotonic() - started, 1), flush=True)
            if args.resume and not check and dest.exists():
                done = json.loads(dest.read_text())
                if done["source"] != h:
                    raise ValueError("Inconsistent prior measurement")
                results[k] = done["study"]
                continue
            with snapshots(args.data, case) as roots:
                choice = kept[k]
                changed = churn(roots["head"], roots["base"])
                narrow = choice["choice"] == "narrow"
                if choice["top"] not in changed or len(changed) != choice["files"]:
                    raise ValueError("Unexpected proposal")
                if args.verify_source:
                    for side in ROLES:
                        p = tasks(roots, side, case)
                        if p["excluded"] != results[k][side]["excluded"] or sorted(
                            p["used"]
                        ) != sorted(results[k][side]["tests"]):
                            raise ValueError("Test selection differs")
                else:
                    if narrow:
                        restore_module(roots, choice["top"])
                    results[k] = {side: measure(roots, side, case, narrow) for side in ROLES}
                    temp = dest.with_suffix(".tmp")
                    temp.write_text(json.dumps({"source": h, "study": results[k]}) + "\n")
                    temp.replace(dest)
    document = {
        "source_sha256": h,
        "observations": results,
        "summary": summary(results, kept, SEED),
    }
    if check:
        if d != document:
            raise ValueError("Preservation summary changed")
    else:
        file.write_text(json.dumps(document, indent=2, allow_nan=False) + "\n")
    for side in ROLES:
        print(side, document["summary"][side]["all"])


if __name__ == "__main__":
    main()
