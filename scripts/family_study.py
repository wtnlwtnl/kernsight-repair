"""Simultaneous versus split tests. The two-sided search budget is per trigger."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import brotli_review as br
import grade_study as gs
import numpy as np
import pandas as pd
import pilot_study as ps

from kernsight import grades, pilot
from kernsight import simultaneous as sm

SOURCES = ("mixed", "pipelines", "brotli")
TYPES = {True: "simultaneous", False: "uncorrected"}
ALIASES = {"levels": "nested", "joint": "joint", "pass": "pass"}


def choose(batches, target, rank, enabled, native):
    """No access to reference outcomes, guards, or direction labels."""
    all_rows = [row for batch in batches for row in batch]
    if native:
        decisions = {
            k: br.shadow(all_rows, target, v) if enabled else br.Action()
            for k, v in ALIASES.items()
        }
    else:
        prior = gs.propose(batches, target, rank, enabled)
        decisions = {}
        for rule in ALIASES:
            pick = prior["sized-" + rule]
            criterion = 1 if rule == "pass" else 2
            decisions[rule] = br.Action(
                pick.mask,
                pick.mask if pick.claim >= criterion else 0,
                0,
                pick.executions,
                pick.full_cost,
                int(pick.claim),
            )
    choices = {}
    for mode, reference in decisions.items():
        choices[f"split-{mode}"] = reference
        for correct, name in TYPES.items():
            plan = sm.design(len(rank), correct)
            answer = (
                sm.decide(all_rows[: plan.n], target, rank, mode, correct)
                if enabled
                else sm.Pick(0, grades.Level.NONE, 0)
            )
            choices[f"{name}-{mode}"] = br.Action(
                answer.mask, answer.mask, 0, answer.executions, answer.executions, int(answer.claim)
            )
    return choices


def units(doc, spec, source):
    if source == "mixed":
        trace, (first, second, audit, held) = ps.mixed.inspect_record(doc, spec)
        alarm = ps.detect(trace, monitor_components=True)
        enabled = alarm is not None and alarm.index >= spec["change"]
        rank = alarm.order["projection"] if enabled else (0, 1, 2)
        warm = np.median([np.asarray(x.durations) / x.calls for x in trace[: ps.WARM]], axis=0)
        limits = tuple((1.5 * warm * spec["counts"]).tolist())
        for local in (True, False):
            target = ps.mi.Target(limits, rank[:2], local=local)
            yield (
                "local" if local else "job",
                spec["kind"],
                list(spec["keys"]),
                enabled,
                rank,
                target,
                [[ps.block(z) for z in batch] for batch in (first, second, audit)],
                [ps.block(z) for z in held],
                None,
            )
    else:
        trace, (first, audit, held), guard = ps.linked.decode(doc, spec)
        _, enabled, target = ps.linked.setup(spec, trace)
        yield (
            "local" if target.local else "job",
            "changed" if spec["rep"] < 4 else "control",
            [spec["family"]],
            enabled,
            (0, 1),
            target,
            [[ps.block(z) for z in first], [], [ps.block(z) for z in audit]],
            [ps.block(z) for z in held],
            guard,
        )


def each(root, source):
    folder = root / source
    if source == "brotli":
        for doc, spec, (enabled, limit, _, trial, held, panel) in br.nt.stream(folder):
            yield (
                spec["index"],
                (
                    "joint",
                    "control" if spec["sham"] else "changed",
                    [str(spec["interval"])],
                    enabled,
                    br.nt.RANK,
                    br.resources.EncodingTarget(limit),
                    [trial],
                    held,
                    {m: all(row.valid[m] for row in panel) for m in br.nt.ORDER},
                ),
            )
        return
    design = ps.mixed if source == "mixed" else ps.linked
    with gzip.open(folder / (source + ".jsonl.gz"), "rt") as f:
        for spec, line in zip(design.schedule(), f, strict=True):
            for unit in units(json.loads(line), spec, source):
                yield spec["index"], unit


def rows(root, source):
    for index, (contract, kind, omits, enabled, rank, target, batches, held, guard) in each(
        root, source
    ):
        actions = choose(batches, target, rank, enabled, source == "brotli")
        if (
            len(held) != 20
            or len({z.token for z in held}) != 20
            or {z.token for z in held} & {x.token for b in batches for x in b}
        ):
            raise ValueError("Overlapping measurement sets")
        stats = {}
        for m in (0, *pilot.family(rank)):
            flags = [z.valid[m] for z in held]
            valid = all(flags) and (guard is None or guard[m])
            successes = sum(
                ok and target.timely(z.elapsed[0], z.elapsed[m])
                for ok, z in zip(flags, held, strict=True)
            )
            stats[m] = (valid, valid and successes > 10)
        for label, a in actions.items():
            m = a.confirmed
            veto = bool(m and guard is not None and not guard[m])
            if veto:
                m = 0
            valid, met = stats[m]
            extra = bool(met and any(stats[u][1] for u in pilot.subsets(m) if m != u))
            if a.executions > a.full or a.full > 80:
                raise ValueError("Incorrect cost bound")
            yield {
                "index": index,
                "contract": contract,
                "kind": kind,
                "omit": tuple(omits),
                "method": label,
                "primary": kind in (*ps.PRIMARY, "changed"),
                "trigger": enabled,
                "nominated": a.nominee,
                "kept_arm": m,
                "veto": veto,
                "kept": bool(m),
                "minimal": bool(met and not extra),
                "overreach": extra,
                "late": bool(m and valid and not met),
                "invalid": bool(m and not valid),
                "executions": a.executions,
                "plan": a.full,
            }


def summary(frame):
    fields = (
        "trigger",
        "kept",
        "veto",
        "minimal",
        "overreach",
        "late",
        "invalid",
        "executions",
        "plan",
    )
    data = {}
    for key, g in frame.groupby("method"):
        counts = {k: int(g[k].sum()) for k in fields}
        counts["n"] = len(g)
        if counts["kept"] != sum(counts[k] for k in ("minimal", "overreach", "late", "invalid")):
            raise ValueError("Incomplete assessment")
        data[key] = counts
    return data


def matched(frame):
    out = {}
    for name in TYPES.values():
        for mode in ALIASES:
            right = name + "-" + mode
            left = "split-" + mode
            a = frame[frame.method == left].sort_values("index")
            b = frame[frame.method == right].sort_values("index")
            if not np.array_equal(a["index"], b["index"]) or a["index"].duplicated().any():
                raise ValueError("Unpaired data")
            data = {}
            for metric in ("minimal", "kept", "overreach", "late", "invalid", "veto"):
                u = a[metric].to_numpy(bool)
                v = b[metric].to_numpy(bool)
                data[metric] = [int(m.sum()) for m in (u & v, u & ~v, ~u & v, ~u & ~v)]
            pa = a.nominated.to_numpy()
            pb = b.kept_arm.to_numpy()
            unique = b.minimal.to_numpy() & ~a.minimal.to_numpy()
            data.update(
                unique_without_nominee=int((unique & (pa == 0)).sum()),
                unique_despite_other=int((unique & (pa != 0) & (pa != pb)).sum()),
                unique_with_same=int((unique & (pa == pb)).sum()),
            )
            if sum(data[k] for k in data if k.startswith("unique_")) != data["minimal"][2]:
                raise ValueError("Incorrect pilot comparison")
            out[right] = data
    return out


def recover(frame, contract, previous, source):
    for label, group in frame.groupby("kind"):
        observed = summary(group)
        for mode, alias in ALIASES.items():
            old = (
                previous["changes" if label == "changed" else "shams"]["arms"][alias]
                if source == "brotli"
                else previous[contract]["kinds"][label]["sized-" + mode]
            )
            new = observed["split-" + mode]
            mapping = (
                {"overreach": "excess", "veto": "edge_veto", "plan": "planned"}
                if source == "brotli"
                else {"plan": "full_cost"}
            )
            for field in (
                "n",
                "kept",
                "minimal",
                "overreach",
                "invalid",
                "executions",
                "plan",
                "veto",
            ):
                if old[mapping.get(field, field)] != new[field]:
                    raise ValueError(f"Different {contract} {label} {alias} {field}")
            late = old["late"] + old.get("size_lost", 0)
            if late != new["late"]:
                raise ValueError("Wrong timing and size counts")


def rebuild(root, source):
    prior = json.loads(
        (root / source / ("review.json" if source == "brotli" else "grades.json")).read_text()
    )
    table = pd.DataFrame(rows(root, source))
    if table.duplicated(["index", "contract", "method"]).any() or table.isna().any().any():
        raise ValueError("Incomplete trials")
    results = {
        "fair": {v: sm.fair_null(2 if source == "pipelines" else 3, k) for k, v in TYPES.items()}
    }
    for name, g in table.groupby("contract"):
        recover(g, name, prior, source)
        primary = g[g.primary]
        levels = sorted({k for values in primary.omit for k in values})
        results[name] = {
            "main": summary(primary),
            "paired": matched(primary),
            "strata": {tag: summary(v) for tag, v in g.groupby("kind")},
            "omit": {
                tag: summary(primary[primary.omit.map(lambda x, v=tag: v not in x)])
                for tag in levels
            },
        }
    return results, table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("runs"))
    p.add_argument("--source", choices=SOURCES, required=True)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--decisions", type=Path)
    args = p.parse_args()
    result, table = rebuild(args.root, args.source)
    dest = args.root / args.source / "family.json"
    if args.verify:
        if result != json.loads(dest.read_text()):
            raise ValueError("Different simultaneous decisions")
    else:
        with dest.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    if args.decisions:
        table.to_csv(args.decisions, index=False)
    for kind, record in result.items():
        if kind != "fair":
            print(kind)
            for k, t in record["main"].items():
                print(
                    k,
                    *(t[v] for v in ("n", "minimal", "overreach", "late", "invalid", "executions")),
                )


if __name__ == "__main__":
    main()
