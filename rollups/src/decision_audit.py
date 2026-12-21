"""Recount finite intervention decisions from raw JSON without importing the study code.

Run with Python 3.11+ and -I -S. The four menus cover source experiments
only. The separately developed parser edit is outside the original menus.
"""

from __future__ import annotations

import argparse
import csv
import json
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = {
    165760: ("factorial", [165458, 164217, 165569, 165047]),
    162859: ("powerset", [162450, 162543, 162712, 162747]),
    164224: ("controls/164224", [163425, 164074, 164089, 164150]),
    166613: ("controls/166613", [165489, 166248, 166264, 166492]),
}
PROBES = ("hello_debug", "hello_opt", "unused", "derive_doc", "path8")
LEVELS = {"0.1%": 10, "0.2%": 20, "0.5%": 50, "1%": 100}
PERCENT = ("low", "median", "high")


def verify(predicate, description):
    if not predicate:
        raise ValueError(description)


def readfile(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def triples(runs):
    verify(sorted(r["repeat"] for r in runs) == [1, 2, 3], "invalid repetition numbers")
    x = [r["instructions"] for r in runs]
    verify(all(type(n) is int and 0 < n < 2**53 for n in x), "invalid count")
    return sorted(x)


def behavior(r):
    """Recover each constraint directly from assembly labels and positions."""
    checks = []
    calls = ("@overaligned_fastcall@8", "_overaligned_stdcall@8", "overaligned_vectorcall@@8")
    verify(
        sorted(x["target"] for x in r["abi"]) == ["i686-pc-windows-gnu", "i686-pc-windows-msvc"],
        "missing target",
    )
    if all(name in t["assembly"]["observed"] for name in calls for t in r["abi"]):
        checks.append("symbol")
    diag, mov, path = (r["ui"][i] for i in "BCD")
    for error in diag["reports"]:
        lines = {v[0] for v in error["positions"]}
        notes = [pos[0] for d in error["children"] if d["level"] == "note" for pos in d["positions"]]
        if (
            diag["status"] == 1
            and error["level"] == "error"
            and lines == {6, 7}
            and all(line in notes for line in [11, 16, 21])
        ):
            checks.append("diagnostic")
            break
    if mov["status"] == 0 and "error" not in [d["level"] for d in mov["reports"]]:
        checks.append("move")
    if path["status"] == 0 and any(
        d["level"] == "note"
        and d["message"] == "showing the spans of the path"
        and d["positions"] == [[20, 17, 20, 23]]
        for d in path["reports"]
    ):
        checks.append("span")
    return checks


def instrumented(folder, link):
    keys = {
        key: dict(
            family="helloworld" if key.startswith("hello") else key,
            group="target",
            label=key,
        )
        for key in PROBES
    }
    options = {}
    for head, x, y, z in product("AZR", "01", "01", "01"):
        name = head + "-" + x + y + z
        options[name] = dict(edits=name.count("0") + int(head != "A"), forward=head == "R")
    counts = {}
    for name in (*options, "parent-0"):
        actual = "repeat" if link and name == "A-111" else name
        r = json.loads((folder / "observations" / (actual + ".json")).read_bytes())
        verify(r["label"] == actual, "version mismatch")
        if name in options:
            options[name]["witnesses"] = behavior(r)
        if link:
            lnk = json.loads((folder / "linked" / (actual + ".json")).read_bytes())
            verify(lnk["label"] == actual and lnk["binaries"] == r["binaries"], "linking")
        counts[name] = {}
        for key in keys:
            jobs = lnk["runs"] if link and key.startswith("hello") else r["observations"]
            match = [j for j in jobs if j["input"] == key and not j["status"]]
            counts[name][key] = triples(match)
    return dict(
        mode="link" if link else "object",
        parent="parent-0",
        whole="A-111",
        options=options,
        counts=counts,
        keys=keys,
        tests={
            "remove": [],
            "spell": ["symbol"],
            "replace": ["symbol"],
            "all_witnesses": ["symbol", "diagnostic", "move", "span"],
        },
    )


def quartet(folder, docs):
    keys = {}
    for k in readfile(folder / "menu.csv"):
        keys[k["cell"]] = dict(
            family=k["benchmark"],
            label=" · ".join(k[n] for n in ("benchmark", "profile", "scenario")),
            group=k["group"],
            primary=k["category"] == "primary",
            transferred=[int(k["max_unflagged_delta"]), int(k["parent"])],
        )
    options = {}
    counts = {}
    for name in [f"{i:04b}" for i in range(16)] + ["rebuild"]:
        b = json.loads((folder / "builds" / (name + ".json")).read_bytes())
        verify(name == b["source"]["label"], "build mismatch")
        probe = b["witness"]
        witnesses = []
        if docs:
            if (
                probe["entries"] == ["Type"]
                and probe["links"] == ["struct.Type.html"]
                and probe["summaries"] == ["foo bar baz"]
            ):
                witnesses.append("doc")
        else:
            verify(probe is None, "undocumented probe")
        if name != "rebuild":
            options[name] = dict(edits=name.count("0"), forward=False, witnesses=witnesses)
        else:
            verify(witnesses == options["1111"]["witnesses"], "unstable witness")
        counts[name] = {}
        for k in keys:
            r = json.loads((folder / "observations" / f"{name}-{k}.json").read_bytes())
            verify(
                name == r["label"] and k == str(r["cell"]) and r["binaries"] == b["binaries"],
                "incorrect compiler or task",
            )
            counts[name][k] = triples(r["runs"])
    return dict(
        mode="single",
        parent="0000",
        whole="1111",
        options=options,
        counts=counts,
        keys=keys,
        tests={"cost": [], **({"docs": ["doc"], "docs_gains": ["doc"]} if docs else {})},
    )


def menus(root, event):
    path, members = SETS[event]
    if event == 165760:
        versions = [instrumented(root / path, mode) for mode in [False, True]]
    else:
        versions = [quartet(root / path, event == 162859)]
    for v in versions:
        yield v | dict(event=event, members=members)


def tasks(menu, condition, scope="all", omit=""):
    keys = []
    for k, item in menu["keys"].items():
        if omit and omit == item["family"]:
            continue
        if item["group"] == "protect":
            if condition == "docs_gains":
                keys.append(k)
        elif (
            scope in ("all", k)
            or (scope == "primary" and item.get("primary"))
            or (scope == "core" and item["group"] == "core")
        ):
            keys.append(k)
    verify(any(menu["keys"][k]["group"] != "protect" for k in keys), "empty target list")
    return keys


def verdicts(menu, condition, bp, *, scope="all", omit="", rebuilt=False):
    """Determine every feasible set by cross multiplication on the raw counts."""
    keys = tasks(menu, condition, scope, omit)
    verify(condition in menu["tests"], "invalid constraint")
    verify(bp is None or bp >= 0, "negative tolerance")
    verify(not rebuilt or "rebuild" in menu["counts"], "missing rebuild")
    verdict = []
    for state, rule in menu["options"].items():
        if rule["forward"] and condition not in ("replace", "all_witnesses"):
            continue
        missing = set(menu["tests"][condition]) - set(rule["witnesses"])
        failed = [[], [], []]
        for key in keys:
            item = menu["keys"][key]
            ref = menu["whole"] if item["group"] == "protect" else menu["parent"]
            if state == ref:
                continue
            a, b = item["transferred"] if bp is None else (bp, 10000)

            def counts(n, tag=menu["whole"], k=key):
                return menu["counts"]["rebuild" if rebuilt and n == tag else n][k]

            for i, (x, y) in enumerate(zip(counts(state), reversed(counts(ref)), strict=True)):
                if x * b > y * (a + b):
                    failed[i].append(key)
        verdict.append(dict(state=state, edits=rule["edits"], missing=sorted(missing), failed=failed))
    return verdict


def choices(outcome):
    result = {}
    for i, mode in enumerate(PERCENT):
        ok = {v["state"]: v["edits"] for v in outcome if not v["missing"] and not v["failed"][i]}
        n = min(ok.values(), default=None)
        winners = sorted(k for k in ok if ok[k] == n)
        result[mode] = dict(cost=n, ties=winners, feasible=sorted(ok))
    result["uniform"] = sorted(set(result["low"]["ties"]) & set(result["high"]["feasible"]))
    return result


def validate(menu, folder):
    """Check measured and interval choices, omissions, rebuilt endpoints and ties."""

    def match(row):
        return row.get("mode", "single") == menu["mode"]

    def value(n):
        return str(n) if n is not None else "none"

    def limit(t):
        return None if t == "service" else LEVELS[t]

    def check_set(c, size, ties, mask):
        verify(
            value(c["cost"]) == size and c["ties"] == ties.split() and c["feasible"] == mask.split(),
            f"decision mismatch at {menu['event']} {menu['mode']}, expected {c}",
        )

    records = set()
    for r in readfile(folder / "decisions.csv"):
        if not match(r) or r["method"] not in ("observed", "range"):
            continue
        result = choices(verdicts(menu, r["condition"], limit(r["tolerance"]), scope=r["scope"]))
        key = "median" if r["method"] == "observed" else "high"
        check_set(result[key], r["min_edits"], r["ties"], r["feasible"])
        token = r["scope"], r["condition"], r["tolerance"], key
        verify(token not in records, "duplicate decision")
        records.add(token)
    scopes = ["all"] + [k for k, v in menu["keys"].items() if v["group"] != "protect"]
    if menu["event"] == 162859:
        scopes.append("core")
    if any(k.get("primary") and k["group"] != "protect" for k in menu["keys"].values()):
        scopes.append("primary")
    levels = list(LEVELS) + (["service"] if menu["event"] != 165760 else [])
    verify(
        records == set(product(scopes, menu["tests"], levels, ["median", "high"])),
        "missing measured verdicts",
    )

    ranges = set()
    for r in readfile(folder / "stability.csv"):
        if not match(r):
            continue
        output = choices(
            verdicts(
                menu,
                r["condition"],
                limit(r["tolerance"]),
                omit=r["omitted"],
                rebuilt=r["variation"] == "rebuild",
            )
        )
        for k in PERCENT:
            check_set(output[k], r[k], r[k + "_ties"], r[k + "_states"])
        verify(output["uniform"] == r["always_optimal"].split(), "uniform choices")
        identifier = r["variation"], r["omitted"], r["condition"], r["tolerance"]
        verify(identifier not in ranges, "duplicate range")
        ranges.add(identifier)
    expected = set()
    for c, t in product(menu["tests"], levels):
        expected.add(("original", "", c, t))
        if "rebuild" in menu["counts"]:
            expected.add(("rebuild", "", c, t))
        active = [menu["keys"][k] for k in tasks(menu, c)]
        for name in {a["family"] for a in active}:
            if any(a["family"] != name and a["group"] != "protect" for a in active):
                expected.add(("omit", name, c, t))
    verify(ranges == expected, "stability coverage")
    return len(records), len(ranges)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--event", type=int, choices=tuple(SETS))
    p.add_argument("--mode", choices=("object", "link", "single"))
    p.add_argument("--condition", help="show counterexamples for this policy instead of auditing")
    p.add_argument("--scope", default="all", help="all or one target identifier")
    p.add_argument("--bp", type=int, default=20, help="tolerance in basis points, 20 for 0.2%%")
    p.add_argument("--service", action="store_true", help="use transferred cutoffs in quartets")
    p.add_argument(
        "--rebuilt", action="store_true", help="replace the whole-merge endpoint in quartets"
    )
    p.add_argument("--omit", default="", help="exclude every configuration of this benchmark")
    args = p.parse_args()
    if args.condition and not args.event:
        p.error("--condition requires --event")
    if not args.condition and (
        args.scope != "all" or args.bp != 20 or args.service or args.rebuilt or args.omit
    ):
        p.error("per-decision options require --condition")
    targets = [args.event] if args.event else list(SETS)
    total = 0
    for n in targets:
        for m in menus(args.root, n):
            if args.mode and m["mode"] != args.mode:
                continue
            total += 1
            if not args.condition:
                measured, ranges = validate(m, args.root / SETS[n][0] / "results")
                print(f"Verified #{n} ({m['mode']}), {measured} decisions and {ranges} range records")
                continue
            if args.condition not in m["tests"]:
                p.error(f"valid conditions for {n} are {list(m['tests'])}")
            if args.omit and args.omit not in {k["family"] for k in m["keys"].values()}:
                p.error("no such benchmark")
            if args.service and n == 165760:
                p.error("no service tolerance for selected probes")
            out = verdicts(
                m,
                args.condition,
                None if args.service else args.bp,
                scope=args.scope,
                omit=args.omit,
                rebuilt=args.rebuilt,
            )
            chosen = choices(out)
            print(f"#{n} {m['mode']}  {args.condition}  {args.scope}")
            for key in PERCENT:
                v = chosen[key]
                print(key, v["cost"] if v["ties"] else "infeasible", *v["ties"])
            print("optimal throughout", *(chosen["uniform"] or ["none"]))
            print("state | edits | missing witnesses | inputs above cap at medians")
            for r in sorted(out, key=lambda a: (a["edits"], a["state"])):
                print(
                    r["state"],
                    r["edits"],
                    " ".join(r["missing"]) or "-",
                    " ".join(r["failed"][1]) or "-",
                    sep=" | ",
                )
    if not total:
        p.error("no matching output mode")


if __name__ == "__main__":
    main()
