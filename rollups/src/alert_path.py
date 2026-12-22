"""Join the five views of one configuration without mixing service and local counts."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from decision_audit import behavior
from history import read_history, rounded
from records import ROOT, X86, Reader, check, rows
from workload_audit import DROP, PRS, read_values

BATCH, LEAD, REVERT = 165760, 165458, 165856
HORIZONS = (1, 3, 5, 10, 20)
PRE = 24
LIMIT = 1_000_000_000


def index(records):
    out = {}
    for r in records:
        n = int(r["cell"])
        check(n not in out, "multiple rows for a configuration")
        out[n] = r
    return out


def probes(root, include_inline):
    """Extract the four separate behavioral checks, bound to a measured toolchain."""
    f = "factorial/observations/"
    sources = {
        "parent": f + "parent-0.json",
        "whole": f + "A-111.json",
        "drop-a": f + "Z-111.json",
        "drop-b": f + "A-011.json",
        "drop-c": f + "A-101.json",
        "drop-d": f + "A-110.json",
        "replacement": f + "R-111.json",
        "both": "repair/observations/both.json",
        "joint": "repair/liveness/candidates/joint.json",
        "fuse": "repair/fusion/profiles/fuse.json",
    }
    if include_inline:
        sources["inline"] = "repair/sites/early/profiles/inline.json"
    binaries = {}
    tests = {}
    for tag, path in sources.items():
        rec = json.loads((root / path).read_bytes())
        binaries[tag] = rec["binaries"]
        if tag == "parent":
            continue
        if "additional" in rec:
            rec["abi"] = rec["additional"]["abi"]
        tests[tag] = dict(path=path, passed=behavior(rec))
    return binaries, tests


def local(root, k, first, include_inline, binaries):
    """Use archived triplicates. Additional inputs have fewer comparable edits."""
    groups = {
        "transfer" if first else "fusion": ["parent", "whole", "joint"],
    }
    if first:
        groups["transfer"].extend(["replacement", "both"])
        groups["removals"] = [DROP[a] for a in PRS]
    groups.setdefault("fusion", []).append("fuse")
    if include_inline:
        groups["sites/early"] = ["inline"]
    result = {}
    for folder, versions in groups.items():
        for v in versions:
            area = root / "repair" / folder
            raw = json.loads((area / "observations" / f"{v}-{k}.json").read_bytes())
            check(
                raw["binaries"] == binaries[v],
                f"behavior and measurement binaries differ for {v} on {k}",
            )
            result[v] = read_values(area, v, k)
    return result


def at_default(costs, tag):
    return int(costs[tag][1] * 10000 <= costs["parent"][1] * 10020)


def build(root=ROOT, *, include_inline=True):
    read = Reader(root / "archive")
    batches = {p: g for p, g in read.grouped() if p in (BATCH, REVERT)}
    parent, rev = (read.variants[v, v] for v in (BATCH, REVERT))
    where, traces = read_history(root / "history")
    pos, action = (where[v["version"]] for v in (parent, rev))
    check(
        where[parent["base"]] == pos - 1
        and where[rev["base"]] == action - 1
        and PRE <= pos < action < pos + max(HORIZONS),
        "revisions not aligned",
    )
    timeline = list(rows(root / "history/timeline.csv"))[pos - PRE : pos + max(HORIZONS)]
    batch = batches[BATCH]
    prs = sorted(read.members[BATCH])
    whole = batch[BATCH]
    keys = {k for k, v in whole.items() if v.hit() and read.cells[k]["target"] == X86}
    check(set(batch) == set(prs) | {BATCH} and len(prs) == 24, "missing PR")
    source = root / "repair"
    menu = index(rows(source / "transfer/menu.csv"))
    steps = index(
        r
        for r in rows(root / "results/segmentation_keys.csv")
        if int(r["event"]) == BATCH and r["kind"] == "flag"
    )
    later = index(r for r in rows(root / "results/actions.csv") if r["label"] == "abi_revert")
    linked = index(rows(source / "fusion/results/walk_cells.csv"))
    if include_inline:
        passes = index(rows(source / "sites/early/results/early_service.csv"))
        check(set(passes) == keys, "service scope")
    check(set(menu) == set(steps) == set(later) == keys and len(keys) == 158, "different alerts")
    check(
        {k for k in keys if whole[k].a <= LIMIT} == set(linked) and len(linked) == 58,
        "different budget",
    )
    binaries, tests = probes(root, include_inline)
    freq = Counter()
    items = []
    for k in sorted(keys):
        row, event, change = menu[k], whole[k], batches[REVERT][REVERT][k]
        key = read.cells[k]
        dims = (
            "benchmark",
            "profile",
            "scenario",
            "category",
            "target",
            "backend",
            "frontend_threads",
        )
        check(all(key[n] == row[n] for n in dims), "different configuration")
        check((event.a, event.b) == (int(row["parent"]), int(row["whole"])), "merge counts")
        check(all(batch[n][k].a == event.a for n in prs), "different parent")
        hits = [n for n in prs if batch[n][k].hit()]
        check(hits == sorted(map(int, row["matches"].split())), "different matches")
        freq.update(hits)
        history = traces[k][pos - PRE : pos + max(HORIZONS)]
        check(len(history) == len(timeline) == 44 and None not in history, "truncated graph")
        for v, j in ((event, PRE), (change, PRE + action - pos)):
            check(tuple(history[j - 1 : j + 1]) == (rounded(v.a), rounded(v.b)), "history mismatch")
        check(
            [int(later[k][name]) for name in ("action_base", "action_value", "action_sign")]
            == [change.a, change.b, int(change.hit()) - int(change.hit(sign=-1))],
            "revert mismatch",
        )
        fit = [steps[k]["post_" + str(n)] for n in HORIZONS] + [steps[k]["full"]]
        check(all(len(s) == 2 and set(s) <= set("0+-") for s in fit), "unknown fit")
        first = row["selected"] == "1"
        costs, scan = {}, None
        if k in linked:
            costs = local(root, k, first, include_inline, binaries)
            walk = linked[k]
            check(first == (walk["panel"] == "original"), "wrong origin")
            scan = [int(walk[name]) for name in ("after", "shared")]

            for tag, short in (("whole", "w"), ("joint", "j"), ("fuse", "f")):
                check(at_default(costs, tag) == int(walk[short + "_pass"]), "cost decision")
        if include_inline:
            check(int(passes[k]["local"]) == int(bool(costs)), "measurement status")
            for tag in ("whole", "drop-a", "drop-b", "joint", "fuse", "inline"):
                value = passes[k][tag.replace("-", "_") + "_pass"]
                check(
                    value == (str(at_default(costs, tag)) if tag in costs else ""), "source decision"
                )
        items.append(
            dict(
                cell=k,
                name=row["benchmark"],
                profile=row["profile"],
                scenario=row["scenario"],
                tier=row["category"],
                backend=row["backend"],
                threads=row["frontend_threads"],
                group=row["group"],
                parent=event.a,
                whole=event.b,
                hits=hits,
                members=[[n, batch[n][k].b, int(batch[n][k].relevant)] for n in prs],
                revert=[change.a, change.b, int(change.relevant)],
                history=history,
                fits=fit,
                original=first,
                measurements=costs,
                scan=scan,
            )
        )
    check(
        freq.most_common(1) == [(LEAD, 81)] and sum(bool(t["hits"]) for t in items) == 135,
        "alert counts",
    )
    check(sum(t["original"] for t in items) == 31, "first panel")
    return dict(
        at=PRE,
        revert=PRE + action - pos,
        windows=HORIZONS,
        commits=[r["sha"] for r in timeline],
        data=items,
        probes=tests,
    )


def render(records):
    text = Path(__file__).with_suffix(".html.in").read_text(encoding="utf-8")
    check(text.count("__STUDY__") == 1, "path template")
    content = json.dumps(records, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return text.replace("__STUDY__", content.replace("<", r"\u003c"))


if __name__ == "__main__":
    out = ROOT / "trace.html"
    out.write_text(render(build()), encoding="utf-8", newline="\n")
    print("Rendered 158 Rust alerts, 24 changes and 58 local comparisons in", out)
