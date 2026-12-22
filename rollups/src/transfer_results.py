"""Do staged source edits travel from diagnostic probes to the selected service keys?"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

from decisions import GRID, cost
from records import ROOT, check
from repair_results import BASE as REPAIR
from repair_results import EXTRA, SPEC, TREES
from score import write
from transfer_inputs import BASE, CARGO, FACTORIAL, GROUPS, LABELS, LLVM, schedule, selected
from transport import command

FACT = FACTORIAL
STEPS = dict(zip(LABELS[1:], LABELS[:-1], strict=True))
MATCHES = dict(A=165458, B=164217, C=165569, D=165047)
MODES = ("median", "range")


def read(path):
    return json.loads(path.read_bytes())


def hex64(s):
    return bool(re.fullmatch("[0-9a-f]{64}", s))


def verify_build(label, build, original, extra):
    check(build["label"] == label and build["bytes"] > 0 and hex64(build["pack"]), "build")
    ref = read(ROOT / "factorial/observations/A-111.json")
    check(all(build[k] == ref[k] for k in ("compiler", "rustdoc")), "version mismatch")
    info = build["build"]
    if label in FACT:
        tree = TREES[FACT[label]]
        prior = read(ROOT / "factorial/observations" / (FACT[label] + ".json"))
        check(prior["source"]["tree"] == tree, "factorial tree")
        if label == "whole":
            check(prior["binaries"] == read(original / "whole.json")["binaries"], "W versions")
    else:
        tree = (SPEC if label == "both" else EXTRA)["builds"][label]["tree"]
        prior = read((original if label == "both" else extra) / (label + ".json"))
        check(prior["build"]["tree"] == tree, "repair tree")
    check(tree == build["tree"], "source identity")
    binary = build["binaries"]
    check(set(binary) == set(ref["binaries"]) and all(map(hex64, binary.values())), "digests")
    same = binary == prior["binaries"]
    if info["method"] == "shared":
        check(label not in FACT and same, "incorrect reused binary")
    else:
        check(
            info["method"] == "rebuilt" and info["started"] <= info["ended"] <= build["sealed"],
            "rebuild",
        )
    return dict(
        label=label,
        tree=tree,
        method=info["method"],
        pack=build["pack"],
        same_binaries=int(same),
        **{f"same_{k}": int(v == prior["binaries"][k]) for k, v in binary.items()},
        **binary,
    )


def sample_cost(label, cell, position, build, row, r, inputs, argv, tools):
    """Check a measured version and key against the build and other versions of that key."""
    check(r["label"] == label and r["cell"] == cell and r["position"] == position, "task")
    check(
        r["binaries"] == build["binaries"] and r["cargo"] == CARGO and r["llvm"] == LLVM,
        "tools",
    )
    tools.add(r["valgrind"])
    check(r["source"] == inputs[row["benchmark"]], "input")
    check(build["sealed"] <= r["started"] <= r["ended"], "snapshot time")
    check(
        all(r["started"] <= x["started"] <= x["finished"] <= r["ended"] for x in r["runs"]),
        "time",
    )
    check([x["repeat"] for x in r["runs"]] == [1, 2, 3], "order")
    h = command(r, row, True)
    check(argv.setdefault(cell, h) == h, f"command changed for {cell}")
    v = cost(r["runs"])
    return h, v


def acquire(builds, observed, original, extra, items, partial=False, labels=LABELS):
    inputs = read(BASE / "inputs.json")
    check(set(inputs) == {r["benchmark"] for r in items.values()}, "input roster")
    data, inventory, records, argv, tools = defaultdict(dict), [], [], {}, set()
    for label in labels:
        path = builds / (label + ".json")
        if partial and not path.exists():
            continue
        build = read(path)
        inventory.append(verify_build(label, build, original, extra))
        for position, cell in enumerate(schedule(label, items), 1):
            path = observed / f"{label}-{cell}.json"
            if partial and not path.exists():
                continue
            row, r = items[cell], read(path)
            h, v = sample_cost(label, cell, position, build, row, r, inputs, argv, tools)
            data[cell][label] = v
            records.append(
                dict(
                    label=label,
                    cell=cell,
                    position=position,
                    cpu=r["cpu"][0],
                    command=h,
                    **v._asdict(),
                    spread_bp=10000 * (v.high - v.low) / v.mid,
                )
            )
    check(len(tools) <= 1, "instrumentation")
    if not partial:
        check(len(records) == len(items) * len(labels), "coverage")
        check(
            {p.stem for p in observed.glob("*.json")}
            == {f"{label}-{cell}" for label in labels for cell in items},
            "unexpected observations",
        )
    return data, inventory, records


def increase(x, y):
    return 10000 * (x - y) / y


def exceeds(x, y, bp):
    """Strictly over the parent-relative cap, with no floating-point decisions."""
    return int(10000 * x > (10000 + bp) * y)


def at_least_saved(x, y, bp):
    """The decrease is inclusive, just as in the deletion comparison."""
    return int(10000 * x <= (10000 - bp) * y)


def evaluate(row, d, label, mode, cap):
    check(mode in MODES and label in STEPS, "decision context")
    p, w, a, step = (d[k] for k in ("parent", "whole", label, STEPS[label]))
    upper = mode == "range"
    y = p.low if upper else p.mid
    x = a.high if upper else a.mid
    # Re-use a count for a self-comparison, including at the extremes.
    whole = x if label == "whole" else (w.low if upper else w.mid)
    prev = step.low if upper else step.mid
    wp = w.high if upper else w.mid
    fail_w = exceeds(wp, y, cap)
    fail = exceeds(x, y, cap)
    rise = exceeds(x, whole, cap)
    definite = exceeds(w.low, p.high, cap)
    members = {int(q) for q in row["matches"].split()}
    return dict(
        cell=int(row["cell"]),
        group=row["group"],
        label=label,
        input=row["benchmark"],
        profile=row["profile"],
        scenario=row["scenario"],
        **{k: int(v in members) for k, v in MATCHES.items()},
        mode=mode,
        cap_bp=cap,
        archive_bp=increase(int(row["whole"]), int(row["parent"])),
        whole_parent_bp=increase(wp, y),
        parent_bp=increase(x, y),
        whole_bp=increase(x, whole),
        previous=STEPS[label],
        previous_bp=increase(x, prev),
        step_min_bp=increase(a.low, step.high),
        step_drop=at_least_saved(x, prev, cap),
        step_possible=at_least_saved(a.low, step.high, cap),
        miss_w=fail_w,
        passes=1 - fail,
        recovered=fail_w * (1 - fail),
        new_miss=(1 - fail_w) * fail,
        adverse=rise,
        over_previous=exceeds(x, prev, cap),
        definite_miss_w=definite,
        definite_recovery=definite * (1 - exceeds(a.high, p.low, cap)),
    )


def summarize(records, size, group="all"):
    check(bool(records) and len(records) <= size, "invalid group")
    first = records[0]
    totals = {
        k: sum(r[k] for r in records)
        for k in (
            "miss_w",
            "passes",
            "recovered",
            "new_miss",
            "adverse",
            "over_previous",
            "step_drop",
            "step_possible",
            "definite_miss_w",
            "definite_recovery",
        )
    }
    n = len(records)
    check(
        totals["passes"] == n - totals["miss_w"] + totals["recovered"] - totals["new_miss"],
        "accounting",
    )
    return dict(
        group=group,
        label=first["label"],
        mode=first["mode"],
        cap_bp=first["cap_bp"],
        selected=size,
        measured=n,
        **totals,
        all_pass=int(totals["passes"] == size) if n == size else None,
        median_parent_bp=median(t["parent_bp"] for t in records),
        worst_parent_bp=max(t["parent_bp"] for t in records),
        worst_whole_bp=max(t["whole_bp"] for t in records),
        step_median_bp=median(t["previous_bp"] for t in records),
        step_best_bp=min(t["previous_bp"] for t in records),
        step_worst_bp=max(t["previous_bp"] for t in records),
        step_favorable_bp=min(t["step_min_bp"] for t in records),
        step_fewer=sum(t["previous_bp"] < 0 for t in records),
        step_more=sum(t["previous_bp"] > 0 for t in records),
    )


def combined(items, data):
    """Post hoc. Compare the pair of local edits against the replacement alone."""
    for k, row in items.items():
        if not {"parent", "replacement", "joint"} <= data[k].keys():
            continue
        p, r, j = (data[k][name] for name in ("parent", "replacement", "joint"))
        for cap in GRID.values():
            for mode in MODES:
                ref, before, after = (
                    (p, r, j)
                    if mode == "range"
                    else ((a._replace(low=a.mid, high=a.mid)) for a in (p, r, j))
                )
                r_over = exceeds(before.low, ref.high, cap)
                r_pass = 1 - exceeds(before.high, ref.low, cap)
                j_over = exceeds(after.low, ref.high, cap)
                j_pass = 1 - exceeds(after.high, ref.low, cap)
                yield dict(
                    cell=k,
                    benchmark=row["benchmark"],
                    group=row["group"],
                    mode=mode,
                    cap_bp=cap,
                    change_bp=increase(j.mid, r.mid),
                    low_bp=increase(j.low, r.high),
                    high_bp=increase(j.high, r.low),
                    drop=at_least_saved(after.high, before.low, cap),
                    rise=int(10000 * after.low >= (10000 + cap) * before.high),
                    gained=r_over * j_pass,
                    lost=j_over * r_pass,
                    replacement_pass=r_pass,
                    joint_pass=j_pass,
                )


def tables(builds, observed, original, extra, partial=False):
    items = selected()
    data, inventory, records = acquire(builds, observed, original, extra, items, partial)
    panels, statistics = [], []
    for label in STEPS:
        for mode in MODES:
            for cap in GRID.values():
                batch = [
                    evaluate(item, data[k], label, mode, cap)
                    for k, item in items.items()
                    if {label, "whole", "parent", STEPS[label]} <= data[k].keys()
                ]
                panels.extend(batch)
                for g in ("all", *GROUPS, *MATCHES):
                    sample = [z for z in batch if g == "all" or z["group"] == g or z.get(g) == 1]
                    if sample:
                        size = sum(
                            g == "all"
                            or g == row["group"]
                            or str(MATCHES.get(g)) in row["matches"].split()
                            for row in items.values()
                        )
                        statistics.append(summarize(sample, size, g))
    return dict(
        compilers=inventory,
        counts=records,
        effects=panels,
        summary=statistics,
        combined=list(combined(items, data)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--builds", type=Path, default=BASE / "builds")
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--original", type=Path, default=REPAIR / "observations")
    p.add_argument("--extra", type=Path, default=REPAIR / "liveness/candidates")
    p.add_argument("--output", type=Path, default=BASE / "results")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    if a.partial and a.output.resolve() == (BASE / "results").resolve():
        p.error("Keep partial results separate")
    for name, rows in tables(a.builds, a.observed, a.original, a.extra, a.partial).items():
        if rows:
            write(a.output / (name + ".csv"), rows)
        print(name, len(rows))
