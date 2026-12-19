"""Compare scoped fixes with backported PR changes on reported inputs. See docs/fixes.md."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import time
from collections import Counter
from pathlib import Path

import fix_backend as b
import loop_trial as loop
import replay_history as h

from kernsight import matched, pilot

SEED = 6140743
CASES = ("14240", "19534")
CURRENT = {"14240": 39, "19534": 22}
TRIALS = (("original", 16), ("panel", None), ("variant", 20), ("maintainer", 1))


def revision():
    state = hashlib.sha256(loop.version().encode())
    for path in (
        __file__,
        b.__file__,
        b.WORKER,
        b.MANIFEST,
        b.onepoint.__file__,
        matched.__file__,
        pilot.__file__,
    ):
        state.update(Path(path).read_bytes())
    return state.hexdigest()


def prior(folder):
    summaries = json.loads((folder / "history.json").read_text())["units"]
    history = {}
    rng = random.Random(h.SEED)
    for row in summaries:
        seed = rng.getrandbits(32)
        key = row["issue"]
        if key not in CASES:
            continue
        with gzip.open(folder / (key + ".json.gz"), "rt") as f:
            doc = json.load(f)
        if (
            doc["version"] != h.revision_id()
            or h.run(h.Record(doc), seed) != row
            or doc["case"] != key
            or row["decision"] != "rolled_back"
            or row["panel"]["all"] != CURRENT[key]
            or row["panel"]["witnesses"] != CURRENT[key]
            or not row["timely"]
        ):
            raise ValueError("Study case differs from the motivating observation")
        history[key] = (doc, matched.Program(1.5 * row["warm_ns"]))
    if tuple(history) != CASES:
        raise ValueError("Unexpected case list")
    return history


def schedule(history):
    rng = random.Random(SEED)
    used = {33541292, 12350254, 12457395, 19006211, 19006212}
    for doc, _ in history.values():
        used.update(c["request"][-1] for c in doc["calls"])
    used.update(r[2] for r in loop.schedule((None, history["14240"][0], set(used))))

    def new():
        seed = rng.getrandbits(32)
        if seed in used:
            raise ValueError("Repeated hash seed")
        used.add(seed)
        return seed

    plans = {}
    for issue in CASES:
        records = []
        if issue == "19534":
            records.append(["oracle", 0, new(), "local", ""])
        test = b.CASES[issue]["test_module"] + "::" + b.CASES[issue]["test"]
        for group, n in TRIALS:
            for j in range(CURRENT[issue] if n is None else n):
                task = ""
                arms = b.ROLES[issue]
                if group == "panel":
                    task = history[issue][0]["panel"]["used"][j]
                elif group == "maintainer":
                    task = test
                    arms = (*arms, "head")
                order = rng.sample(arms, len(arms))
                seed = new()
                for role in order:
                    records.append([group, j, seed, role, task])
        if issue == "14240":
            records.append(["naive", 0, new(), "naive", test])
        plans[issue] = records
    return plans


def check(issue, group, answer):
    if "failure" in answer:
        if not isinstance(answer["failure"], str) or not answer["failure"] or len(answer) != 1:
            raise ValueError("Malformed execution failure")
        return
    if group in ("original", "variant"):
        fields = {"ns"}
        if issue == "19534":
            fields.update(("representation", "order"))
            if (
                not isinstance(answer["order"], str)
                or len(bytes.fromhex(answer["representation"])) != 32
            ):
                raise ValueError("Missing output information")
        if set(answer) != fields or type(answer["ns"]) is not int or answer["ns"] <= 0:
            raise ValueError("Invalid timing")
    elif group == "oracle":
        if (
            set(answer)
            != {"generated", "nonzero", "incorrect", "accepted", "outside", "unexpected"}
            or any(type(v) is not int or v < 0 for v in answer.values())
            or answer["generated"] != 120
            or answer["outside"] != 16
            or answer["nonzero"] > 120
            or answer["accepted"] > 120
            or answer["incorrect"] > answer["accepted"]
            or answer["unexpected"] > 16
        ):
            raise ValueError("Incorrect oracle counts")
    elif answer != {"passed": True}:
        raise ValueError("Unexpected functional observation")


def group_calls(issue, plan, observations):
    groups = {}
    for expect, call in zip(plan, observations, strict=True):
        if expect != call["request"]:
            raise ValueError("Schedule changed")
        key, j, _, role, _ = expect
        answer = call["answer"]
        check(issue, key, answer)
        values = groups.setdefault(key, [])
        if len(values) == j:
            values.append({})
        values[j][role] = answer
    return groups


def observations(issue, blocks):
    roles = b.ROLES[issue]
    result = []
    for token, cells in enumerate(blocks):
        if cells.keys() != set(roles):
            raise ValueError("Incomplete observation")
        times = {roles.index(k): v.get("ns") for k, v in cells.items()}
        valid = {k: v is not None and times[0] is not None for k, v in times.items()}
        result.append(matched.Sample(token, tuple(times), times, valid))
    return result


def outcomes(issue, blocks, target):
    roles = b.ROLES[issue]
    cells = matched.score(
        observations(issue, blocks), target, (1, 2, 3) if issue == "14240" else (1, 2)
    )
    details = {}
    for i, role in enumerate(roles):
        row = cells[i]
        row["failures"] = dict(Counter(x[role]["failure"] for x in blocks if "failure" in x[role]))
        pairs = [
            (x["current"], x[role]) for x in blocks if "ns" in x["current"] and "ns" in x[role]
        ]
        if len(pairs) != row["valid"]:
            raise ValueError("Inconsistent contrast denominator")
        if issue == "19534":
            for key in ("representation", "order"):
                row[key + "_changed"] = sum(a[key] != v[key] for a, v in pairs)
        details[role] = row
    return details


def functional(issue, groups):
    return {
        role: dict(Counter(v[role].get("failure", "pass") for v in groups["panel"]))
        for role in b.ROLES[issue]
    }


def lock(issue, groups, target):
    """Depends only on the current test panel, generated checks and the first 16 blocks."""
    blocks = groups["original"]
    if len(blocks) != 16 or len(groups["panel"]) != CURRENT[issue]:
        raise ValueError("Decision must be complete before the variant stream")
    pick = matched.choose(observations(issue, blocks), target, compose=issue == "14240")
    stats = outcomes(issue, blocks[3:], target)
    panel = functional(issue, groups)
    review = {}
    for role, row in stats.items():
        missing = row["valid"] != 13
        unstable = panel["current"].get("pass", 0) != CURRENT[issue]
        test = panel[role].get("pass", 0) != CURRENT[issue]
        changed = bool(row.get("representation_changed") or row.get("order_changed"))
        review[role] = {
            "missing": missing,
            "reference_failure": unstable,
            "test_failure": test,
            "structure_change": changed,
        }
    oracle = None
    if issue == "19534":
        oracle = groups["oracle"][0]["local"]
        review["local"]["invalid_guard"] = bool(
            "failure" in oracle or oracle["incorrect"] or oracle["unexpected"]
        )
    role = b.ROLES[issue][pick["confirmed"]] if pick["confirmed"] else None
    return {
        **pick,
        "limit_ns": target.limit_ns,
        "pilot": outcomes(issue, blocks[:3], target),
        "audit": stats,
        "panel": panel,
        "oracle": oracle,
        "vetoes": review,
        "candidate": role,
        "retained": role if role and not any(review[role].values()) else None,
    }


def prefix(issue, plan, calls, target):
    first = next(i for i, q in enumerate(plan) if q[0] == "variant")
    groups = group_calls(issue, plan[:first], calls[:first])
    return lock(issue, groups, target)


def result(issue, trial, plan, historical):
    original, target = historical
    if trial["issue"] != issue or trial["version"] != revision():
        raise ValueError("Different study implementation or case")
    edits = trial["edits"]["edits"]
    expected = (
        {
            "local": ["loop-slice"],
            "merged": ["pr", "pr"],
            "both": ["loop-slice", "pr", "pr"],
            "naive": ["pr"],
        }
        if issue == "14240"
        else {"local": ["onepoint"], "merged": ["pr"]}
    )
    if {k: [z["scope"] for z in v] for k, v in edits.items()} != expected:
        raise ValueError("Wrong repair family")
    for stack in edits.values():
        if stack[0]["from"] != original["edit"]["before_edit"]:
            raise ValueError("Unrecognized intervention")
        for z in stack:
            if (
                z["lines"] <= 0
                or z["to"] == z["from"]
                or any(len(bytes.fromhex(z[k])) != 32 for k in ("from", "to", "diff"))
            ):
                raise ValueError("Malformed source evidence")
    groups = group_calls(issue, plan, trial["calls"])
    decision = prefix(issue, plan, trial["calls"], target)
    if decision != trial["frozen"]:
        raise ValueError("Decision changed since variant evaluation began")
    held = outcomes(issue, groups["variant"], target)
    extra = groups["maintainer"][0]
    if "naive" in groups:
        extra = {**extra, **groups["naive"][0]}
    return {**decision, "variant": held, "maintainer": extra}


def store(path, data):
    temp = path.with_suffix(".partial")
    with temp.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=True, allow_nan=False, indent=2)
        f.write("\n")
    temp.replace(path)


def collect(args, issue, plan, history):
    path = args.out / "progress" / issue
    path.mkdir(exist_ok=True, parents=True)
    marker, journal, decision = path / "run.json", path / "calls.jsonl", path / "frozen.json"
    with b.setup(args.data, args.source, issue, history[0]) as (roots, meta, _):
        doc = {"issue": issue, "version": revision(), "edits": meta}
        if marker.is_file():
            if not args.resume or json.loads(marker.read_text()) != doc:
                raise ValueError("Use --resume only for the same trial")
        elif journal.exists() or decision.exists():
            raise ValueError("Unidentified previous experiment")
        else:
            store(marker, doc)
        rows = [json.loads(l) for l in journal.read_text().splitlines()] if journal.exists() else []
        if len(rows) > len(plan):
            raise ValueError("Too many observations")
        start = time.monotonic()
        with journal.open("a", encoding="utf8") as records:
            for i, q in enumerate(plan):
                group, j, _, role, _ = q
                if group == "variant" and not doc.get("frozen"):
                    frozen = prefix(issue, plan, rows, history[1])
                    if not decision.exists():
                        if len(rows) > i:
                            raise ValueError("Missing original decision")
                        store(decision, frozen)
                    doc["frozen"] = json.loads(decision.read_text())
                    if frozen != doc["frozen"]:
                        raise ValueError("Decision mismatch")
                if i < len(rows):
                    if rows[i]["request"] != q:
                        raise ValueError("Different ordering")
                    check(issue, group, rows[i]["answer"])
                    continue
                answer = b.run(roots, args.source, issue, q)
                check(issue, group, answer)
                entry = {"request": q, "answer": answer}
                print(json.dumps(entry, allow_nan=False), file=records, flush=True)
                rows.append(entry)
                if group != "panel" or i % 20 == 0 or "failure" in answer:
                    print(
                        issue,
                        group,
                        j,
                        role,
                        answer.get("failure", answer.get("ns", "ok")),
                        round(time.monotonic() - start, 1),
                        flush=True,
                    )
        return {**doc, "calls": rows}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/fixes"))
    cli.add_argument("--source", type=Path, default=Path("data/history"))
    cli.add_argument("--history", type=Path, default=Path("results/history"))
    cli.add_argument("--out", type=Path, default=Path("runs/fixes"))
    cli.add_argument("--fetch", action="store_true")
    flags = cli.add_mutually_exclusive_group()
    for name in ("verify", "verify-source", "resume", "preflight"):
        flags.add_argument("--" + name, action="store_true")
    args = cli.parse_args()
    history = prior(args.history)
    plans = schedule(history)
    if not args.verify:
        b.prepare(args.data, args.source, args.fetch)
    output = {}
    summary = args.out / "fixes.json"
    verify = args.verify or args.verify_source
    for issue in CASES:
        path = args.out / (issue + ".json.gz")
        if args.preflight:
            with b.setup(args.data, args.source, issue, history[issue][0]) as (roots, meta, _):
                print(issue, meta)
                if issue == "19534":
                    checks = b.run(
                        roots, args.source, issue, ["oracle", 0, 12350254, "local", ""], debug=True
                    )
                    check(issue, "oracle", checks)
                    if "failure" in checks or checks["incorrect"] or checks["unexpected"]:
                        raise ValueError("Bad generated witness")
                    print(checks)
            continue
        if verify or (args.resume and path.is_file()):
            with gzip.open(path, "rt", encoding="utf8") as f:
                trial = json.load(f)
            if args.verify_source or args.resume:
                with b.setup(args.data, args.source, issue, history[issue][0]) as (_, meta, _):
                    if meta != trial["edits"]:
                        raise ValueError("Changed source")
        else:
            if path.exists() or summary.exists():
                raise FileExistsError("Choose a new output path")
            trial = collect(args, issue, plans[issue], history[issue])
            with gzip.open(path, "xt", encoding="utf8") as f:
                json.dump(trial, f, allow_nan=False)
        output[issue] = result(issue, trial, plans[issue], history[issue])
        obj = output[issue]
        print(issue, obj["candidate"], obj["retained"], obj["maintainer"], flush=True)
    if args.preflight:
        return
    if verify:
        if json.loads(summary.read_text()) != output:
            raise ValueError("Summary differs from observations")
    elif not summary.exists():
        store(summary, output)
    elif json.loads(summary.read_text()) != output:
        raise ValueError("Unexpected modified summary")


if __name__ == "__main__":
    main()
