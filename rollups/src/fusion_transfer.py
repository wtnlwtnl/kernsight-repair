"""Compare Fuse with Joint separately on the original 31 and the next 27 menu entries."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from decisions import GRID
from fusion_results import HERE, LOCK, shifts, verify_inputs, version
from records import check
from repair_results import BASE as REPAIR
from score import write
from transfer_inputs import BASE, extension, schedule, selected
from transfer_results import at_least_saved, exceeds, hex64, increase, read, sample_cost, verify_build

ROLES = ("parent", "whole", "joint", "fuse")
OUTCOMES = ("w_pass", "j_pass", "f_pass", "recovered", "lost", "saved", "added")


def linking(r):
    args = r["argv"]
    check(args.count("--crate-type") == 1, "unknown crate-type format")
    emit = [arg.split("=", 1)[1] for arg in args if arg.startswith("--emit=")]
    if r["tool"] == "rustdoc":
        return False
    check(r["tool"] == "rustc" and len(emit) == 1, "unknown output options")
    return args[args.index("--crate-type") + 1] == "bin" and "link" in emit[0].split(",")


def inclusive_rise(x, y, cap):
    return int(10000 * x >= (10000 + cap) * y)


def score(data, cap, mode):
    """Each bit is a claim that must hold for all allowed counts in 'range' mode."""
    check(mode in ("median", "range"), "aggregation")
    p, w, j, f = (data[label] for label in ROLES)
    lo, hi = (0, 2) if mode == "range" else (1, 1)

    def passes(q):
        return 1 - exceeds(q[hi], p[lo], cap)

    def fails(q):
        return exceeds(q[lo], p[hi], cap)

    return dict(
        w_pass=passes(w),
        j_pass=passes(j),
        f_pass=passes(f),
        recovered=fails(j) * passes(f),
        lost=passes(j) * fails(f),
        saved=at_least_saved(f[hi], j[lo], cap),
        added=inclusive_rise(f[lo], j[hi], cap),
    )


def seal(builds, profiles):
    verify_inputs()
    marker = read(builds / "fuse.json")
    result = read(profiles / "fuse.json")
    version("fuse", result)
    b = marker["build"]
    check(
        marker["label"] == "fuse"
        and b["method"] == "rebuilt"
        and b["started"] <= b["ended"] <= marker["sealed"]
        and marker["sealed"] <= result["started"],
        "snapshot timing",
    )
    check(
        marker["tree"] == b["tree"] == LOCK["builds"]["fuse"]["tree"]
        and marker["binaries"] == result["binaries"]
        and marker["compiler"] == result["compiler"],
        "different installed compiler",
    )
    check(hex64(marker["pack"]) and marker["bytes"] > 0, "package")
    return marker


def collect(
    observed,
    builds,
    profiles,
    partial=False,
    *,
    initial_observations=BASE / "observations",
    initial_builds=BASE / "builds",
):
    old = selected()
    new = extension()
    all_items = old | new
    root = initial_observations
    old_builds = initial_builds
    inputs = read(BASE / "inputs.json")
    data = defaultdict(dict)
    summaries = []
    argv, tools, links = {}, set(), {}
    computed = set()
    for label in ROLES:
        if label == "fuse":
            if partial and not (profiles / "fuse.json").exists():
                continue
            build = seal(builds, profiles)
            batches = [(observed, all_items)]
        else:
            build = read(old_builds / (label + ".json"))
            verify_build(label, build, REPAIR / "observations", REPAIR / "liveness/candidates")
            batches = [(root, old), (observed, new)]
        for folder, items in batches:
            for pos, cell in enumerate(schedule(label, items), 1):
                path = folder / f"{label}-{cell}.json"
                if partial and not path.exists():
                    continue
                if folder == observed:
                    computed.add(path.name)
                r = read(path)
                sha, costs = sample_cost(label, cell, pos, build, items[cell], r, inputs, argv, tools)
                data[cell][label] = costs
                target = linking(r)
                check(links.setdefault(cell, target) == target, "different output type")
                summaries.append(
                    dict(
                        panel="original" if cell in old else "additional",
                        cell=cell,
                        label=label,
                        position=pos,
                        command=sha,
                        link_bin=int(target),
                        fresh=int(folder == observed),
                        cpu=r["cpu"][0],
                        **costs._asdict(),
                    )
                )
    check(len(tools) == 1, "instruments")
    if not partial:
        check(
            len(computed) == 139 and computed == {p.name for p in observed.glob("*.json")}, "coverage"
        )
        check(
            set(data) == set(all_items) and all(set(v) == set(ROLES) for v in data.values()), "rows"
        )
    return data, summaries, links


def cells(data, links):
    for name, items in (("original", selected()), ("additional", extension())):
        for cell, row in sorted(items.items()):
            if set(data.get(cell, {})) != set(ROLES):
                continue
            d = data[cell]
            p, w, j, f = (d[r] for r in ROLES)
            low, step, high = shifts(f, j)
            for mode in ("median", "range"):
                for cap in GRID.values():
                    yield dict(
                        panel=name,
                        cell=cell,
                        benchmark=row["benchmark"],
                        profile=row["profile"],
                        scenario=row["scenario"],
                        group=row["group"],
                        link_bin=int(links[cell]),
                        mode=mode,
                        cap_bp=cap,
                        whole_bp=increase(w.mid, p.mid),
                        joint_bp=increase(j.mid, p.mid),
                        fuse_bp=increase(f.mid, p.mid),
                        step_bp=step,
                        step_min_bp=low,
                        step_max_bp=high,
                        **score(d, cap, mode),
                    )


def totals(rows):
    groups = defaultdict(list)
    for x in rows:
        for split in ("all", "link_bin" if x["link_bin"] else "other"):
            groups[x["panel"], split, x["mode"], x["cap_bp"]].append(x)
    for (name, split, mode, cap), g in sorted(groups.items()):
        yield dict(
            panel=name,
            split=split,
            mode=mode,
            cap_bp=cap,
            n=len(g),
            families=len({q["benchmark"] for q in g}),
            **{k: sum(q[k] for q in g) for k in OUTCOMES},
        )


def tables(observed, builds, profiles, partial=False, **archives):
    data, counts, links = collect(observed, builds, profiles, partial, **archives)
    rows = list(cells(data, links))
    return dict(fusion_counts=counts, fusion_cells=rows, fusion_strata=list(totals(rows)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("observations", "builds", "profiles"):
        p.add_argument("--" + k, type=Path, default=HERE / k)
    p.add_argument("--initial-observations", type=Path, default=BASE / "observations")
    p.add_argument("--initial-builds", type=Path, default=BASE / "builds")
    p.add_argument("--partial", action="store_true")
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    if a.partial:
        check(
            a.output.resolve() != (HERE / "results").resolve(),
            "use external path for interim results",
        )
    output = tables(
        a.observations,
        a.builds,
        a.profiles,
        a.partial,
        initial_observations=a.initial_observations,
        initial_builds=a.initial_builds,
    )
    for label, group in output.items():
        print(label, len(group))
        if group:
            write(a.output / (label + ".csv"), group)
    for r in output["fusion_strata"]:
        if r["mode"] == "median" and r["cap_bp"] == 20:
            print(r)
