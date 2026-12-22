"""Audit the #165760 field-site experiment including the earlier deletion controls."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from decisions import GRID
from factorial_results import X, witnesses
from fusion_cases import digest
from fusion_results import HERE as FUSION
from fusion_results import LOCK, fixed_library, shifts
from fusion_transfer import collect, inclusive_rise, linking
from fusion_ui import compare_pair, summarize
from local import abi_checks
from peek_results import extra_counts, inputs, syntax
from records import ROOT, check, rows
from repair_results import BASE, SPEC, hashed, read_runs
from score import write
from transfer_inputs import BASE as PANEL
from transfer_inputs import LIMIT, extension, schedule, selected
from transfer_results import (
    MODES,
    at_least_saved,
    exceeds,
    hex64,
    increase,
    read,
    sample_cost,
    verify_build,
)

HERE = BASE / "sites/early"
DELETIONS = BASE / "removals"


def lineage():
    old = read(FUSION / "from-165760.json")
    record = read(HERE / "inputs.json")
    check(
        record["label"] == "inline"
        and record["before"] == "fuse"
        and record["predecessor"] == old["patch"] == hashed(FUSION / "from-165760.patch")
        and record["previous_tree"] == old["trees"]["fuse"] == LOCK["builds"]["fuse"]["tree"]
        and record["base"] == old["trees"]["whole"]
        and hex64(record["tree"])
        and record["files"] == 5611,
        "version lineage",
    )
    names = {"compiler/rustc_passes/src/dead.rs", "compiler/rustc_middle/src/middle/dead_code.rs"}
    check(set(record["edited"]) == set(record["inputs"]) == names, "edited sources")
    expected = old["files"]
    for source, role in [("original", "whole"), ("fuse", "fuse")]:
        data = record[source]
        check(
            data.keys() == (names | expected.keys()) and all(map(hex64, data.values())), "source set"
        )
        check(all(data[k] == v[role] for k, v in expected.items()), "wrong predecessor")
    check(
        record["fuse"] == (record["original"] | {k: v["fuse"] for k, v in expected.items()})
        and all(record["fuse"][k] == v for k, v in record["inputs"].items())
        and record["result"] == (record["fuse"] | record["edited"])
        and all(map(hex64, record["result"].values())),
        "unexpected change",
    )
    for stem, source in [("fuse", "fuse"), ("165760", "original")]:
        name = "from-" + stem + ".patch"
        check(hashed(HERE / name) == record["patches"][name], "patch digest")
        patch = (HERE / name).read_text()
        changes = sorted(k for k, v in record["result"].items() if v != record[source][k])
        for prefix in (r"^--- a/", r"^\+\+\+ b/"):
            check(re.findall(prefix + r"(.+)$", patch, re.M) == changes, "patch paths")
    return record


def field_installation(control, variant):
    """Recreate all 56 file hashes, permitting only the driver and rustdoc to change.

    Fuse changed driver code alone. The public type in rustc_middle also changes
    code linked into rustdoc here. The Rust launcher and 53 library files must
    retain their original hashes. A changed control still fails fixed_library.
    """
    fixed_library(control)
    files = read(FUSION / "whole-files.json")
    [driver] = [
        key for key in files if key.startswith("lib/librustc_driver-") and key.endswith(".so")
    ]
    check(set(variant) == set(control) == {"rustc", "driver", "rustdoc", "sysroot"}, "inventory keys")
    check(files["bin/rustc"] == variant["rustc"], "rustc launcher")
    files[driver] = variant["driver"]
    files["bin/rustdoc"] = variant["rustdoc"]
    check(
        digest(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())
        == variant["sysroot"],
        "unaccounted file in field-site installation",
    )
    return files


def builds(folder):
    record = lineage()
    control = read(FUSION / "builds/fuse.json")
    repeat = read(folder / "builds/fuse.json")
    update = read(folder / "builds/inline.json")
    for obj, label, ref in ((repeat, "fuse", LOCK["builds"]["fuse"]), (update, "inline", record)):
        info = obj["build"]
        check(
            obj["label"] == label
            and all(info[k] == v for k, v in ref.items())
            and info["method"] == "rebuilt"
            and info["tree"] == obj["tree"]
            and info["jobs"] == len(set(info["cores"]))
            and info["started"] < info["ended"] <= obj["sealed"]
            and obj["bytes"] > 0
            and hex64(obj["pack"]),
            "build",
        )
        check(all(obj[k] == control[k] for k in ("compiler", "rustdoc")), "version")
        check(all(map(hex64, obj["binaries"].values())), "installation digests")
    field_installation(repeat["binaries"], update["binaries"])
    check(repeat["sealed"] <= update["build"]["started"], "control order")
    check(repeat["binaries"] == control["binaries"], "rebuild mismatch, remeasure the control")
    check(update["binaries"]["driver"] != repeat["binaries"]["driver"], "unchanged driver")
    return control, update


def effects(p, w, f, i, cap, mode):
    """Never count an uncertain crossing as a recovery, loss or unambiguous pass."""
    check(mode in MODES and cap >= 0, "criterion")
    lo, hi = (1, 1) if mode == "median" else (0, 2)

    def pair(a):
        return 1 - exceeds(a[hi], p[lo], cap), exceeds(a[lo], p[hi], cap)

    wp, wf = pair(w)
    fp, ff = pair(f)
    ip, ii = pair(i)
    return dict(
        whole_pass=wp,
        whole_fail=wf,
        fuse_pass=fp,
        fuse_fail=ff,
        inline_pass=ip,
        inline_fail=ii,
        uncertain=1 - ip - ii,
        regained=ff * ip,
        lost=fp * ii,
        saved=at_least_saved(i[hi], f[lo], cap),
        added=inclusive_rise(i[lo], f[hi], cap),
    )


def probe_counts(folder, update):
    parent = inputs(ROOT / "factorial", "parent-0")[0]
    previous = read(FUSION / "profiles/fuse.json")
    later = read(folder / "profiles/inline.json")
    check(
        later["label"] == "inline"
        and later["build"] == update["build"]
        and later["binaries"] == update["binaries"]
        and all(later[k] == previous[k] for k in ("compiler", "valgrind", "emitted"))
        and all(later["ui"][k]["sha256"] == previous["ui"][k]["sha256"] for k in "BCD"),
        "probe installation or fixtures",
    )
    a, b = previous["additional"], later["additional"]
    check(
        update["sealed"] <= later["started"] <= b["started"] <= b["ended"] <= later["ended"]
        and b["fixtures"] == a["fixtures"],
        "ABI checks",
    )
    behavior = witnesses(later["ui"], abi_checks("inline", b["abi"]))
    syntax_tests = list(syntax("inline", b["syntax"], a["syntax"]))
    diag = []
    for x, y in zip(previous["diagnostics"], later["diagnostics"], strict=True):
        check((x["name"], x["sha256"]) == (y["name"], y["sha256"]), "diagnostic input")
        diag.append(
            dict(
                name=x["name"],
                changed=int(any(x[k] != y[k] for k in ("status", "stdout", "stderr"))),
                crash=int(y["crash"]),
            )
        )
    meta = extra_counts("inline", b, "metadata")
    check(set(meta) == set(SPEC["libraries"]), "metadata examples")
    versions = dict(
        **behavior,
        repeated_fuse=1,
        changed_doc=int(later["binaries"]["rustdoc"] != previous["binaries"]["rustdoc"]),
        diagnostic_inputs=len(diag),
        diagnostic_changes=sum(r["changed"] for r in diag),
        crashes=sum(r["crash"] for r in diag),
        syntax=len(syntax_tests),
        syntax_changes=sum(r["different"] for r in syntax_tests),
        metadata=sum(v is not None for v in meta.values()),
    )
    values, seen = {}, {}
    for label, obj in (("fuse", previous), ("inline", later)):
        data, _ = read_runs(label, obj, seen, probes_only=True)
        links = extra_counts(label, obj["additional"], "link")
        check(all(data.values()) and all(links.values()), "probe failure")
        values[label] = {"link": data | links, "object": data}
    probes = []
    for mode, keys in (("link", X), ("object", X[:2])):
        for key in keys:
            p, f, i = (panel[mode][key] for panel in (parent, values["fuse"], values["inline"]))
            probes.append(
                dict(
                    mode=mode,
                    input=key,
                    parent=p.mid,
                    fuse=f.mid,
                    **i._asdict(),
                    parent_bp=increase(i.mid, p.mid),
                    step_bp=increase(i.mid, f.mid),
                    pass_20=1 - exceeds(i.mid, p.mid, 20),
                    range_20=1 - exceeds(i.high, p.low, 20),
                )
            )
    return [versions], probes, diag


def archived():
    old, counts, links = collect(FUSION / "observations", FUSION / "builds", FUSION / "profiles")
    argv = {r["cell"]: r["command"] for r in counts}
    items = selected()
    tools = {read(FUSION / "profiles/fuse.json")["valgrind"]}
    sources = read(PANEL / "inputs.json")
    for label in ("drop-a", "drop-b"):
        information = read(DELETIONS / "builds" / (label + ".json"))
        verify_build(label, information, BASE / "observations", BASE / "liveness/candidates")
        for pos, k in enumerate(schedule(label, items), 1):
            raw = read(DELETIONS / "observations" / f"{label}-{k}.json")
            _, old[k][label] = sample_cost(
                label, k, pos, information, items[k], raw, sources, argv, tools
            )
    check(len(tools) == 1, "measurement tool")
    return old, argv, links, tools, sources


def extend(folder, update):
    old, argv, links, tools, sources = archived()
    items = selected() | extension()
    check(
        {p.name for p in (folder / "observations").glob("*.json")}
        == {f"inline-{n}.json" for n in items},
        "coverage",
    )
    counts = []
    for pos, k in enumerate(schedule("inline", items), 1):
        observed = read(folder / "observations" / f"inline-{k}.json")
        command, addition = sample_cost(
            "inline", k, pos, update, items[k], observed, sources, argv, tools
        )
        check(linking(observed) == links[k] and len(tools) == 1, "tool or output changed")
        want = "rustdoc" if items[k]["profile"] in ("doc", "doc-json") else "rustc"
        check(observed["tool"] == want, "unexpected compiler by profile")
        old[k]["inline"] = addition
        counts.append(dict(cell=k, position=pos, command=command, **addition._asdict()))
    return counts, old


def decisions(data):
    items = selected() | extension()
    for k in sorted(items):
        row = items[k]
        costs = data[k]
        p, w, f, i = (costs[t] for t in ("parent", "whole", "fuse", "inline"))
        low, mid, high = shifts(i, f)
        for cap in GRID.values():
            for mode in MODES:
                yield dict(
                    cell=k,
                    group=row["group"],
                    benchmark=row["benchmark"],
                    profile=row["profile"],
                    scenario=row["scenario"],
                    cap_bp=cap,
                    mode=mode,
                    whole_bp=increase(w.mid, p.mid),
                    fuse_bp=increase(f.mid, p.mid),
                    inline_bp=increase(i.mid, p.mid),
                    step_min_bp=low,
                    step_bp=mid,
                    step_max_bp=high,
                    **effects(p, w, f, i, cap, mode),
                )


def coverage(data):
    """Keep the original denominators visible, including service keys with no source measurement."""
    menu = list(rows(PANEL / "menu.csv"))
    check(len(menu) == len(set(int(r["cell"]) for r in menu)) == 158, "service keys")
    for r in menu:
        k = int(r["cell"])
        measured = int(r["parent"]) <= LIMIT
        check(measured == (k in data), "budget selection")
        fields = {}
        for label in ("whole", "drop-a", "drop-b", "joint", "fuse", "inline"):
            value = ""
            if measured and label in data[k]:
                value = 1 - exceeds(data[k][label].mid, data[k]["parent"].mid, 20)
            fields[label.replace("-", "_") + "_pass"] = value
        yield dict(
            cell=k,
            benchmark=r["benchmark"],
            profile=r["profile"],
            scenario=r["scenario"],
            group=r["group"],
            matches=r["matches"],
            local=int(measured),
            **fields,
        )


def workload_groups(data):
    """Use a fixed service denominator for each type of match, including unmeasured keys."""
    groups = ("leader", "overlap", "additional", "unmatched")
    labels = ("whole", "joint", "fuse", "inline")
    menu = list(coverage(data))
    for row in menu:
        hits = set(row["matches"].split())
        leader = "165458" in hits
        other = bool(hits - {"165458"})
        expected = (
            ("overlap" if other else "leader") if leader else ("additional" if other else "unmatched")
        )
        check(row["group"] == expected, "group inconsistent with matches")
    for mode in MODES:
        # A pass across runs requires the highest candidate count and
        # the lowest parent count to meet the bound, including equality.
        lo, hi = (1, 1) if mode == "median" else (0, 2)
        for group in (*groups, "all"):
            matches = [r for r in menu if group == "all" or group == r["group"]]
            selected = [data[r["cell"]] for r in matches if r["local"]]
            check(
                all(set(labels) <= cell.keys() for cell in selected), "missing version on tested key"
            )
            yield dict(
                group=group,
                mode=mode,
                flagged=len(matches),
                tested=len(selected),
                **{
                    label: sum(
                        1 - exceeds(cell[label][hi], cell["parent"][lo], 20) for cell in selected
                    )
                    for label in labels
                },
            )


def aggregate(batch):
    for cap in GRID.values():
        for mode in MODES:
            subset = [d for d in batch if d["mode"] == mode and d["cap_bp"] == cap]
            groups = dict(
                all=subset,
                rustdoc=[d for d in subset if d["profile"] in ("doc", "doc-json")],
                rustc=[d for d in subset if d["profile"] not in ("doc", "doc-json")],
                missed_by_leader=[d for d in subset if d["group"] == "additional"],
                local_misses=[d for d in subset if d["group"] == "additional" and d["whole_fail"]],
                tuple=[d for d in subset if d["benchmark"] == "issue-58319"],
                warnings=[d for d in subset if d["benchmark"] == "unused-warnings"],
                others=[
                    d for d in subset if d["benchmark"] not in {"issue-58319", "unused-warnings"}
                ],
            )
            for group, records in groups.items():
                totals = {
                    k: sum(r[k] for r in records)
                    for k in (
                        "whole_pass",
                        "whole_fail",
                        "fuse_pass",
                        "fuse_fail",
                        "inline_pass",
                        "inline_fail",
                        "uncertain",
                        "regained",
                        "lost",
                        "saved",
                        "added",
                    )
                }
                yield dict(cap_bp=cap, mode=mode, group=group, cells=len(records), **totals)


def report(folder):
    control, update = builds(folder)
    pairs = compare_pair(control, update, folder / "ui", FUSION / "ui")
    versions, probes, diag = probe_counts(folder, update)
    counts, old = extend(folder, update)
    effects_table = list(decisions(old))
    return dict(
        status=versions,
        probes=probes,
        diagnostics=diag,
        counts=counts,
        service=list(coverage(old)),
        groups=list(workload_groups(old)),
        effects=effects_table,
        summary=list(aggregate(effects_table)),
        ui=pairs,
        ui_summary=list(summarize(pairs, ("fuse", "inline"))),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measured", type=Path, default=HERE)
    parser.add_argument("--output", type=Path, default=HERE / "results")
    args = parser.parse_args()
    tables = report(args.measured)
    for key, records in tables.items():
        write(args.output / f"early_{key}.csv", records)
    print(tables["status"])
    print(*[r for r in tables["summary"] if r["cap_bp"] == 20 and r["mode"] == "median"], sep="\n")
