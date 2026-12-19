"""Audit live decisions against a disjoint request panel and compare common shadow trials."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path

import brotli_table as hist
import brotli_trial as nt

from kernsight import grades, pilot, resources

POLICIES = (
    "nested",
    "pass",
    "joint",
    "fixed",
    "reverse",
    "fastest",
    "time",
    "post",
    "code",
    "full",
)


@dataclass(frozen=True)
class Action:
    nominee: int = 0
    confirmed: int = 0
    held: int = 0
    executions: int = 0
    full: int = 0
    claims: int = 0

    def check(self, edges):
        keep = bool(self.confirmed and all(x.valid[self.confirmed] for x in edges))
        return replace(self, held=self.confirmed if keep else 0)


def shadow(blocks, target, policy):
    if policy not in POLICIES or len(blocks) != nt.SHADOW:
        raise ValueError("Unexpected shadow trial")
    probe = blocks[:3]
    fresh = blocks[3:]
    timing = resources.EncodingTarget(target.limit, None)
    mode = policy if policy in ("joint", "pass") else "levels"
    if policy in ("code", "full"):
        mode = "pass"
        pick = pilot.Nominee(
            4 if policy == "code" else 7, frozenset(), target, "pass", 0, nt.RANK, 3, {}, ()
        )
    else:
        rank = nt.RANK[::-1] if policy == "reverse" else nt.RANK
        goal = timing if policy in ("post", "time") else target
        pick = pilot.nominate(probe, goal, rank, rule=grades.PURPOSE[mode])
        if policy == "post":
            pick = replace(pick, target=target)
        if policy == "fastest":
            choices = pilot.nominate(probe, target, rank, rule="pass")

            def rate(m):
                return statistics.median(
                    1 - Fraction(x.elapsed[m][0], x.elapsed[0][0]) for x in probe
                )

            eligible = (
                m for m, t in choices.counts.items() if t[0] >= 2 and m not in choices.invalid
            )
            pick = replace(pick, mask=max(eligible, key=rate, default=0))
    result = grades.decide(pick, fresh, 26, mode=mode, fixed=policy == "fixed")
    if result.executions > result.full_cost or result.full_cost > 73:
        raise ValueError("Unbudgeted confirmation")
    # Count the original dense events too. This check need not follow the sparse schedule.
    if pick.mask:
        rows = fresh[: result.horizon]
        observed = [r.witness(pick.mask, pick.target, "separate") for r in rows]
        n = sum(x[0] for x in observed)
        flag = 0
        if all(x.valid[pick.mask] for x in rows) and n >= result.threshold:
            if mode != "joint":
                flag = 1
            if mode == "levels" and min(map(sum, zip(*observed, strict=True))) >= result.threshold:
                flag = 2
            if mode != "pass" and sum(map(all, observed)) >= result.threshold:
                flag = 3
        if flag != result.claim:
            raise ValueError("Dense confirmation disagrees")
    required = 1 if mode == "pass" else 2
    return Action(
        pick.mask,
        pick.mask if result.claim >= required else 0,
        0,
        result.executions,
        result.full_cost,
        int(result.claim),
    )


def candidates(active, trial, blocks, target, historical):
    if active != (trial is not None):
        raise ValueError("Missing live trial")
    selected = {}
    if active:
        dec = trial.decision
        selected["live"] = Action(
            dec.mask, dec.eligible, trial.held, dec.executions, dec.full_cost, int(dec.claim)
        )
    else:
        selected["live"] = Action()
    for policy in POLICIES:
        selected[policy] = shadow(blocks, target, policy) if active else Action()
    if historical is not None:
        choice = hist.first(historical[4]) if active else 0
        selected["historical"] = Action(choice, choice)
    return selected


@dataclass(frozen=True)
class Held:
    ok: bool
    reached: int
    speed: int
    oversize: int
    together: int
    median_gain: float
    median_increase: float


def assess(held, edges, target):
    if len(held) != 20 or len(edges) != 4:
        raise ValueError("Incomplete endpoint")
    timing = resources.EncodingTarget(target.limit, None)
    result = {}
    for m in nt.ORDER:
        valid = all(x.valid[m] for x in held + edges)
        trials = [r.witness(m, target, "separate") for r in held] if m else [(False,)] * len(held)
        timestamp = sum(r.valid[m] and timing.timely(r.elapsed[0], r.elapsed[m]) for r in held)
        oversized = sum(
            100 * r.elapsed[m][1] > (100 + target.overhead) * r.elapsed[0][1] for r in held
        )
        g = statistics.median(1 - r.elapsed[m][0] / r.elapsed[0][0] for r in held)
        increase = statistics.median(r.elapsed[m][1] / r.elapsed[0][1] - 1 for r in held)
        result[m] = Held(
            valid,
            sum(y[0] for y in trials),
            timestamp,
            oversized,
            sum(map(all, trials)),
            g,
            increase,
        )
    return result


def record(stats, action):
    m = action.held
    x = stats[m]
    ok = bool(m and x.ok and x.reached > 10)
    smaller = [stats[u] for u in pilot.subsets(m) if u != m] if m else []
    excess = bool(ok and any(r.ok and r.reached > 10 for r in smaller))
    speed = bool(m and x.ok and x.speed > 10)
    row = {
        "nominee": action.nominee,
        "choice": m,
        "selected": bool(action.nominee),
        "confirmed": bool(action.confirmed),
        "edge_veto": bool(action.confirmed and not m),
        "kept": bool(m),
        "members": m.bit_count(),
        "code_reverted": bool(m & 4),
        "time_met": speed,
        "size_lost": bool(speed and not ok),
        "invalid": bool(m and not x.ok),
        "late": bool(m and x.ok and not speed),
        "met": ok,
        "minimal": ok and not excess,
        "excess": excess,
        "minimum_possible": bool(
            ok
            and not any(
                r.ok and r.reached > 10 and u.bit_count() < m.bit_count() for u, r in stats.items()
            )
        ),
        "minimal_code_preserved": bool(ok and not excess and not m & 4),
        "matched": bool(m and x.ok and x.together > 10),
        "strong_minimal": bool(
            ok and x.reached >= 17 and all(r.ok and r.reached <= 3 for r in smaller)
        ),
        "any_oversize": bool(x.oversize),
        "majority_oversize": x.oversize > 10,
        "large_outputs": x.oversize,
        "executions": action.executions,
        "planned": action.full,
        "gain": x.median_gain,
        "size_delta": x.median_increase,
        "restore_only": action.claims == 1,
        "minimal_only": action.claims == 2,
        "matched_claim": action.claims == 3,
    }
    if (
        m
        and m != action.nominee
        or bool(m) != sum(row[k] for k in ("invalid", "late", "size_lost", "minimal", "excess"))
    ):
        raise ValueError("Inconsistent outcomes")
    return row


def summarize(rows):
    if not rows:
        raise ValueError("Missing stratum")
    keys = rows[0].keys() - {"nominee", "choice", "gain", "size_delta", "index"}
    total = {k: sum(int(z[k]) for z in rows) for k in sorted(keys)}
    total.update(
        n=len(rows),
        max_calls=max(r["executions"] for r in rows),
        mean_gain=statistics.mean(z["gain"] for z in rows),
        median_gain=statistics.median(z["gain"] for z in rows),
        median_size_delta=statistics.median(z["size_delta"] for z in rows),
    )
    return total


def paired(rows, other):
    first = [x["index"] for x in rows]
    if first != [x["index"] for x in other] or len(set(first)) != len(first):
        raise ValueError("Unpaired transitions")
    keys = (
        "kept",
        "met",
        "minimal",
        "excess",
        "late",
        "size_lost",
        "code_reverted",
        "minimal_code_preserved",
    )
    values = {}
    for key in keys:
        table = Counter((a[key], b[key]) for a, b in zip(rows, other, strict=True))
        values[key] = [
            table[u, v] for u, v in ((True, True), (True, False), (False, True), (False, False))
        ]
    values["different_nominee"] = sum(
        a["nominee"] != b["nominee"] for a, b in zip(rows, other, strict=True)
    )
    values["different_kept_action"] = sum(
        a["choice"] != b["choice"] for a, b in zip(rows, other, strict=True)
    )
    return values


def read_all(folder):
    archive = json.loads((folder / "historical.json").read_text())
    if hist.report(archive["derived"]) != archive["results"]:
        raise ValueError("Historical table drift")
    by_index = archive["derived"]["sample"]
    for doc, spec, (enabled, limit, trial, shadow_rows, held, panel) in nt.stream(folder):
        historical = by_index.get(str(spec["index"]))
        target = resources.EncodingTarget(limit)
        picks = candidates(enabled, trial, shadow_rows, target, historical)
        decisions = {k: a.check(panel) if k != "live" else a for k, a in picks.items()}
        stats = assess(held, panel, target)
        avail = any(stats[m].ok and stats[m].reached > 10 for m in hist.PRIORITY)
        possible_at_speed = any(stats[m].ok and stats[m].speed > 10 for m in hist.PRIORITY)
        index = doc["index"]
        info = {
            "index": spec["index"],
            "interval": spec["interval"],
            "sham": spec["sham"],
            "early": index is not None and index < nt.SWITCH,
            "alert": enabled,
            "no_alert": index is None,
            "available": avail,
            "available_speed": possible_at_speed,
            "covered": enabled and avail,
            "measured": nt.cost(doc),
        }
        roles = {name: record(stats, a) for name, a in decisions.items()}
        sensitivity = {
            str(z): record(assess(held, panel, resources.EncodingTarget(limit, z)), picks["live"])
            for z in (0, 10)
        }
        transfer = {}
        if historical is not None:
            h = hist.first(historical[4])
            transfer = {
                "historical_alarm": bool(historical[0]),
                "historical_possible": bool(h),
                "both_alarm": bool(historical[0] and enabled),
                "both_possible": bool(h and avail),
                "new_possible": bool(not h and avail),
                "lost_possible": bool(h and not avail),
                "historical_adequate": bool(h and stats[h].ok and stats[h].reached > 10),
            }
        yield info, roles, sensitivity, transfer


def block(group, include_historical=False, detail=False):
    counts = Counter()
    records = defaultdict(list)
    special = defaultdict(list)
    for info, roles, sensitivity, transfer in group:
        for k, t in info.items():
            if k not in ("index", "interval"):
                counts[k] += t
        if include_historical:
            if not transfer:
                raise ValueError("Missing historical sample")
            counts.update(transfer)
        for k, v in roles.items():
            if k != "historical" or include_historical:
                records[k].append({"index": info["index"], **v})
        for k, v in sensitivity.items():
            special[k].append(v)
    if len(group) != counts["alert"] + counts["no_alert"] + counts["early"]:
        raise ValueError("Incomplete detector audit")
    baseline = records["nested"]
    detail_table = (
        {k: paired(baseline, v) for k, v in records.items() if k != "nested"} if detail else {}
    )
    return {
        "coverage": dict(counts),
        "arms": {k: summarize(v) for k, v in records.items()},
        "sensitivity": {k: summarize(v) for k, v in special.items()},
        "paired": detail_table,
    }


def build(root):
    entries = list(read_all(root))
    primary = [z for z in entries if not z[0]["sham"]]
    if len(primary) != 360 or len(entries) != 420:
        raise ValueError("Wrong episode count")
    changes = [z for z in primary if z[0]["interval"] < 11]
    later = [z for z in primary if z[0]["interval"] >= 11]
    result = {
        "changes": block(primary, detail=True),
        "shams": block([z for z in entries if z[0]["sham"]]),
        "original": block(changes, True, True),
        "later": block(later, detail=True),
        "intervals": {},
        "omitted": {},
    }
    for i in range(15):
        result["intervals"][str(i)] = block([z for z in primary if z[0]["interval"] == i], i < 11)
        result["omitted"][str(i)] = block([z for z in primary if z[0]["interval"] != i])
    return result, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=nt.ROOT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--decisions", type=Path)
    opt = parser.parse_args()
    results, entries = build(opt.out)
    dest = opt.out / "review.json"
    if opt.verify:
        if json.loads(dest.read_text()) != results:
            raise ValueError("Native policy results disagree")
    else:
        with dest.open("x") as f:
            json.dump(results, f, indent=2, allow_nan=False)
            f.write("\n")
    if opt.decisions:
        with opt.decisions.open("w", newline="") as f:
            writer = None
            for info, records, _, _ in entries:
                for policy, row in records.items():
                    values = {**info, "policy": policy, **row}
                    if writer is None:
                        writer = csv.DictWriter(f, fieldnames=list(values))
                        writer.writeheader()
                    writer.writerow(values)
    for label in ("changes", "original", "later", "shams"):
        area = results[label]
        print(label, area["coverage"])
        for k, t in area["arms"].items():
            print(
                k,
                *(
                    t[g]
                    for g in (
                        "n",
                        "kept",
                        "minimal",
                        "excess",
                        "size_lost",
                        "late",
                        "invalid",
                        "executions",
                    )
                ),
            )


if __name__ == "__main__":
    main()
