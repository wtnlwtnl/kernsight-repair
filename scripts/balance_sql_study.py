"""Reconstruct alarms, all eight deadline choices and the timing mechanism offline."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import median

import balance_sql_trial as trial
import question_study as switches
from deadline_reference import Reference

from kernsight import balance as bl
from kernsight import deadlines as dd
from kernsight import grades, minimal, monitor, pilot
from kernsight import policy_controls as pc
from kernsight.jobs import Observation

CLOCKS = ("wall", "thread")
METHODS = ("fixed", "switch", "boundary", "restricted", "open")
GUARDS = dict.fromkeys(range(7), True)


def setting(s):
    if s["control"]:
        return "control"
    return (
        ("benefit" if s["bonus"] else "base")
        + "/"
        + {0: "balanced", 25: "left", -25: "right"}[s["skew"]]
    )


def versions(s):
    return tuple(1 << s["positions"].index(i) for i in (0, 1, 2))


def monitors(observed, chart):
    """Independently scan each potential prefix, including the first early alarm."""
    refs = [median([r[j] for r in observed[:16]]) for j in range(4)]
    refs[0] = sum(refs[1:])
    levels = []
    for j, x in enumerate(refs):
        warm = [v[j] / x for v in observed[:16]]
        center = median(warm)
        levels.append(
            max(1.25 if j == 0 else 1.5, 1 + 4 * 1.4826 * median(abs(v - center) for v in warm))
        )
    previous = set()
    first = None
    for t, r in enumerate(observed[16:], 16):
        hits = {j for j in range(4) if r[j] / refs[j] > levels[j]}
        if previous & hits:
            first = t
            break
        previous = hits
    if first != chart.first("combined", "contract", 1) or tuple(refs[1:]) != tuple(
        chart.expected[0]
    ):
        raise ValueError("Prefix detector disagrees")
    return first, refs


def blockset(log, c):
    history = []
    panels = {k: [] for k in trial.PHASES}
    checks = []
    for tag, t, arms, values in log:
        durations = {a: tuple(z[c] for z in clock) for a, clock in zip(arms, values, strict=True)}
        if tag == "monitor":
            (x,) = durations.values()
            history.append(Observation(x, (1, 1, 1)))
        elif tag in panels:
            panels[tag].append(pilot.Block(t, tuple(arms), durations, dict.fromkeys(arms, True)))
        elif tag == "guard":
            checks.append(t)
    tokens = [v.token for rows in panels.values() for v in rows]
    if len(set(tokens)) != len(tokens) or (tokens and checks != list(range(4))):
        raise ValueError("Repeated decision ticket or incomplete guard")
    if tokens and [len(r) for r in panels.values()] != list(trial.COUNTS):
        raise ValueError("Incomplete experiment")
    return history, panels


def verify_range(plan, training, held):
    """Compare direct enumeration with the compact policy on every radius used."""
    n, k = plan.design.n, plan.design.k
    first, second = training[:n], held
    state = dd.Panel(plan, first, GUARDS)
    assessment = dd.Panel(plan, second, GUARDS)
    tests = Reference(plan, first, GUARDS), Reference(plan, second, GUARDS)
    outcome = state.level(k)
    half = len(held) // 2 + 1
    endpoint = outcome - 1
    widths = {0, 500, max(0, endpoint), min(2000, max(0, endpoint + 1))}
    for j in sorted(widths):
        if tests[0].check(k, j) != (endpoint >= j) or tests[1].check(
            half, j
        ) != assessment.complete(half, j):
            raise ArithmeticError("Independent assignment evidence differs")
    cross = bool(bl.crossing_pairs(plan.rule))
    rec = {
        "anchor": outcome >= 0,
        "crossing_map": cross,
        "issued": outcome > 0,
        "radius": endpoint if endpoint >= 0 else None,
        "supported": outcome > 0 and assessment.complete(half),
        "covers_five": endpoint >= 500,
        "kept_five": endpoint >= 500 and assessment.complete(half, 500),
        "kept_end": outcome > 0 and assessment.complete(half, endpoint),
    }
    if rec["supported"] and cross:
        votes = switches.table(plan, first, GUARDS, k)
        more = switches.table(plan, second, GUARDS, half)
        rec["best"] = switches.best(
            plan.rule.default, [u & v for u, v in zip(votes, more, strict=True)]
        )
        if rec["best"]["loss"] < 1:
            raise ArithmeticError("A single switch represented the crossing")
    if cross and rec["issued"]:
        for j in sorted({0, endpoint, *([500] if endpoint >= 500 else [])}):
            bl.witnesses(plan, first, k, j)
            if assessment.complete(half, j):
                bl.witnesses(plan, second, half, j)
    return rec


def known(spec, limits, panels):
    """An intentionally informed fixed policy even when the detector never alarmed."""
    a, b, c = versions(spec)
    rule = dd.Rule(3, a | b, ((a | c, a), (b | c, b)))
    fixed = dd.Plan(
        rule, limits, frozenset(x.token for x in panels["pilot"]), 21, grades.Design(13, 10)
    )
    rows = panels["confirm"][:13]
    result = verify_range(fixed, rows, panels["held"])
    ref = Fraction(sum(limits)) * 2 / 3
    x = [bl.Totals(*(sum(v.elapsed[m]) for m in (0, a, b, a | b)), ref) for v in rows]
    for j in (0, 500):
        result[str(j)] = {
            "jobs": sum(t.direct(j) for t in x),
            "free": sum(t.feasible(j, free_time=True) for t in x),
        }
        if any(t.direct(j) != t.feasible(j) for t in x):
            raise ArithmeticError("Invalid job identity")
    result["profile"] = {
        "installed": float(median(t.installed / ref for t in x)),
        "both": float(median(t.both / ref for t in x)),
        "skew": float(median((t.second - t.first) / (2 * ref) for t in x)),
        "gap": float(median(t.gap / ref for t in x)),
        "residual": float(median(t.residual / ref for t in x)),
        "abs_residual": float(median(abs(t.residual) / ref for t in x)),
    }
    return result


def alternatives(panels, target, rank):
    policies = pc.proposals(panels["pilot"], target, rank)
    plan = dd.plan(panels["pilot"], target, rank)
    if not policies:
        if plan is not None:
            raise ValueError("Nomination mismatch")
        return {}
    records = {}
    for name, path in policies.items():
        run = pc.schedule(path)
        row = {
            "cost": run.cost,
            "n": run.n,
            "k": run.k,
            "choices": list(path),
            "issued": False,
            "supported": False,
        }
        if path:
            conf = pc.Counts(panels["confirm"][: run.n], target, run.arms)
            held = pc.Counts(panels["held"], target, run.arms)
            row["issued"] = conf.confirms(path, run.k, GUARDS)
            row["supported"] = row["issued"] and held.confirms(path, 17, GUARDS)
            if name == "boundary":
                data = verify_range(plan, panels["confirm"], panels["held"])
                if data["issued"] != row["issued"] or data["supported"] != row["supported"]:
                    raise ValueError("Exhaustive and compact procedures disagree")
                if plan.design.n != run.n or plan.cost != run.cost:
                    raise ValueError("Unequal execution costs")
                row.update(data)
        records[name] = row
    return records


def measure(item, c):
    s = item["spec"]
    history, panels = blockset(item["log"], c)
    chart = monitor.Stream.from_records(history)
    alert, refs = monitors([(sum(v.durations), *v.durations) for v in history], chart)
    limits = tuple(1.5 * x for x in refs[1:])
    valid = alert is not None and not s["control"] and alert >= s["change"]
    rec = {
        "first": alert,
        "monitor": alert + 1 if alert is not None else len(history),
        "timely": valid,
        "early": alert is not None and not valid,
        "silent": alert is None,
        "limits": limits,
        "exact": False,
        "rank": [],
        "alternatives": {},
    }
    if not s["control"]:
        rec["known"] = known(s, limits, panels)
    if valid:
        prefix = monitor.Stream.from_records(history[: alert + 1])
        rank = prefix.rank(alert)
        if rank != chart.rank(alert):
            raise ValueError("The ranking used a future input")
        rec.update(
            rank=list(rank),
            delay=alert - s["change"],
            exact={1 << v for v in rank[:2]} == set(versions(s)[:2]),
        )
        target = minimal.Target(limits, rank[:2])
        rec["alternatives"] = alternatives(panels, target, rank)
    return rec


def summarize(rows):
    out = {}
    for field in ("timely", "early", "silent", "exact", "monitor"):
        out[field] = sum(v[field] for v in rows)
    delays = [r["delay"] for r in rows if r["timely"]]
    out["median_delay"] = median(delays) if delays else None
    out["nominated"] = sum(bool(v["alternatives"]) for v in rows)
    out["methods"] = {}
    for name in METHODS:
        data = [r["alternatives"].get(name, {}) for r in rows]
        out["methods"][name] = {
            "issued": sum(v.get("issued", False) for v in data),
            "supported": sum(v.get("supported", False) for v in data),
            "calls": sum(
                v["alternatives"].get(name, {}).get("cost", 21 if v["timely"] else 0) for v in rows
            ),
        }
    for key in ("known", "boundary"):
        rules = [
            r.get("known", {}) if key == "known" else r["alternatives"].get("boundary", {})
            for r in rows
        ]
        group = out[key] = {}
        for field in ("anchor", "issued", "supported", "covers_five", "kept_five", "kept_end"):
            group[field] = sum(z.get(field, False) for z in rules)
            group["cross_" + field] = sum(z.get(field, False) and z["crossing_map"] for z in rules)
        group["loss"] = sum(r.get("best", {}).get("loss", 0) for r in rules)
    if rows and "known" in rows[0]:
        out["realized"] = {
            k: median(row["known"]["profile"][k] for row in rows)
            for k in rows[0]["known"]["profile"]
        }
        for k in ("0", "500"):
            out[k] = {z: sum(r["known"][k][z] for r in rows) for z in ("jobs", "free")}
    return out


def compare(records, c):
    groups = {}
    for r in records:
        label = setting(r["spec"])
        by = groups.setdefault(label, {})
        i = r["spec"]["pair"]
        if i in by:
            raise ValueError("Repeated index pair")
        by[i] = r[c]
    if len(groups) != 7 or any(set(g) != set(range(28)) for g in groups.values()):
        raise ValueError("Missing index pair")
    result = {k: summarize(list(v.values())) for k, v in sorted(groups.items())}
    comparisons = {}
    for method in ("boundary", "known"):
        for endpoint in ("supported", "kept_five", "kept_end"):
            outcomes = Counter()
            ids = []
            for i in range(28):
                kept = []
                for a in ("base", "benefit"):
                    rec = groups[a + "/balanced"][i]
                    w = (
                        rec.get("known")
                        if method == "known"
                        else rec["alternatives"].get(method, {})
                    )
                    kept.append(bool(w.get("crossing_map") and w[endpoint]))
                tag = {
                    (False, False): "neither",
                    (False, True): "gain",
                    (True, False): "loss",
                    (True, True): "both",
                }[tuple(kept)]
                outcomes[tag] += 1
                ids.append(tag)
            comparisons[method + "/" + endpoint] = {"ids": ids, "count": dict(outcomes)}
    return {"groups": result, "paired": comparisons}


def run(out, verify):
    records = []
    charges = Counter()
    for item in trial.stream(out):
        spec = item["spec"]
        for tag, _, order, _ in item["log"]:
            charges[tag] += len(order)
        records.append({"spec": spec, **{key: measure(item, j) for j, key in enumerate(CLOCKS)}})
    detail = out / "audit.jsonl.gz"
    summary = out / "study.json"
    report = {
        "physical": dict(charges),
        "flagged": sum(bool(r["spec"]["flags"]) for r in records),
        "flags": dict(Counter(v for r in records for v in r["spec"]["flags"])),
        **{k: compare(records, k) for k in CLOCKS},
    }
    for key in CLOCKS:
        print(key, report[key]["paired"]["boundary/kept_five"]["count"])
        for s, r in report[key]["groups"].items():
            print(
                s,
                "timely",
                r["timely"],
                "proposals",
                r["nominated"],
                "held",
                r["boundary"]["supported"],
                "cross",
                r["boundary"]["cross_supported"],
                "five",
                r["boundary"]["cross_kept_five"],
                "informed",
                r["known"]["kept_five"],
            )
    raw = "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        for r in records
    ).encode()
    if verify:
        if json.loads(summary.read_text()) != report or gzip.decompress(detail.read_bytes()) != raw:
            raise ValueError("Changed profile result")
    else:
        with detail.open("xb") as f:
            f.write(gzip.compress(raw, mtime=0))
        with summary.open("x") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=trial.ROOT)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    run(a.out, a.verify)
