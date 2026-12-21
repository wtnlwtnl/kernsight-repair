"""Recount the three toolchain exercises from the released per-process records."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

from records import ARCHIVE, ROOT, check, rows
from score import write

SOLVER = [
    ("bundle", "base", "bundle"),
    ("member", "base", "isolated"),
    ("revert", "before_revert", "revert"),
    ("rework", "before_restore", "restore"),
]
ABI = [
    ("bundle", "base", "bundle"),
    ("member", "base", "original"),
    ("revert", "before_revert", "revert"),
    ("trial", "revert", "trial"),
    ("replacement", "later_base", "later_member"),
    ("new_bundle", "later_base", "later_bundle"),
]


def variants(path):
    events = {int(e["event"]): e for e in rows(path / "events.csv")}
    members = {int(e["member"]): e for e in rows(path / "members.csv")}
    actions = {
        r["kind"]: r for r in rows(path / "comparisons.csv") if r["kind"] not in {"bundle", "member"}
    }
    solver = dict(
        base=events[162487]["base"],
        bundle=events[162487]["version"],
        isolated=members[161423]["version"],
        before_revert=actions["revert"]["base"],
        revert=actions["revert"]["version"],
        before_restore=actions["restore"]["base"],
        restore=actions["restore"]["version"],
    )
    panel = {
        "base": events[165760]["base"],
        "bundle": events[165760]["version"],
        **{str(n): m["version"] for n, m in members.items() if m["event"] == "165760"},
    }
    abi = dict(
        base=panel["base"],
        bundle=panel["bundle"],
        original=panel["165458"],
        before_revert=actions["abi_revert"]["base"],
        revert=actions["abi_revert"]["version"],
        trial=actions["abi_try"]["version"],
        later_base=events[166059]["base"],
        later_member=members[165881]["version"],
        later_bundle=events[166059]["version"],
    )
    check(abi["revert"] == actions["abi_try"]["base"], "trial was not made on the revert")
    return dict(case=solver, mechanism=panel, abi=abi)


def counts(records, kind, names):
    process = defaultdict(list)
    check([r["position"] for r in records] == list(range(1, len(records) + 1)), "run order")
    for r in records:
        process[r.get("input", r.get("crate"))].append(r)
    check(set(process) == set(names), "missing inputs")
    data = {}
    for key, runs in process.items():
        check(sorted(r[kind] for r in runs) == [1, 2, 3], "repetition IDs")
        check(all(r["started"] <= r["ended"] for r in runs), "process stamps")
        values = [r["instructions"] for r in runs if r["status"] == 0 and r["instructions"]]
        check(len(values) == 3 and min(values) > 0, "incomplete triplet, report before aggregating")
        data[key] = dict(
            low=min(values),
            median=median(values),
            high=max(values),
            range_bp=10000 * (max(values) - min(values)) / median(values),
        )
    return data


def contrasts(data, links):
    for label, a, b in links:
        for kind in sorted(data[a]):
            base = data[a][kind]
            now = data[b][kind]
            yield dict(
                transition=label,
                start=a,
                end=b,
                input=kind,
                start_median=base["median"],
                end_median=now["median"],
                change_bp=10000 * (now["median"] - base["median"]) / base["median"],
                min_bp=10000 * (now["low"] - base["high"]) / base["high"],
                max_bp=10000 * (now["high"] - base["low"]) / base["low"],
            )


def ranges(data):
    for label, d in data.items():
        for name in sorted(d):
            yield dict(variant=label, input=name, **d[name])


def functional(folder, versions):
    solver = {}
    ui = []
    scripts = {}
    crates = ["itoa", "ryu", "smallvec", "memchr", "arrayvec", "unicode-ident"]
    for name, sha in versions.items():
        data = [json.loads(line) for line in (folder / (name + ".jsonl")).read_text().splitlines()]
        meta = data[0]
        check(
            meta["label"] == name
            and ("commit-hash: " + sha) in meta["version"]
            and meta["seed"] == 162487,
            "functional toolchain",
        )
        profile = [r for r in data if r["kind"] == "profile"]
        solver[name] = counts(profile, "repetition", crates)
        tests = [r for r in data if r["kind"] == "ui"]
        check(len(data) == 27 and len(tests) == 8, "test count")
        fixed = {(t["test"], t["mode"]): t["expected"] for t in tests}
        check(len(fixed) == 8 and (not scripts or fixed == scripts), "test modes changed")
        scripts = fixed
        for t in tests:
            matches = [
                any(n in lines and msg in text for lines, text in t["observed"])
                for n, msg in t["expected"]
            ]
            same = (
                all(matches)
                and len(matches) == len(t["observed"])
                and t["status"] == int(bool(matches))
            )
            check(same == t["ok"] and matches == t["matched"], "diagnostic pattern")
            ui.append(
                dict(
                    variant=name,
                    test=t["test"],
                    mode=t["mode"],
                    status=t["status"],
                    expected=" ".join(str(v[0]) for v in t["expected"]),
                    reported=" ".join(str(x) for line, _ in t["observed"] for x in line),
                    matched=sum(matches),
                    conforms=int(same),
                )
            )
    return dict(case_cpu=list(contrasts(solver, SOLVER)), case_ui=ui, case_runs=list(ranges(solver)))


def documents(folder, versions):
    inputs = None
    for name, sha in versions.items():
        r = json.loads((folder / (name + ".json")).read_bytes())
        check(
            r["sha"] == sha and ("commit-hash: " + sha) in r["compiler"] and r["label"] == name,
            "wrong compiler snapshot",
        )
        for part in ["rustc", "rust-std"]:
            src = r["archives"][part]
            check(
                sha in src["url"] and len(src["sha256"]) == 64 and src["bytes"] > 0, "source record"
            )
        check(inputs is None or r["inputs"] == inputs, "changed input hash")
        inputs = r["inputs"]
        yield r


def mechanism(folder, versions):
    span = {}
    expected = hashlib.sha256((40237).to_bytes(4, "little") * 4096).hexdigest()
    for r in documents(folder, versions):
        check(
            sorted(x["depth"] for x in r["emitted"]) == [1, 4, 8]
            and all(x["bytes"] == 16384 and x["sha256"] == expected for x in r["emitted"]),
            "data witness",
        )
        span[r["label"]] = counts(
            r["observations"], "repeat", ["path1", "path4", "path8", "plain", "derive", "itoa"]
        )
    outcomes = []
    for contrast, lo, hi in [
        ("path8", "path1", "path8"),
        ("path4", "path1", "path4"),
        ("derive", "plain", "derive"),
        ("itoa", None, "itoa"),
    ]:

        def diff(name, column="median", hi=hi, lo=lo):
            lower = {"low": "high", "high": "low", "median": "median"}[column]
            return span[name][hi][column] - (span[name][lo][lower] if lo else 0)

        reference = diff("base")
        for variant in versions:
            member = variant.isdigit()
            score = diff(variant)
            rank = 1 + sum(v.isdigit() and diff(v) > score for v in versions)
            outcomes.append(
                dict(
                    contrast=contrast,
                    variant=variant,
                    base=reference,
                    difference=score,
                    net=score - reference,
                    relative_bp=10000 * (score - reference) / reference,
                    rank=rank if member else None,
                    min_net=diff(variant, "low") - diff("base", "high"),
                    max_net=diff(variant, "high") - diff("base", "low"),
                )
            )
    return dict(mechanism_effects=outcomes, mechanism_runs=list(ranges(span)))


# Additional explicit assertions use the windows-msvc and windows-gnu
# prefixes in win32-byte-count-suffix.rs at the archived revision.
# Each launch already saved its entire assembly label list.
OVERALIGNED = {"@overaligned_fastcall@8", "_overaligned_stdcall@8", "overaligned_vectorcall@@8"}


def target_check(assembly):
    if not assembly:
        return None
    keys = set(assembly["observed"])
    missing = sorted(OVERALIGNED - keys)
    return dict(checks=len(OVERALIGNED), matches=len(OVERALIGNED) - len(missing), missing=missing)


def abi_checks(label, results):
    check(
        {d["target"] for d in results} == {"i686-pc-windows-msvc", "i686-pc-windows-gnu"}, "targets"
    )
    checks = []
    check(len(results) == 2, "target coverage")
    for x in results:
        target = x["target"]
        tests = {"assembly": 49, "assembly_target": 3, "llvm_ir": 6, "coff": 6}
        if target.endswith("msvc"):
            tests["lto"] = 3
        for kind, n in tests.items():
            evidence = target_check(x.get("assembly")) if kind == "assembly_target" else x.get(kind)
            if evidence:
                check(
                    evidence["checks"] == n and evidence["matches"] + len(evidence["missing"]) == n,
                    "symbol checks",
                )
            checks.append(
                dict(
                    variant=label,
                    target=target,
                    test=kind,
                    expected=n,
                    supported=int(evidence is not None),
                    matched=evidence["matches"] if evidence else None,
                    missing=" ".join(evidence["missing"]) if evidence else None,
                )
            )
    return checks


def abi(folder, versions):
    fixed = {
        k: v["sha256"] for k, v in json.loads((folder.parent / "fixtures.json").read_bytes()).items()
    }
    fixed["minicore"] = hashlib.sha256((folder.parent / "portable.rs").read_bytes()).hexdigest()
    repeated = []

    data = {}
    checks = []
    profiles = []
    for r in documents(folder, versions):
        label = r["label"]
        data[label] = counts(r["runs"], "repeat", ["hello", "itoa", "exports"])
        baseline = abi_checks(label, r["abi"])
        checks.extend(baseline)
        extra = json.loads((folder.parent / "compatible" / (label + ".json")).read_bytes())
        check(
            extra["sha"] == r["sha"] and extra["label"] == label and extra["fixtures"] == fixed,
            "ABI fixture drift",
        )
        control = abi_checks(label, extra["abi"])
        for a, b in zip(baseline, control, strict=True):
            if a["supported"] and b["supported"]:
                check(a == b, "prelude-sensitive contrast")
        repeated.extend(control)
        for name, z in sorted(r["profiles"].items()):
            check(z["status"] == 0 and sum(z["counts"].values()) == z["events"], "profile count")
            profiles.append(
                dict(
                    variant=label,
                    input=name,
                    total=z["events"],
                    raw=z["counts"].get("fn_abi_of_instance_raw", 0),
                    no_deduced=z["counts"].get("fn_abi_of_instance_no_deduced_attrs", 0),
                )
            )
    return dict(
        abi_checks=checks,
        abi_compatible=repeated,
        abi_cpu=list(contrasts(data, ABI)),
        abi_queries=profiles,
        abi_runs=list(ranges(data)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    methods = {"case": functional, "mechanism": mechanism, "abi": abi}
    p.add_argument("--part", choices=list(methods))
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    table = variants(args.archive)
    for key, method in methods.items():
        if args.part and key != args.part:
            continue
        for leaf, items in method(ROOT / key / "observations", table[key]).items():
            write(args.output / (leaf + ".csv"), items)
            print(leaf, len(items))
