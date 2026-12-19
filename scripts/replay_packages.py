"""Controlled rollback of complete, hash-pinned SymPy package snapshots."""

from __future__ import annotations

import argparse
import gzip
import json
import random
import shutil
import time
from dataclasses import asdict
from functools import partial
from pathlib import Path

from package_data import SEED, TrialError, churn, designs, inspect, invoke, snapshots

from kernsight.jobs import GATE, WARM, Job
from kernsight.packages import METHODS, accepted, rankings, select, threshold
from kernsight.verification import Pair, check


def restore_module(roots, filename):
    # Construct a new private tree. Neither endpoint is modified.
    source = roots["head"] / filename
    dest = roots["narrow"] / filename

    def ignore(directory, names):
        return [name for name in names if Path(directory, name) == roots["base"] / filename]

    shutil.copytree(roots["base"], roots["narrow"], ignore=ignore)
    if source.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)


def comparison(control, proposed, rng):
    trials = []
    for _ in range(GATE.samples):
        seed = rng.getrandbits(32)
        first = bool(rng.getrandbits(1))
        try:
            if first:
                a = proposed(seed)["ns"]
                b = control(seed)["ns"]
            else:
                b = control(seed)["ns"]
                a = proposed(seed)["ns"]
        except TrialError as e:
            return {"trials": trials, "failure": e.data, "failed_seed": seed, "edited_first": first}
        trials.append({"seed": seed, "pair": asdict(Pair(b, a, True, first))})
    return {"trials": trials}


def execute(roots, test, seed):
    rng = random.Random(seed)
    deploy = rng.randint(18, 22)
    changed = churn(roots["head"], roots["base"])
    roles = ["narrow", "head"] if len(changed) > 1 else ["head"]
    live = {r: partial(invoke, roots, test, r) for r in ["head", "base", "narrow"]}
    monitor = []
    row = {
        "seed": seed,
        "switch": deploy,
        "changed": changed,
        "trace": monitor,
        "profiles": {},
        "screens": {},
        "confirmations": {},
        "control": None,
        "decision": "abstain",
        "choice": None,
    }
    job = Job((live["head"],))
    try:
        for k in range(deploy + 12):
            if k == deploy:
                job.live = (live["base"],)
            draw = rng.getrandbits(32)
            ns = job.live[0](draw)["ns"]
            monitor.append({"ns": ns, "seed": draw})
            if len(monitor) >= WARM:
                bounds = threshold([s["ns"] for s in monitor])
                if bounds.alarm is not None:
                    break
        # Only a release observed before the alarm can enter the deployment path.
        eligible = bounds.alarm is not None and job.live[0] is live["base"]
        trial_seed = rng.getrandbits(32)
        row["profile_seed"] = trial_seed
        for r in ("head", "base"):
            stats = invoke(roots, test, r, trial_seed, "profile")["profile"]
            row["profiles"][r] = [item for item in stats if item[0] in changed]
        order, _ = rankings(changed, row["profiles"]["head"], row["profiles"]["base"])
        if "narrow" in roles:
            row["restored"] = order["cumulative"][0]
            restore_module(roots, row["restored"])
    except TrialError as e:
        row["failure"] = e.data
        return row

    for r in roles:
        screen = comparison(live["base"], live[r], rng)
        row["screens"][r] = screen
        if eligible and row["choice"] is None and accepted(screen, bounds.limit_ns):
            row["choice"] = r
            audit = {}

            def verify(audit=audit):
                audit.update(comparison(live["base"], job.live[0], rng))
                return accepted(audit, bounds.limit_ns)

            keep = job.commit(job.live, (live[r],), verify)
            row["decision"] = "kept" if keep else "rolled_back"
            if job.live[0] is not live[r if keep else "base"]:
                raise RuntimeError("Invalid live binding after post-check")
        else:
            audit = comparison(live["base"], live[r], rng)
        row["confirmations"][r] = audit
    row["control"] = comparison(live["base"], live["base"], rng)
    return row


def require(condition):
    if not condition:
        raise ValueError("Inconsistent package evidence")


def verify_draws(row):
    rng = random.Random(row["seed"])
    require(row["switch"] == rng.randint(18, 22))
    for point in row["trace"]:
        require(point["seed"] == rng.getrandbits(32) and point["ns"] > 0)
    if "failure" in row:
        require(row["decision"] == "abstain" and row["choice"] is None and not row["screens"])
        return
    require(row["profile_seed"] == rng.getrandbits(32))

    def series(s):
        for v in s["trials"]:
            require(v["seed"] == rng.getrandbits(32))
            require(v["pair"]["edited_first"] == bool(rng.getrandbits(1)))
            require(v["pair"]["same_result"] is True)
        if "failure" in s:
            require(len(s["trials"]) < GATE.samples and s["failed_seed"] == rng.getrandbits(32))
            require(s["edited_first"] == bool(rng.getrandbits(1)))
        else:
            require(len(s["trials"]) == GATE.samples)

    roles = ["narrow", "head"] if len(row["changed"]) > 1 else ["head"]
    require(set(roles) == set(row["screens"]) == set(row["confirmations"]))
    for r in roles:
        series(row["screens"][r])
        series(row["confirmations"][r])
    series(row["control"])


def score(row, case):
    verify_draws(row)
    targets = set(case["files"])
    changed = row["changed"]
    require(targets and targets.issubset(changed))
    info = {
        "id": case["id"],
        "files": len(changed),
        "labelled": len(targets),
        "options": len(changed) > 1,
        "decision": row["decision"],
        "choice": row["choice"],
        "compatible": "failure" not in row,
        "random": len(targets) / len(changed),
        "early": False,
        "timely": False,
        "full_screen": False,
        "full_both": False,
        "full_timely": False,
        "control": False,
        "narrow_both": False,
        "narrow_screen": False,
        "narrow_timely": False,
        "joint": False,
        "kept": False,
        "deployed": False,
    }
    if "failure" in row:
        info["failure"] = row["failure"]
        return info
    bounds = threshold([v["ns"] for v in row["trace"]])
    alarm = bounds.alarm
    require(len(row["trace"]) == (alarm + 1 if alarm is not None else row["switch"] + 12))
    info.update(
        early=alarm is not None and alarm < row["switch"],
        timely=alarm is not None and alarm >= row["switch"],
    )
    order, ties = rankings(changed, row["profiles"]["head"], row["profiles"]["base"])
    info["ties"] = ties
    info["rank"] = {k: min(v.index(t) for t in targets) + 1 for k, v in order.items()}
    info["top"] = order["cumulative"][0]
    if info["options"]:
        require(row["restored"] == info["top"])
    limit = bounds.limit_ns
    select_role = select(row["screens"], limit, info["options"]) if info["timely"] else None
    require(row["choice"] == select_role)
    kept = bool(select_role and accepted(row["confirmations"][select_role], limit))
    require(
        row["decision"] == ("abstain" if not select_role else "kept" if kept else "rolled_back")
    )
    info.update(
        joint=bool(kept and info["top"] in targets),
        kept=kept,
        deployed=bool(select_role),
        control=accepted(row["control"], limit),
    )
    for r, prefix in [("head", "full"), ("narrow", "narrow")]:
        if r not in row["screens"]:
            continue
        a = row["screens"][r]
        b = row["confirmations"][r]
        info[prefix + "_screen"] = accepted(a, limit)
        info[prefix + "_both"] = accepted(a, limit) and accepted(b, limit)
        info[prefix + "_timely"] = info[prefix + "_both"] and info["timely"]
        for stage, s in [("screen", a), ("audit", b)]:
            if "failure" not in s:
                metrics = check([Pair(**v["pair"]) for v in s["trials"]], limit)
                info[prefix + "_" + stage + "_wins"] = metrics.wins
                info[prefix + "_" + stage + "_gain"] = metrics.median_gain
            else:
                info[prefix + "_" + stage + "_failure"] = s["failure"]
    return info


def summary(units):
    def reduce(items):
        keys = [
            "compatible",
            "early",
            "timely",
            "control",
            "narrow_screen",
            "narrow_both",
            "narrow_timely",
            "full_screen",
            "full_both",
            "full_timely",
            "deployed",
            "kept",
            "joint",
        ]
        stats = {k: sum(u[k] for u in items) for k in keys}
        stats["n"] = len(items)
        stats["rank"] = {}
        for m in METHODS:
            eligible = [u for u in items if "rank" in u]
            stats["rank"][m] = {
                "top1": sum(u["rank"][m] == 1 for u in eligible),
                "ties": sum(u["ties"][m] > 1 for u in eligible),
                "timely_hit": sum(u["timely"] and u["rank"][m] == 1 for u in eligible),
            }
        stats["expected_random_hits"] = sum(u["random"] for u in items if "rank" in u)
        return stats

    return {
        "all": reduce(units),
        "multiple": reduce([u for u in units if u["options"]]),
        "outside_patch": reduce([u for u in units if u["files"] > u["labelled"]]),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/swe"))
    p.add_argument("--out", type=Path, default=Path("runs/packages"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check-only", action="store_true")
    p.add_argument("--preflight", action="store_true")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    if not args.verify:
        inspect(args.data, args.fetch, args.preflight)
        if args.check_only or args.preflight:
            return
        args.out.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    outcomes = []
    for i, (case, seed) in enumerate(designs(), 1):
        path = args.out / (case["id"] + ".json.gz")
        if args.verify or (args.resume and path.is_file()):
            with gzip.open(path, "rt") as f:
                row = json.load(f)
        else:
            if path.exists():
                raise FileExistsError("Use a fresh output directory or --resume")
            print("Run", i, case["id"], round(time.monotonic() - start, 2), flush=True)
            with snapshots(args.data, case) as roots:
                row = execute(roots, case["test"], seed)
            temporary = path.with_suffix(".partial")
            with gzip.open(temporary, "wt") as f:
                json.dump(row, f, allow_nan=False)
            temporary.replace(path)
        require(row["seed"] == seed)
        unit = score(row, case)
        outcomes.append(unit)
        if not args.verify:
            print(
                "Result",
                case["id"],
                unit["decision"],
                unit["choice"],
                unit.get("failure", ""),
                flush=True,
            )
    doc = {"seed": SEED, "units": outcomes, "results": summary(outcomes)}
    out = args.out / "packages.json"
    if args.verify:
        require(doc == json.loads(out.read_text()))
    else:
        out.write_text(json.dumps(doc, allow_nan=False, indent=2) + "\n")
    print("Verified", len(outcomes), "package episodes")
    print(doc["results"]["all"])


if __name__ == "__main__":
    main()
