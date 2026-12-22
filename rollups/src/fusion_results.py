"""Audit the source backgrounds, ordered symbol check and profile effects separately."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from decisions import GRID
from factorial_results import X, witnesses
from fusion_cases import FIELDS, cases, digest
from local import abi_checks
from peek_results import extra_counts, inputs, syntax
from records import ROOT, check
from repair_results import BASE, EXTRA, SPEC, TREES, hashed, read_runs, review
from score import write
from transfer_results import exceeds, hex64, increase, read

HERE = BASE / "fusion"
LOCK = read(HERE / "inputs.json")
BACKS = {"fuse": "joint", "walk-w": "A-111", "walk-z": "Z-111"}
COMPARISON = {**BACKS, "checked": "joint"}


def verify_inputs():
    check(LOCK["bootstrap"] == hashed(ROOT / "factorial/boot.toml.in"), "bootstrap")
    check(set(LOCK["builds"]) == set(COMPARISON), "build roster")
    for label, old in COMPARISON.items():
        ref = LOCK["builds"][label]
        base = "R-111" if old == "joint" else old
        previous = EXTRA["builds"][old]["tree"] if old == "joint" else TREES[base]
        check(
            ref["before"] == old
            and ref["base"] == TREES[base]
            and ref["previous_tree"] == previous
            and hex64(ref["tree"]),
            "background",
        )
        files = ref["files"]
        names = ["compiler/rustc_codegen_ssa/src/" + n for n in ("back/linker.rs", "base.rs")]
        check(set(files) == set(names), "modified files")
        for path, fields in files.items():
            check(
                set(fields)
                == ({"original", "fuse", "check"} if label == "checked" else {"original", "fuse"}),
                "patch chain",
            )
            check(all(map(hex64, fields.values())), "digest format")
            check(
                {k: fields[k] for k in ("original", "fuse")} == LOCK["builds"]["fuse"]["files"][path],
                "different single-walk changes",
            )
    for key in ("fuse", "check"):
        check(LOCK["patches"][key] == hashed(HERE / (key + ".patch")), "patch digest")
    check(
        [dict(name=n, sha256=digest(content), args=a) for n, content, a in cases()] == LOCK["probes"],
        "test cases",
    )


def fixed_library(binaries):
    """Reconstruct the whole installation fingerprint with only the driver replaced."""
    files = read(HERE / "whole-files.json")
    basis = read(BASE / "observations/whole.json")["binaries"]
    [driver] = [
        key for key in files if key.startswith("lib/librustc_driver-") and key.endswith(".so")
    ]
    check(
        sum(x.startswith("lib/rustlib/") for x in files) == 53 and len(files) == 56,
        "library inventory",
    )
    for b in (basis, binaries):
        check(
            files["bin/rustc"] == b["rustc"] and files["bin/rustdoc"] == b["rustdoc"],
            "front-end tools",
        )
        changed = files | {driver: b["driver"]}
        sig = digest(json.dumps(changed, sort_keys=True, separators=(",", ":")).encode())
        check(sig == b["sysroot"], "files other than driver changed")
    check(files[driver] == basis["driver"], "wrong reference inventory")


def version(label, obj):
    check(
        obj["label"] == label and all(obj["build"][k] == v for k, v in LOCK["builds"][label].items()),
        "actual source",
    )
    info = obj["build"]
    fixed_library(obj["binaries"])
    check(info["started"] <= info["ended"] <= obj["started"] <= obj["ended"], "build order")
    check(info["jobs"] == len(set(info["cores"])) and obj["core"] not in info["cores"], "affinity")
    check(
        set(obj["binaries"]) == {"rustc", "driver", "rustdoc", "sysroot"}
        and all(map(hex64, obj["binaries"].values())),
        "binary hashes",
    )


def counter_check(row):
    check(row["lto"] in {"No", "ThinLocal", "Thin", "Fat"}, "unexpected LTO mode")
    check(
        row["crate"] in {"Executable", "StaticLib", "Rlib", "ProcMacro", "Dylib", "Cdylib", "Sdylib"},
        "crate type",
    )
    x, y, z, r, e, links, d = (row[k] for k in FIELDS)
    check(all(type(v) is int and v >= 0 for v in (x, y, z, r, e, links, d)), "unsigned counters")
    check(z == max(x, y) and r <= min(x, y, e, links) and d <= e, "symbol traversal")
    if row["crate"] in ("StaticLib", "Rlib") or row["lto"] in ("Thin", "Fat"):
        check(y == r == links == 0, "link list disabled")
    if row["crate"] == "ProcMacro":
        check(x == r == 0, "exports from raw names")


def matrix(obj):
    version("checked", obj)
    rows = []
    for test, case in zip(LOCK["probes"], obj["cases"], strict=True):
        check(all(case[k] == v for k, v in test.items()), "instrumented arguments")
        check(case["status"] == 0 and hex64(case["stderr"]), "instrumented process failed")
        family = case["name"]
        records = case["records"]
        if not records:
            check(family.endswith("_obj"), "no checker output")
            rows.append(dict(name=family, position=0, crate="", lto="", **dict.fromkeys(FIELDS, "")))
        else:
            for i, x in enumerate(records, 1):
                check(set(x) == {"crate", "lto", *FIELDS}, "traversal log")
                counter_check(x)
                rows.append(dict(name=family, position=i, **x))
    return rows


def versions(folder):
    basis = read(BASE / "observations/whole.json")
    ref = read(BASE / "liveness/candidates/joint.json")
    seen = {}
    review("joint", ref, basis)
    whole = read(ROOT / "factorial/observations/A-111.json")
    review("whole", basis, basis)
    check(basis["binaries"] == whole["binaries"], "whole pairing")
    base_costs, _ = read_runs("whole", basis, seen)
    linked = extra_counts("whole", basis["additional"], "link")
    values = {}
    reports = []
    for label, r in [("joint", ref), *((k, read(folder / (k + ".json"))) for k in BACKS)]:
        if label != "joint":
            version(label, r)
        check(all(r[k] == basis[k] for k in ("compiler", "valgrind", "emitted")), "tool or output")
        fixed_library(r["binaries"])
        check(
            all(r["ui"][k]["sha256"] == basis["ui"][k]["sha256"] for k in "BCD"), "diagnostic sources"
        )
        additional = r["additional"]
        check(additional["fixtures"] == whole["fixtures"], "ABI fixtures")
        check(
            r["started"] <= additional["started"] <= additional["ended"] <= r["ended"],
            "additional tests",
        )
        check(r["started"] >= r["build"]["ended"], "test before build")
        behavior = witnesses(r["ui"], abi_checks(label, additional["abi"]))
        points, _ = read_runs(label, r, seen, probes_only=True)
        links = extra_counts(label, additional, "link")
        metadata = extra_counts(label, additional, "metadata")
        check(set(metadata) == set(SPEC["libraries"]), "metadata tasks")
        check(all(points.values()) and all(links.values()), "missing probe costs")
        values[label] = dict(object=points, link=points | links)
        tests = list(syntax(label, additional["syntax"], ref["additional"]["syntax"]))
        diag = 0
        crashes = 0
        for a, b in zip(r["diagnostics"], ref["diagnostics"], strict=True):
            check((a["name"], a["sha256"]) == (b["name"], b["sha256"]), "UI names")
            diag += int(any(a[k] != b[k] for k in ("status", "stdout", "stderr")))
            crashes += a["crash"]
        reports.append(
            dict(
                label=label,
                tree=r["build"]["tree"],
                driver=r["binaries"]["driver"],
                **behavior,
                syntax=len(tests),
                syntax_diff_joint=sum(x["different"] for x in tests),
                diagnostic_tests=len(r["diagnostics"]),
                diagnostic_diff_joint=diag,
                diagnostic_crashes=crashes,
                metadata_compiles=sum(v is not None for v in metadata.values()),
            )
        )
    values["A-111"] = dict(object=base_costs, link=base_costs | linked)
    for label in ("parent-0", "Z-111"):
        values[label] = inputs(ROOT / "factorial", label)[0]
    fixed_library(read(ROOT / "factorial/observations/Z-111.json")["binaries"])
    return values, reports


def shifts(x, b):
    return increase(x.low, b.high), increase(x.mid, b.mid), increase(x.high, b.low)


def panels(data):
    for label, old in BACKS.items():
        for mode in ("link", "object"):
            for k in (*X, "path1"):
                a = data[label][mode][k]
                b = data[old][mode][k]
                p = data["parent-0"][mode][k]
                low, mid, high = shifts(a, p)
                left, step, right = shifts(a, b)
                yield dict(
                    label=label,
                    previous=old,
                    mode=mode,
                    input=k,
                    primary=int(k in X),
                    parent=p.mid,
                    before=b.mid,
                    low=a.low,
                    mid=a.mid,
                    high=a.high,
                    parent_bp=mid,
                    parent_min_bp=low,
                    parent_max_bp=high,
                    before_parent_bp=increase(b.mid, p.mid),
                    step_bp=step,
                    step_min_bp=left,
                    step_max_bp=right,
                    exceeds_20=exceeds(a.mid, p.mid, 20),
                    possible_20=exceeds(a.high, p.low, 20),
                )


def summary(data, reports):
    keep = {r["label"]: r["all_four"] for r in reports}
    for label, old in BACKS.items():
        for mode in ("link", "object"):
            for cap in GRID.values():
                for measure, i in (("median", 1), ("range", 2)):
                    p = data["parent-0"][mode]

                    def fails(name, mode=mode, i=i, p=p, cap=cap):
                        return [k for k in X if exceeds(data[name][mode][k][i], p[k][2 - i], cap)]

                    after = fails(label)
                    yield dict(
                        label=label,
                        mode=mode,
                        cap_bp=cap,
                        measure=measure,
                        before_fail=len(fails(old)),
                        after_fail=len(after),
                        failed=" ".join(after),
                        witnesses=keep[label],
                        satisfies=int(keep[label] and not after),
                    )


def extra_savings(data):
    """How much more work is saved when A is present? Positive means larger savings with A."""
    for mode in ("link", "object"):
        for k in (*X, "path1"):
            w, wf, z, zf = (data[n][mode][k] for n in ("A-111", "walk-w", "Z-111", "walk-z"))
            yield dict(
                mode=mode,
                input=k,
                with_a=w.mid - wf.mid,
                without_a=z.mid - zf.mid,
                difference=w.mid - wf.mid - z.mid + zf.mid,
                low=w.low - wf.high - z.high + zf.low,
                high=w.high - wf.low - z.low + zf.high,
            )


def results(folder):
    verify_inputs()
    measured, reports = versions(folder)
    matrix_data = read(folder / "checked.json")
    ordered = matrix(matrix_data)
    active = [r for r in ordered if r["position"]]
    drivers = [r["driver"] for r in reports] + [matrix_data["binaries"]["driver"]]
    check(len(set(drivers)) == len(drivers), "duplicate driver")
    return dict(
        fusion_matrix=ordered,
        fusion_coverage=[
            dict(
                condition="checked",
                invocations=len(matrix_data["cases"]),
                reached=len({r["name"] for r in active}),
                configurations=len(active),
                nonempty=sum(r["after"] > 0 for r in active),
                dual=sum(min(r["before_export"], r["before_link"]) > 0 for r in active),
                unequal_names=sum(r["different_names"] > 0 for r in active),
                reused=sum(r["shared"] > 0 for r in active),
            )
        ],
        fusion_versions=reports,
        fusion_probes=list(panels(measured)),
        fusion_score=list(summary(measured, reports)),
        fusion_interaction=list(extra_savings(measured)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profiles", type=Path, default=HERE / "profiles")
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    tables = results(a.profiles)
    for name, table in tables.items():
        write(a.output / (name + ".csv"), table)
    print(
        "Ordered lists compared in",
        sum(bool(x["position"]) for x in tables["fusion_matrix"]),
        "crate configurations",
    )
    print(
        Counter(
            (x["label"], x["exceeds_20"])
            for x in tables["fusion_probes"]
            if x["mode"] == "link" and x["primary"]
        )
    )
