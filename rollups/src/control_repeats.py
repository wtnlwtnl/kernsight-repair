"""Repeat the first matching key per member whose Git tree changed only in tests/."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from records import DIMS, Reader, check, rows
from reference_trees import inspect
from score import write
from transport import HERE, MARGINS, verified

BASE = HERE / "tests_only"


def choose(reader):
    controls = {(r["event"], r["member"]): r for r in inspect(reader) if r["verified"]}
    prior = {(int(r["event"]), int(r["cell"])) for r in rows(HERE / "cases.csv")}
    found = []
    for e in reader.cohort():
        keys = e.flags()
        if not keys or e.common(keys) != keys:
            continue
        for pos, m in enumerate(e.meta):
            record = controls.get((e.pr, m.number))
            if not record:
                continue
            check(
                m.tests_only and m.same_diffstat and record["parent"] == e.row["base"],
                "tree identities",
            )
            hits = [k for k in keys if e.observed(pos, k).hit()]
            if not hits:
                continue
            k = min(hits, key=lambda k: (e.whole[k].a, k))
            w, t = e.whole[k], e.observed(pos, k)
            found.append(
                dict(
                    event=str(e.pr),
                    member=m.number,
                    matches=len(hits),
                    cell=k,
                    **{f: e.cells[k][f] for f in DIMS},
                    p=w.a,
                    w=w.b,
                    t=t.b,
                    sha_p=e.row["base"],
                    sha_w=e.row["version"],
                    sha_t=record["version"],
                    reused_key=int((e.pr, k) in prior),
                )
            )
    check(len(found) == 12 and sum(r["reused_key"] for r in found) == 3, "test-only members")
    return sorted(found, key=lambda r: (int(r["event"]), r["member"]))


def schedule(items):
    groups = defaultdict(list)
    for r in items:
        groups[r["event"]].append(r)
    for event, group in sorted(groups.items(), key=lambda x: int(x[0])):
        check(len({(r["cell"], r["sha_p"], r["sha_w"]) for r in group}) == 1, "different targets")
        job = dict(group[0])
        roles = ["p", "w"]
        for r in sorted(group, key=lambda r: r["member"]):
            name = "t" + str(r["member"])
            job["sha_" + name] = r["sha_t"]
            roles.append(name)
        check(len(roles) == len(set(roles)), "duplicate roles")
        random.Random("tests-only-" + event).shuffle(roles)
        for position, role in enumerate(roles, 1):
            yield job, role, position


def analyze(items, observed, allow_missing):
    inventory = []
    counts = defaultdict(dict)
    inputs = json.loads((HERE / "inputs.json").read_bytes())
    tools = set()
    hashes = {}
    for job, role, pos in schedule(items):
        event = job["event"]
        dest = observed / f"{event}-{role}.json"
        if not dest.is_file() and allow_missing:
            continue
        rec = json.loads(dest.read_bytes())
        values, cmd = verified(rec, job, role, pos, inputs, True)
        check(hashes.setdefault(event, cmd) == cmd, "changed command")
        tools.add((rec["cargo"], rec["valgrind"]))
        # Check any binary encountered previously against its archived hash.
        for other in (HERE / "controlled").glob(f"{event}-*.json"):
            early = json.loads(other.read_bytes())
            if early["sha"] == rec["sha"]:
                check(early["archives"] == rec["archives"], "archive changed")
        counts[event][role] = values
        inventory.append(
            dict(
                event=event,
                cell=job["cell"],
                role=role,
                sha=rec["sha"],
                position=pos,
                cpu=rec["cpu"][0],
                command=cmd,
                **values._asdict(),
            )
        )
    check(len(tools) <= 1, "changed environment")
    check(
        allow_missing or (len(inventory) == 34 and len(counts) == 11),
        "incomplete tests-only replication",
    )
    detail = []
    for r in items:
        data = counts[r["event"]]
        ref = {k: [r[k]] for k in "pwt"}
        ids = {"p": "p", "w": "w", "t": "t" + str(r["member"])}
        if all(name in data for name in ids.values()):
            vals = {k: data[name] for k, name in ids.items()}
            variants = dict(archive=ref, median={k: [v.mid] for k, v in vals.items()}, range=vals)
        else:
            check(allow_missing, "absent local observation")
            variants = dict(archive=ref)
        for mode, d in variants.items():
            p, w, t = max(d["p"]), min(d["w"]), min(d["t"])
            for bp in MARGINS:
                left = clears(t, p, bp)
                whole = clears(w, p, bp)
                detail.append(
                    dict(
                        event=r["event"],
                        member=r["member"],
                        cell=r["cell"],
                        benchmark=r["benchmark"],
                        mode=mode,
                        bp=bp,
                        t_up=int(left),
                        w_up=int(whole),
                        both=int(left and whole),
                        in_both=int(
                            left
                            and whole
                            and clears(r["w"], r["p"], bp)
                            and clears(r["t"], r["p"], bp)
                        ),
                        t_bp=10000 * (t - p) / p,
                        w_bp=10000 * (w - p) / p,
                    )
                )
    return dict(
        test_selection=items,
        test_tasks=inventory,
        test_detail=detail,
        test_summary=list(summary(detail)),
    )


def clears(a, b, bp):
    return a > b and 10000 * (a - b) >= bp * b


def summary(data):
    for scope in ("all", "without_blob"):
        by = defaultdict(list)
        for r in data:
            if scope == "all" or r["benchmark"] != "include-blob":
                by[r["mode"], r["bp"]].append(r)
        for (mode, bp), group in by.items():
            yield dict(
                scope=scope,
                mode=mode,
                bp=bp,
                members=len(group),
                events=len({r["event"] for r in group}),
                workloads=len({r["benchmark"] for r in group}),
                **{k: sum(r[k] for r in group) for k in ("t_up", "w_up", "both", "in_both")},
                events_both=len({r["event"] for r in group if r["both"]}),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    if a.partial and a.output.resolve() == (HERE / "results").resolve():
        p.error("Keep incomplete records separate")
    results = analyze(choose(Reader()), a.observed, a.partial)
    for name, records in results.items():
        if records:
            write(a.output / (name + ".csv"), records)
        print(name, len(records))
