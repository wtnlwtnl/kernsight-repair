"""Paired service, CI and subset-build estimates on the original four-PR alert menus."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from decisions import LETTERS, Cost, cost
from powerset_results import ADDITIONS, ALERTS, INPUTS, META, STUDY
from quartets import verify_menu
from records import ROOT, Reader, check
from score import write
from transport import command, verified

HERE = ROOT / "replication/bridge"
N = STUDY.event
ROLES = "pwabcd"
STATES = {"p": "0000", "w": "1111", **{c.lower(): ADDITIONS[c] for c in LETTERS}}
COLUMNS = {"p": "parent", "w": "bundle", **{c.lower(): c for c in LETTERS}}


def design():
    reader = Reader(ROOT / "archive")
    event = next(e for e in reader.cohort() if e.pr == N)
    verify_menu(event, STUDY)
    check(
        (event.row["base"], event.row["version"]) == (STUDY.parent, STUDY.bundle)
        and tuple(m.number for m in event.meta) == STUDY.members
        and tuple(ALERTS) == tuple(STUDY.keys),
        "cohort identity",
    )
    hashes = dict(sha_p=STUDY.parent, sha_w=STUDY.bundle)
    for c, member in zip(LETTERS, STUDY.members, strict=True):
        m = reader.members[N][member]
        check(m["verified_parent_and_title"] == "1" and m["version"], "member not verified")
        hashes["sha_" + c.lower()] = m["version"]
    check(len(set(hashes.values())) == 6, "repeated revision")
    order = list(ROLES)
    random.Random(f"bridge-{N}").shuffle(order)
    group = [dict(**META[k], event=str(N), local_workers="1", **hashes) for k in ALERTS]
    return group, order


def cmd_digest(rec, row, path):
    normal = [s.replace("$LAB/" + path + "/", "$LAB/run/") for s in rec["argv"]]
    return command(dict(rec, argv=normal), row, True)


def read(base):
    group, order = design()
    audit, values, aligned, versions = [], {}, {}, {}
    for row in group:
        k = int(row["cell"])
        label = row["benchmark"]
        panels = {"service": {}, "ci": {}, "build": {}}
        digests = {}
        for pos, role in enumerate(order, 1):
            path = base / f"{N}-{role}-{k}.json"
            r = json.loads(path.read_bytes())
            identity = r["archives"], r["compiler"]
            check(versions.setdefault(role, identity) == identity, "CI package mismatch")
            y, _ = verified(r, row, role, pos, INPUTS, True)
            check(
                r["accumulated"] is True and [x["repeat"] for x in r["runs"]] == [1, 2, 3],
                "CI setup",
            )
            mask = STATES[role]
            b = json.loads((STUDY.series / "observations" / f"{mask}-{k}.json").read_bytes())
            check(
                b["label"] == mask and b["cell"] == k and b["input"] == INPUTS[label],
                "build setup",
            )
            check(r["cargo"] == b["cargo"] and r["valgrind"] == b["valgrind"], "tool versions")
            panels["service"][role] = Cost(*([int(row[COLUMNS[role]])] * 3))
            panels["ci"][role] = y
            panels["build"][role] = cost(b["runs"])
            for env, rec, loc in (("ci", r, "task"), ("build", b, f"job-{k}")):
                h = cmd_digest(rec, row, loc)
                check(digests.setdefault(env, h) == h, "varying commands")
            audit.append(
                dict(
                    event=N,
                    cell=k,
                    role=role,
                    sha=r["sha"],
                    position=pos,
                    state=mask,
                    cpu=r["cpu"][0],
                    ci_command=digests["ci"],
                    build_command=digests["build"],
                    aligned=int(digests["ci"] == digests["build"]),
                    **y._asdict(),
                )
            )
        values[k] = panels
        aligned[k] = digests["ci"] == digests["build"]
    check(len({a["cpu"] for a in audit}) == 1, "changed CPU within event")

    return values, aligned, audit


def sign(i):
    return (i > 0) - (i < 0)


def effect(x, p):
    return dict(
        low_bp=10000 * (x.low - p.high) / p.high,
        mid_bp=10000 * (x.mid - p.mid) / p.mid,
        high_bp=10000 * (x.high - p.low) / p.low,
        direction=sign(x.mid - p.mid),
        always_lower=int(x.high < p.low),
        always_higher=int(x.low > p.high),
    )


def passes(x, p, rule, adverse, row):
    a, b = (x.low, p.high) if adverse else (x.mid, p.mid)
    if rule == "positive":
        return a > b
    if rule == "20bp":
        return 10000 * (a - b) >= 20 * b
    check(rule == "cutoff", "comparison rule")
    return (a - b) * int(row["parent"]) > b * int(row["max_unflagged_delta"])


def scores(sets):
    best = max(map(len, sets))
    union = len(set.union(*sets))
    return dict(best=best, union=union, excess=union - best)


def classify(values, keys, env, rule, adverse, restrict):
    keep = set()
    hits, reference = [set() for _ in LETTERS], [set() for _ in LETTERS]
    for k in keys:
        row = META[k]
        p = values[k][env]
        w = passes(p["w"], p["p"], rule, adverse, row)
        if not restrict or w:
            keep.add(k)
        for i, c in enumerate("abcd"):
            if row["signs"][i] == "+":
                reference[i].add(k)
            match = passes(p[c], p["p"], rule, adverse, row)
            if env == "service" and rule == "cutoff":
                check(match == (k in reference[i]) and w, "wrong reference flags")
            if match and k in keep:
                hits[i].add(k)

    def pairs(sets):
        return {(i, k) for i, s in enumerate(sets) for k in s}

    x, y = pairs(reference), pairs(hits)
    return dict(
        n_keys=len(keys),
        used=len(keep),
        **scores(hits),
        original=len(x),
        retained=len(x & y),
        lost=len(x - y),
        new=len(y - x),
    )


def analyze(values, aligned):
    contrasts, directions, panels = [], [], []
    for k, rec in values.items():
        for c in "wabcd":
            line = dict(event=N, cell=k, aligned=int(aligned[k]), role=c)
            for env, costs in rec.items():
                line.update({env + "_" + m: x for m, x in effect(costs[c], costs["p"]).items()})
                for rule in ("positive", "20bp", "cutoff"):
                    line[env + "_" + rule] = int(passes(costs[c], costs["p"], rule, False, META[k]))
            contrasts.append(line)
    groups = {"all": set(values)}
    if not all(aligned.values()):
        groups["same_command"] = {k for k in values if aligned[k]}
        groups["different_command"] = set(values) - groups["same_command"]
    for name, keys in groups.items():
        for env in ("service", "ci", "build"):
            for role in ("w", "abcd"):
                sel = [a for a in contrasts if a["cell"] in keys and a["role"] in role]
                directions.append(
                    dict(
                        event=N,
                        group=name,
                        roles=role,
                        source=env,
                        pairs=len(sel),
                        above=sum(a[env + "_direction"] > 0 for a in sel),
                        tied=sum(a[env + "_direction"] == 0 for a in sel),
                        below=sum(a[env + "_direction"] < 0 for a in sel),
                        always_above=sum(a[env + "_always_higher"] for a in sel),
                        always_below=sum(a[env + "_always_lower"] for a in sel),
                        same_as_service=sum(
                            a[env + "_direction"] == a["service_direction"] for a in sel
                        ),
                        same_as_build=sum(a[env + "_direction"] == a["build_direction"] for a in sel),
                        both_below=sum(a["ci_direction"] == a["build_direction"] == -1 for a in sel),
                        both_above=sum(a["ci_direction"] == a["build_direction"] == 1 for a in sel),
                    )
                )
            for rule in ("cutoff", "positive", "20bp"):
                for adverse in (False, True):
                    for restrict in (False, True):
                        panels.append(
                            dict(
                                event=N,
                                group=name,
                                source=env,
                                statistic="range" if adverse else "median",
                                rule=rule,
                                require_w=int(restrict),
                                **classify(values, keys, env, rule, adverse, restrict),
                            )
                        )
    return contrasts, directions, panels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measured", type=Path, default=HERE / "observations")
    parser.add_argument("--output", type=Path, default=HERE / "results")
    a = parser.parse_args()
    raw, aligned, audit = read(a.measured)
    effects, directions, panels = analyze(raw, aligned)
    for tag, data in (("ci", audit), ("effects", effects), ("signs", directions), ("panels", panels)):
        write(a.output / f"{N}-{tag}.csv", data)
    print(N, len(raw), "alerts,", sum(aligned.values()), "same normalized command")
