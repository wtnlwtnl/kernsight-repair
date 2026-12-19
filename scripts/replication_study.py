"""Replay the contract comparison on the two fresh profiles and the original census."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import forecast_study as alarm
import grade_study as gs
import pandas as pd
import pilot_study as ps
import repeat_mixed as rep

from kernsight import assessment as sc
from kernsight import forecast, grades, minimal, pilot
from kernsight import simultaneous as sm
from kernsight.monitor import Stream

BASE = "pilot"
DIRECT = "threshold"
SOURCES = ("original", "one", "discovery")
NAMES = (
    "pilot",
    "pass",
    "joint",
    "first",
    "threshold",
    "threshold-matched",
    "substitute",
    "top2-split",
    "all",
    "top2-all",
    "median",
)


@dataclass(frozen=True)
class Selection:
    choice: int = 0
    keep: int = 0
    cost: int = 0

    def __post_init__(self):
        if (
            not 0 <= self.cost <= 80
            or self.choice not in rep.ARMS
            or self.keep not in (0, self.choice)
        ):
            raise ValueError("Invalid decision")

    @classmethod
    def grade(cls, d, mode="levels"):
        level = 1 if mode == "pass" else 2
        return cls(d.mask, d.mask if d.claim >= level else 0, d.executions)


def four(rows, slots):
    """Reindex a complete two-slot face. No information from the rest of the family."""
    a, b = (1 << x for x in slots)
    masks = (0, a, b, a | b)
    ids = {m: j for j, m in enumerate(masks)}
    observations = [
        minimal.Row(
            x.token,
            tuple(ids[v] for v in x.order if v in ids),
            {j: x.elapsed[v] for v, j in ids.items()},
            {j: x.valid[v] for v, j in ids.items()},
        )
        for x in rows
    ]
    return masks, observations


def reference(rows, target):
    """The union of all three 2D faces contains all and only the non-triple actions."""
    observed = {}
    for slots in combinations(range(3), 2):
        masks, observations = four(rows, slots)
        stats = sc.evaluate(
            observations, minimal.Target(target.limits, slots, target.percent, target.local)
        )
        for j, arm in enumerate(masks):
            outcome = stats[j]
            canonical = sc.Held(
                outcome.valid,
                outcome.timely,
                outcome.support,
                outcome.feasible,
                tuple(sorted(masks[v] for v in outcome.smaller)),
                outcome.unknown,
                outcome.gain,
            )
            if observed.setdefault(arm, canonical) != canonical:
                raise ValueError("Inconsistent estimate on shared face")
    return observed


def split(rows, goal, rank, mode):
    pick = pilot.nominate(rows[:3], goal, rank, rule=grades.PURPOSE[mode])
    if not pick.mask:
        return Selection(cost=pick.executions)
    n = grades.Trial(pick, 26, mode=mode).design.n
    if n not in (13, 16, 26):
        raise ValueError("Invalid allocation")
    draws = rows[7:10] + rows[20:] if n == 13 else rows[-n:]
    reply = grades.decide(pick, draws, 26, mode=mode)
    if reply.claim != gs.dense(pick, draws, reply, mode):
        raise ValueError("Pruning affected a decision")
    return Selection.grade(reply, mode)


def choose(rows, goal, rank, snapshot):
    if len(rows) != 30 or len({r.token for r in rows}) != 30:
        raise ValueError("Thirty independent block IDs expected")
    out = {}
    for policy, mode in [("pilot", "levels"), ("pass", "pass"), ("joint", "joint")]:
        out[policy] = split(rows, goal, rank, mode)
    out["top2-split"] = split(rows, goal, rank[:2], "levels")
    for key in ("first", "threshold", "threshold-matched", "substitute"):
        method = key.split("-")[0]
        mask = snapshot.direct(method, rank, goal.local)
        batches = [rows[:10], rows[10:20], rows[20:]]
        out[key] = Selection.grade(
            alarm.resolve(batches, goal, rank, mask, False, key != "threshold-matched")
        )
    for key, slots in (("all", rank), ("top2-all", rank[:2])):
        plan = sm.design(len(slots))
        answer = sm.decide(rows[: plan.n], goal, slots)
        out[key] = Selection(answer.mask, answer.mask, answer.executions)
    mapping, first = four(rows[:10], rank[:2])
    _, last = four(rows[20:], rank[:2])
    proposed, kept, cost = minimal.compare(first, last, goal)["median"]
    out["median"] = Selection(mapping[proposed], mapping[kept], cost)
    if set(out) != set(NAMES):
        raise ValueError("Missing comparator")
    return out


def decisions(trace, rows, cutoff, switch):
    stream = Stream.from_records(trace)
    thresholds = {
        "fixed": stream.first("combined", "contract", 1.0),
        "cusum": stream.first("combined", "cusum", cutoff),
    }
    for rule, t in thresholds.items():
        enabled = t is not None and t >= switch
        rank = stream.rank(t) if enabled else (0, 1, 2)
        limits = tuple(1.5 * stream.expected[-1])
        if enabled:
            if tuple(1.5 * stream.expected[t]) != limits:
                raise ValueError("Different contract")
            snapshot = forecast.Snapshot(
                *(
                    tuple(tuple(row) for row in values[t - 1 : t + 1])
                    for values in (stream.times, stream.expected)
                )
            )
        for local in (True, False):
            target = minimal.Target(limits, rank[:2], local=local)
            actions = (
                choose(rows, target, rank, snapshot)
                if enabled
                else dict.fromkeys(NAMES, Selection())
            )
            yield rule, t, enabled, rank, target, actions


def score(spec, observations, cutoff):
    trace, selection, held = observations
    if len(held) != 20 or len({x.token for x in selection + held}) != 50:
        raise ValueError("Expected 50 distinct decision and assessment blocks")
    outcomes = list(decisions(trace, selection, cutoff, spec["change"]))
    truth = spec["expected"]
    for monitor, t, enabled, rank, goal, policies in outcomes:
        stats = reference(held, goal)
        opportunity = any(v.feasible for v in stats.values())
        within = enabled and any(stats[v].feasible for v in pilot.family(rank[:2]))
        for policy, action in policies.items():
            m = action.keep
            strong = ps.confidence(stats, m)
            yield {
                "index": spec["index"],
                "kind": spec["kind"],
                "profile": spec["profile"],
                "contract": "local" if goal.local else "job",
                "monitor": monitor,
                "policy": policy,
                "selected_mask": action.choice,
                "held_mask": m,
                "alarm": enabled,
                "early": t is not None and not enabled,
                "opportunity": opportunity,
                "covered": enabled and opportunity,
                "within": within,
                "exact": bool(m and m == truth),
                "verified_exact": bool(m and m == truth and stats[m].feasible),
                "strong_minimal": strong == "strong_minimal",
                "strong_excess": strong == "strong_excess",
                "strong_late": strong == "strong_late",
                "unresolved": strong == "unresolved",
                **sc.score(stats, action.choice, m, action.cost),
            }


def cases(root, source):
    if source == "discovery":
        with gzip.open(root / "mixed/mixed.jsonl.gz", "rt") as f:
            for spec, line in zip(ps.mixed.schedule(), f, strict=True):
                if spec["kind"] == "triple":
                    continue
                trace, batches = ps.mixed.inspect_record(json.loads(line), spec)
                samples = [[ps.block(r).restrict(rep.ARMS) for r in group] for group in batches]
                yield (
                    dict(spec, profile=source),
                    (trace, samples[0] + samples[1] + samples[2], samples[3]),
                )
    else:
        for spec, timing in rep.stream(root / "replication"):
            if spec["profile"] == source:
                yield spec, timing


def paired(x):
    baseline = x[x.policy == BASE].sort_values("index")
    output = {}
    for name, g in x.groupby("policy"):
        other = g.sort_values("index")
        if name == BASE:
            continue
        if baseline["index"].tolist() != other["index"].tolist():
            raise ValueError("Unpaired strategies")
        row = {}
        for endpoint in ("minimal", "overreach", "late", "strong_minimal", "verified_exact"):
            u, v = [data[endpoint].to_numpy(bool) for data in (baseline, other)]
            row[endpoint] = [int(k.sum()) for k in (u & v, u & ~v, v & ~u, ~u & ~v)]
        row["execution_difference"] = int(other.executions.sum() - baseline.executions.sum())
        output[name] = row
    return output


def summarize(t):
    return {name: sc.summary(g.drop(columns=["profile"])) for name, g in t.groupby("policy")}


def break_down(table):
    out = {}
    for method, part in table[table.policy.isin((BASE, DIRECT))].groupby("policy"):
        out[method] = {
            str(size): sc.summary(g.drop(columns=["profile"]))
            for size, g in part.groupby(part.selected_mask.map(int.bit_count))
        }
    return out


def shift(x):
    results = {}
    for method, t in x.groupby("policy"):
        local = t[t.contract == "local"].sort_values("index")
        job = t[t.contract == "job"].sort_values("index")
        if local["index"].tolist() != job["index"].tolist():
            raise ValueError("Expected both targets for each release")
        mine = local.held_mask.to_numpy()
        other = job.held_mask.to_numpy()
        results[method] = dict(
            Counter(
                "both_abstain"
                if not a and not b
                else "same"
                if a == b
                else "local_only"
                if not b
                else "job_only"
                if not a
                else "smaller_for_job"
                if (a & b) == b
                else "smaller_for_local"
                if (a & b) == a
                else "incomparable"
                for a, b in zip(mine, other, strict=True)
            )
        )
    return results


def contrasts(table, specs):
    result = {}
    for monitor, x in table.groupby("monitor"):
        main = x[x.kind.isin(ps.PRIMARY)]
        result[monitor] = {"shift": shift(main)}
        for contract, v in x.groupby("contract"):
            cases_main = main[main.contract == contract]
            focus = cases_main[
                cases_main.policy.isin([BASE, DIRECT, "top2-all", "all", "top2-split"])
            ]
            omit = {}
            for edit in rep.KEYS:
                ids = {s["index"] for s in specs if edit not in s["keys"]}
                cut = focus[focus["index"].isin(ids)]
                omit[edit] = {
                    k: {
                        f: int(d[f].sum())
                        for f in (
                            "minimal",
                            "overreach",
                            "late",
                            "invalid",
                            "executions",
                            "strong_minimal",
                        )
                    }
                    for k, d in cut.groupby("policy")
                }
            result[monitor][contract] = {
                "primary": summarize(cases_main),
                "pair": paired(cases_main),
                "controls": summarize(v[~v.kind.isin(ps.PRIMARY)]),
                "kinds": {name: summarize(p) for name, p in v.groupby("kind")},
                "nominees": break_down(cases_main),
                "omit": omit,
            }
    return result


def prior(result, root):
    previous = json.loads((root / "monitors/forecast.json").read_text())["mixed"]
    for monitor, key in [("fixed", alarm.FIXED), ("cusum", "combined/95/cusum/projection")]:
        for target in ("local", "job"):
            series = result[monitor][target]["primary"]
            for name in (BASE, DIRECT, "first", "substitute", "threshold-matched"):
                old = name if name in (BASE, "threshold-matched") else name + "-spend"
                before = previous[target]["primary"][key][old]
                if any(
                    before[k] != series[name][k]
                    for k in ("kept", "minimal", "late", "overreach", "executions", "invalid")
                ):
                    raise ValueError("Discovery decision changed")
    original = json.loads((root / "mixed/sets.json").read_text())
    families = json.loads((root / "mixed/family.json").read_text())
    for target, entry in [
        ("local", original["primary"]),
        ("job", original["sensitivity"]["total20"]),
    ]:
        names = {
            "all": "simultaneous-levels",
            "pilot": "split-levels",
            "joint": "split-joint",
            "pass": "split-pass",
        }
        for policy in (*names, "median"):
            old = (
                entry["combined"]["median"]
                if policy == "median"
                else families[target]["main"][names[policy]]
            )
            new = result["fixed"][target]["primary"][policy]
            if any(
                new[k] != old[k]
                for k in ("minimal", "overreach", "late", "invalid", "kept", "executions")
            ):
                raise ValueError(f"Reproduction mismatch {target}/{policy}")


def study(root, source):
    threshold = json.loads((root / "monitors/calibration.json").read_text())["cutoffs"]["95"][
        "combined"
    ]["cusum"]
    results = []
    specs = []
    for spec, observations in cases(root, source):
        specs.append(spec)
        results.extend(score(spec, observations, threshold))
    df = pd.DataFrame(results)
    if (
        len(specs) != (504 if source == "discovery" else 448)
        or len(df) != len(specs) * len(NAMES) * 4
        or df.duplicated(["index", "monitor", "policy", "contract"]).any()
        or df.isna().any().any()
    ):
        raise ValueError("Incorrect release population")
    result = contrasts(df, specs)
    if source == "discovery":
        prior(result, root)
    return result, df


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs"))
    cli.add_argument("--source", choices=SOURCES, required=True)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    dest = (
        args.root
        / ("mixed" if args.source == "discovery" else "replication")
        / ("policies-" + args.source + ".json")
    )
    doc, df = study(args.root, args.source)
    if args.verify:
        if doc != json.loads(dest.read_text()):
            raise ValueError("Different replication outcomes")
    else:
        with dest.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")
    if args.decisions:
        df.to_csv(args.decisions, mode="x", index=False)
    for k in ("local", "job"):
        print(k)
        scores = pd.DataFrame(doc["fixed"][k]["primary"]).T
        print(scores[["n", "minimal", "overreach", "late", "strong_minimal", "executions"]])


if __name__ == "__main__":
    main()
