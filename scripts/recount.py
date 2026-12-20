"""Independent, no-install replay of the paper's principal nominal results.

Run python -I -S scripts/recount.py from a source checkout. No proposal,
sort order, approval, or vote count is taken from a reported decision.
Only after reconstructing these from instrumented trials do we compare
against the implementation's decisions. No third party code required.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import median

GOALS = range(8)
METHODS = ("fixed", "switch", "boundary")
TABLES = ("discovery", "original", "one", "physical")
ONES = (1, 1, 1)


def require(test, message):
    if not test:
        raise ValueError(message)


def records(root, name):
    with gzip.open(root / (name + ".jsonl.gz"), "rt", encoding="utf-8") as src:
        for line in src:
            yield json.loads(line)


def observation(times):
    require(
        len(times) == 3 and all(type(x) is int and x > 0 for x in times),
        "Expected three stage times",
    )
    return tuple(times)


def alarm(trace, at, prior, installed):
    """Find a first consecutive excess on the same channel and score the last two rows."""
    require(at >= 16 and len(trace) == at + 12, "Unexpected stream length")
    obs = list(map(observation, trace))
    baseline = [median(t[i] / n for t in obs[:16]) for i, n in enumerate(prior)]
    base = []
    ratios = []
    for pos, t in enumerate(obs):
        counts = prior if pos < at else installed
        b = [v * n for v, n in zip(baseline, counts, strict=True)]
        base.append(b)
        ratios.append([sum(t) / sum(b), *[a / c for a, c in zip(t, b, strict=True)]])

    def threshold(column, floor):
        m = median(column)
        return max(floor, 1 + 4 * 1.4826 * median(abs(x - m) for x in column))

    cuts = [
        threshold(col, 1.5 if i else 1.25) for i, col in enumerate(zip(*ratios[:16], strict=True))
    ]
    tick = next(
        (
            t
            for t in range(17, len(obs))
            if any(min(ratios[t - 1][i], ratios[t][i]) > cut for i, cut in enumerate(cuts))
        ),
        None,
    )
    if tick is None or tick < at:
        return tick, [], []
    pairs = []
    for i in (tick - 1, tick):
        total = sum(obs[i])
        gap = max(0.20 * total, total - 1.5 * sum(base[i]))
        pairs.append([(obs[i][j] - base[i][j]) / gap for j in range(3)])
    rank = sorted(range(3), key=lambda j: -min(pairs[0][j], pairs[1][j]))
    return tick, rank, [1.5 * x for x in base[tick]]


def block(entry, *, photos=False):
    _, order, values, verdicts = entry
    if photos:
        arms = order
        require(
            all(len(d) == 3 and all(type(v) is int and 0 <= v <= 255 for v in d) for d in verdicts),
            "Invalid pixel errors",
        )
        good = [not any(d) for d in verdicts]
    else:
        # These logs store durations by mask even when physical execution order was randomized.
        arms = range(len(values))
        require(sorted(order) == list(arms), "Invalid order")
        good = verdicts
    require(
        len(order) == len(set(order)) and set(order) <= set(GOALS) and 0 in order, "Missing control"
    )
    result = {}
    for a, v, ok in zip(arms, values, good, strict=True):
        require(type(ok) is bool, "Not a validity flag")
        result[a] = (observation(v), ok)
    require(result[0][1], "Invalid installed control")
    return result


def votes(rows, action, goal, caps):
    """Count valid hits and misses by testing each requested ceiling directly."""
    valid = hits = seen = 0
    for row in rows:
        if action not in row:
            continue
        seen += 1
        elapsed, ok = row[action]
        if ok:
            valid += 1
            total = sum(elapsed)
            if (
                5 * total < 4 * sum(row[0][0])
                and total <= sum(caps)
                and all(
                    not (goal >> j & 1) or time <= limit
                    for j, (time, limit) in enumerate(zip(elapsed, caps, strict=True))
                )
            ):
                hits += 1
    return seen, valid, hits


def accept(rows, mapping, caps, n, k, bad=(), *, optimistic=False):
    """Literal enumeration, with optional best-case completion of unobserved votes."""
    require(n >= len(rows) and 0 < k <= n and mapping, "Bad vote horizon")
    for d, a in mapping.items():
        if a in bad:
            return False
        seen, valid, hits = votes(rows, a, d, caps)
        if (
            seen != valid
            or (not optimistic and seen != n)
            or hits + (n - seen if optimistic else 0) < k
        ):
            return False
        for b in range(1, a):
            if b & a == b:
                measured, good, quick = votes(rows, b, d, caps)
                if good - quick + (n - measured if optimistic else 0) < k:
                    return False
    return True


def nominate(rows, rank, caps):
    """Select the pilot repair and expand its rule by enumerating all goals."""
    order = [sum(1 << i for i in group) for count in (1, 2) for group in combinations(rank, count)]
    require(len(rows) == 3 and all(set(order) <= set(b) for b in rows), "Incomplete pilot")
    a = next((m for m in order if accept(rows, {7: m}, caps, 3, 2)), 0)
    if not a:
        return {}
    full = dict.fromkeys(GOALS, a)
    simpler = [m for m in order if m != a and a & m == m]
    at = {j: next((m for m in simpler if accept(rows, {j: m}, caps, 3, 2)), 0) for j in GOALS}
    largest = [
        j for j in GOALS if at[j] and not any(at[x] and j != x and j & x == j for x in GOALS)
    ]
    largest.sort(key=lambda j: (order.index(at[j]), j))
    rule = {d: next((at[j] for j in largest if j & d == d), a) for d in GOALS}
    switch = full.copy()
    if at[0]:
        bit = max(range(3), key=lambda i: votes(rows, at[0], 7 ^ (1 << i), caps)[2])
        switch = {d: a if d >> bit & 1 else at[0] for d in GOALS}
    return {"fixed": full, "switch": switch, "boundary": rule}


def evaluate(mapping, fresh, held, caps, bad):
    n, k = (26, 18) if mapping[7].bit_count() == 1 else (13, 10)
    issue = accept(fresh, mapping, caps, n, k, bad)
    # For early termination, even granting every unmeasured vote cannot
    # change the outcome. No missing launch is silently counted as a loss.
    require(issue == accept(fresh, mapping, caps, n, k, bad, optimistic=True), "Unresolved report")
    retained = accept(held, mapping, caps, len(held), len(held) // 2 + 1, bad)
    return tuple(mapping.values()), issue, retained


def routines(record):
    spec = record["spec"]
    prior = spec.get("warm", spec["counts"])
    when, rank, caps = alarm(record["trace"], spec["change"], prior, spec["counts"])
    if not rank:
        return when, False, {}
    raw = record["trials"]
    if "profile" not in spec:
        require(list(map(len, raw)) == [10, 10, 10, 20], "Unexpected routine batches")
        raw = [row for group in raw for row in group]
    require(len(raw) == 50 and len({x[0] for x in raw}) == 50, "Need 50 disjoint requests")
    rules = nominate(list(map(block, raw[:3])), rank, caps)
    if not rules:
        return when, True, {}
    single = rules["fixed"][7].bit_count() == 1
    fresh = raw[4:30] if single else raw[7:10] + raw[20:30]
    confirm = list(map(block, fresh))
    held = list(map(block, raw[30:]))
    return when, True, {key: evaluate(rule, confirm, held, caps, ()) for key, rule in rules.items()}


def photos(record):
    spec = record["case"]
    by_tag = defaultdict(list)
    for tag, row in record["log"]:
        by_tag[tag].append(row)
    require(len(by_tag["prior"]) == spec["change"], "Changed release")
    trace = [block(row, photos=True)[0][0] for tag in ("prior", "current") for row in by_tag[tag]]
    t, rank, caps = alarm(trace, spec["change"], ONES, ONES)
    if not rank:
        return t, False, {}
    learn = [block(row, photos=True) for row in by_tag["pilot"]]
    rules = nominate(learn, rank, caps)
    if not rules:
        return t, True, {}
    bad = set()
    for _, arms, _, diffs in by_tag["edge"]:
        for a, err in zip(arms, diffs, strict=True):
            if any(err):
                bad.add(a)
    held = [block(row, photos=True) for row in by_tag["held"]]
    require(
        len(held) == 200
        and {r[0] for r in by_tag["edge"]} == {-4, -3, -2, -1}
        and len(by_tag["edge"]) == 4,
        "Missing photos or edge cases",
    )
    result = {}
    for key, rule in rules.items():
        tag = "rule" if key == "boundary" else key
        roster = by_tag["pilot"] + by_tag[tag] + by_tag["held"]
        require(len({row[0] for row in roster}) == len(roster), "Overlapping photo tokens")
        fresh = [block(row, photos=True) for row in by_tag[tag]]
        result[key] = evaluate(rule, fresh, held, caps, bad)
    return t, True, result


def check(stored, active, computed, photo):
    if photo:
        require(stored["decision"]["timely"] == active, "Different physical alarm")
        reports = stored["decision"].get("reports", {})
    else:
        require(stored["active"] == active, "Different routine alarm")
        reports = stored.get("alternatives", {})
    require(bool(reports) == bool(computed), "Different nomination")
    for method, (choices, issued, held) in computed.items():
        key = "rule" if photo and method == "boundary" else method
        doc = reports[key]
        reference = (
            (tuple(doc["choices"]), doc["level"] >= 1, stored["held"][key] >= 1)
            if photo
            else (tuple(doc["mapping"]), doc["budget"]["report"], doc["supported"])
        )
        require(
            reference == (choices, issued, held),
            f"Disagreement on {method}: {reference} versus {(choices, issued, held)}",
        )


def detailed(name, index, tick, active, proposals):
    observation = {
        "cohort": name,
        "index": index,
        "alarm": tick,
        "state": "timely" if active else "silent" if tick is None else "early",
        "proposal": int(bool(proposals)),
    }
    for key in METHODS:
        choices, issued, held = proposals.get(key, ((0,) * 8, False, False))
        observation.update({f"{key}_goal_{i}": a for i, a in enumerate(choices)})
        observation[key + "_reported"] = int(issued)
        observation[key + "_supported"] = int(issued and held)
    return observation


def replay(root, details=None):
    out = {k: Counter() for k in TABLES}
    archived = {}
    for name in TABLES[:-1]:
        with gzip.open(root / "policies" / (name + ".json.gz"), "rt") as f:
            archived[name] = {v["index"]: v for v in json.load(f) if v["group"] == "standard"}
    history = set()
    for path in ("mixed/mixed", "replication/replication", "physical/physical"):
        images = path == "physical/physical"
        for record in records(root, path):
            spec = record["case" if images else "spec"]
            if (
                images
                and spec["group"] != "mixed"
                or not images
                and spec["kind"] not in ("single", "double")
            ):
                continue
            name = "physical" if images else spec.get("profile", "discovery")
            key = name, spec["index"]
            require(key not in history, "Duplicate trial")
            history.add(key)
            try:
                t, active, result = photos(record) if images else routines(record)
                stored = record if images else archived[name].pop(spec["index"])
                check(stored, active, result, images)
                if images:
                    require(t == stored["decision"]["alarm"], "Different alarm arrival")
            except (KeyError, ValueError) as e:
                raise ValueError(f"{key}: {e}") from e
            if details is not None:
                details.append(detailed(name, spec["index"], t, active, result))
            metrics = out[name]
            metrics["N"] += 1
            metrics["timely"] += active
            metrics["early"] += t is not None and not active
            metrics["silent"] += t is None
            metrics["nominated"] += bool(result)
            for method, (_, issued, held) in result.items():
                metrics[method + "_returned"] += issued
                metrics[method] += issued and held
    require(not any(archived.values()), "Missing scheduled jobs")
    require([out[n]["N"] for n in TABLES] == [336, 336, 336, 120], "Missing trial")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results", type=Path, default=Path(__file__).resolve().parents[1] / "results"
    )
    parser.add_argument("--csv", type=Path, help="Create a trial-level table at a new path")
    args = parser.parse_args()
    details = []
    table = replay(args.results, details)
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as stream:
            rows = csv.DictWriter(stream, fieldnames=list(details[0]))
            rows.writeheader()
            rows.writerows(details)
    print("Cohort           N   Early  Silent   Timely  Nominated    Fixed     Switch       Rule")
    for name, x in table.items():
        split = [f"{x[k]}/{x[k + '_returned']}" for k in METHODS]
        print(
            f"{name:<13} {x['N']:4} {x['early']:6} {x['silent']:7} {x['timely']:8} {x['nominated']:10}"
            + "".join(f"{v:>11}" for v in split)
        )
    print("Each policy shows supported / returned full maps at the nominal target.")


if __name__ == "__main__":
    main()
