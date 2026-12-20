"""Independent checks for the fixed-call randomized index intervention."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb
from pathlib import Path
from statistics import median
from types import SimpleNamespace

import order_range_study as check
import retained_trial as trial
from deadline_reference import Reference

from kernsight import balance, order_range, pilot
from kernsight import deadlines as dd

NAMES = tuple(f"{g}/{k}" for g in trial.GROUPS for k in trial.KINDS)
PRIMARY = "pool/rule"


def mixture(gains, losses):
    """Exact integral over lambda in [0,1]. Supports adaptive histories."""
    if not all(type(k) is int and k >= 0 for k in (gains, losses)):
        raise ValueError("Use actual discordance counts")
    n = gains + losses
    score = Fraction(sum(comb(n + 1, k) for k in range(gains + 1)), (n + 1) * comb(n, gains))
    # A second evaluation expands (2-u)^g u^l with u=1-lambda.
    direct = sum(
        Fraction((-1) ** k * 2 ** (gains - k) * comb(gains, k), k + losses + 1)
        for k in range(gains + 1)
    )
    if score != direct:
        raise ValueError("Mixture integral failed its exact check")
    return score


def correct_map(rule, a, b):
    """Require the right two statuses, with a stable tie-break on neither."""
    empty = rule.lookup(0)
    if rule.default != a | b or empty not in (a, b):
        return False
    return all(rule.lookup(j) == ((j & (a | b)) or empty) for j in range(1 << rule.width))


def monitor(run):
    """Independent reconstruction from all 16 baselines and the visible prefix."""
    times = [r.times(-1) for r in run.prior]
    baseline = [Fraction(median(x)) for x in zip(*times, strict=True)]
    if tuple(b * Fraction(3, 2) for b in baseline) != run.limits():
        raise ValueError("Changed reference")

    def pressure(values):
        return max(
            Fraction(4, 5) * sum(values) / sum(baseline),
            *(Fraction(2, 3) * x / y for x, y in zip(values, baseline, strict=True)),
        )

    signals = []
    stop = None
    for j, v in enumerate(run.history, 1):
        signals.append(pressure(v.times(0)) > max(1, pressure(v.times(-1))))
        if sum(signals[-8:]) == 8 or (j >= 11 and sum(signals[-11:]) >= 10):
            stop = j
            break
    if stop != run.alarm or len(run.history) != (stop or 24):
        raise ValueError("Different first signal or position")


def supported_at(plan, rows):
    """Assessment endpoints via all bit masks on both measured orders."""
    if len(rows) != 32:
        raise ValueError("Use all 32 assessment requests")
    metrics, _ = check.scores(plan, rows, trial.GUARDS)
    ref = Reference(plan, rows, trial.GUARDS)
    end = metrics["separate"]
    for t in {0, 500, max(0, end), min(2000, end + 1)}:
        if ref.check(17, t) != (end >= t):
            raise ValueError("Different assessment findings")
    return end


def confirmation(run, key):
    report = run.reports[key]
    nom = report.nominal
    plan = run.ready[key]
    fresh = [v.block() for v in run.confirm[plan.rule.default]]
    stats, scores = check.scores(plan, fresh, trial.GUARDS)
    if not stats["valid"] or stats["k0"] != nom.minimum or scores != list(report.scores):
        raise ValueError("Different clause counts")
    k, op = nom.design.average, nom.design.opposite
    enumeration = Reference(plan, fresh, trial.GUARDS)
    if (nom.level >= 1) != enumeration.check(k) or (nom.level >= 2) != enumeration.check(op):
        raise ValueError("Different issue decision")
    # Enumerate the full tested grid with independently computed row slacks.
    maximum = 0
    if nom.level:
        for step, cutoff in order_range.grid(run.alarm, nom.design.columns):
            for point in range(step, 2001, step):
                if sum(value >= point for value in scores) < cutoff:
                    break
                maximum = max(maximum, point)
    if maximum != report.radius_bp:
        raise ValueError("Different issued endpoint")
    return {
        "minimum": nom.minimum,
        "cutoff": k,
        "opposite": nom.level >= 2,
        "issued": nom.level >= 1,
        "radius": maximum,
    }


def alternative(run, key, cache):
    result = {
        "pilot": key in run.nominated,
        "confirmed": key in run.ready,
        "calls": 21 * int(run.active) + 52 * int(key in run.ready),
    }
    if key not in run.nominated:
        return result
    plan = run.nominated[key]
    rule = plan.rule
    a, b = trial.ab(run.s)
    result.update(
        anchor=rule.default, cases=[list(v) for v in rule.cases], crossing=correct_map(rule, a, b)
    )
    if key not in run.ready:
        return result
    if rule not in cache:
        cache[rule] = [
            supported_at(plan, [v.block() for v in view]) for view in run.held[rule.default]
        ]
    sides = cache[rule]
    result.update(confirmation(run, key))
    ok = result["issued"] and min(sides) >= 0
    through = ok and min(min(sides), result["radius"]) >= 500
    result.update(
        assessment=sides,
        supported=ok,
        five=through,
        at_end=ok and min(sides) >= result["radius"],
        supported_crossing=ok and result["crossing"],
        endpoint=through and result["crossing"],
    )
    return result


def mechanism(run, clock):
    a, b = trial.ab(run.s)
    c = 7 ^ (a | b)
    rule = dd.Rule(3, a | b, ((a | c, a), (b | c, b)))
    frozen = SimpleNamespace(
        rule=rule, limits=run.limits(clock), tokens=frozenset(), arms=(0, *pilot.subsets(a | b))
    )
    result = []
    panels = run.held[a | b]
    if not all(
        l.token == r.token and l.order[0] == 0 and l.order == r.order[::-1]
        for l, r in zip(*panels, strict=True)
    ):
        raise ValueError("Mismatched order assessment")
    ref = Fraction(sum(run.reference(clock).twice), 2)
    for view in panels:
        held = [v.block(clock) for v in view]
        end = supported_at(frozen, held)
        data = [balance.Totals(*(sum(r.elapsed[m]) for m in (0, a, b, a | b)), ref) for r in held]
        stats = {
            "radius": end,
            "ratio": float(median(t.both / ref for t in data)),
            "error": float(median(abs(t.residual) / ref for t in data)),
            "gap": float(median(t.gap / ref for t in data)),
        }
        for bp in (0, 500):
            if any(
                t.direct(bp) != t.feasible(bp)
                or (t.direct(bp) and not t.feasible(bp, free_time=True))
                for t in data
            ):
                raise ValueError("Necessary bound violated")
            hits = [t for t in data if t.direct(bp)]
            if end >= bp:
                if len(hits) < 2:
                    raise ValueError("Missing both-singletons budget overlap")
                balance.witnesses(frozen, held, 17, bp)
            stats[str(bp)] = {
                "hits": len(hits),
                "below": sum(t.both < ref for t in hits),
                "free": sum(t.feasible(bp, free_time=True) for t in data),
                "restore": sum(t.feasible(bp, restore=True) for t in hits),
            }
        result.append(stats)
    return {
        "sides": result,
        "support": min(v["radius"] for v in result) >= 0,
        "five": min(v["radius"] for v in result) >= 500,
    }


def period(run, data):
    monitor(run)
    actual = Counter()
    for phase, t, arms, bit, values in data["log"]:
        actual[phase] += len(arms)
    s = run.s
    rec = {
        "treat": run.treatment,
        "first": run.alarm,
        "early": run.alarm is not None and not run.active,
        "timely": run.active,
        "silent": run.alarm is None,
        "rank": list(run.rank),
        "exact": run.active and {1 << i for i in run.rank[:2]} == set(trial.ab(s)),
        "calls": dict(actual),
    }
    if s["m"] == 24:
        if set(actual) != {"warm", "prior", "monitor"}:
            raise ValueError("Sham received a recommendation")
        return rec
    if (
        actual["pilot"] != 21 * run.active
        or actual["confirm"] != 52 * len(run.confirm)
        or actual["guard"] != 28
    ):
        raise ValueError("Excess calls")
    cache = {}
    rec["methods"] = {k: alternative(run, k, cache) for k in NAMES}
    for i, clock in enumerate(("wall", "thread")):
        rec[clock] = mechanism(run, i)
    return rec


def totals(rows, *, sham=False):
    counts = Counter()
    lag = []
    calls = Counter()
    for group, rec in rows:
        counts.update({k: rec[k] for k in ("early", "timely", "silent", "exact")})
        calls.update(rec["calls"])
        if rec["timely"]:
            lag.append(rec["first"] - group["m"])
    summary = {
        "n": len(rows),
        **dict(counts),
        "median_delay": median(lag) if lag else None,
        "physical": dict(calls),
    }
    if sham:
        return summary
    policies = {}
    for k in NAMES:
        tally = Counter()
        successful = Counter()
        for group, rec in rows:
            m = rec["methods"][k]
            tally.update(
                {
                    key: int(m.get(key, 0))
                    for key in (
                        "pilot",
                        "confirmed",
                        "calls",
                        "crossing",
                        "issued",
                        "opposite",
                        "supported",
                        "five",
                        "at_end",
                        "supported_crossing",
                        "endpoint",
                    )
                }
            )
            if m.get("endpoint"):
                successful[group["pair"]] += 1
        policies[k] = dict(tally) | {
            "unsupported": tally["issued"] - tally["supported"],
            "pairs_with_success": len(successful),
            "pairs_with_three": sum(n >= 3 for n in successful.values()),
        }
    summary["methods"] = policies
    for clock in ("wall", "thread"):
        diag = {}
        for name, eligible in (("all", rows), ("timely", [x for x in rows if x[1]["timely"]])):
            sides = [view for _, r in eligible for view in r[clock]["sides"]]
            diag[name] = {
                "n": len(eligible),
                "orders": len(sides),
                "supported": sum(r[clock]["support"] for _, r in eligible),
                "five": sum(r[clock]["five"] for _, r in eligible),
                "rows": 32 * len(sides),
                **{
                    f"median_{key}": median(v[key] for v in sides) if sides else None
                    for key in ("ratio", "error", "gap")
                },
                **{
                    b: {
                        k: sum(v[b][k] for v in sides) for k in ("hits", "below", "free", "restore")
                    }
                    for b in ("0", "500")
                },
            }
        summary[clock] = diag
    for name in ("supported", "endpoint", "five"):
        versus = {}
        for k in NAMES[1:]:
            counts = Counter()
            for _, r in rows:
                l, h = (bool(r["methods"][a].get(name)) for a in (PRIMARY, k))
                counts["both" if l and h else "gain" if l else "loss" if h else "neither"] += 1
            versus[k] = dict(counts)
        summary["vs_" + name] = versus
    return summary


def compare(matched):
    results = {}
    for key in (*NAMES, "wall", "thread"):
        for target in (
            ("endpoint", "supported_crossing", "supported", "five")
            if key in NAMES
            else ("support", "five")
        ):
            ids = defaultdict(list)
            for s, a, b in matched:
                y, x = (
                    bool(v["methods"][key].get(target)) if key in NAMES else v[key][target]
                    for v in (a, b)
                )
                ids["both" if y and x else "gain" if y else "loss" if x else "neither"].append(
                    s["index"]
                )
            results[f"{key}/{target}"] = {
                "counts": {k: len(v) for k, v in ids.items()},
                "ids": dict(ids),
            }
    return results


def aggregate(rows):
    sham = []
    matched = []
    physical = Counter()
    for row in rows:
        s = row["spec"]
        for p in row["results"]:
            physical.update(p["calls"])
        if s["m"] == 24:
            sham.append((s, row["results"][0]))
            continue
        a, b = sorted(row["results"], key=lambda r: not r["treat"])
        if a["treat"] is not True or b["treat"] is not False:
            raise ValueError("Missing paired treatment")
        matched.append((s, a, b))
    if (len(matched), len(sham)) != (112, 28) or len(
        {(s["pair"], s["m"]) for s, _, _ in matched}
    ) != 112:
        raise ValueError("Incomplete paired study")
    report = {
        "physical": dict(physical),
        "calls": physical.total(),
        "sham": totals(sham, sham=True),
    }
    for k, j in (("treatment", 1), ("control", 2)):
        group = [(v[0], v[j]) for v in matched]
        report[k] = totals(group)
        report[k]["onset"] = {
            str(m): totals([(s, r) for s, r in group if s["m"] == m]) for m in (0, 4, 8, 12)
        }
    report["matched"] = compare(matched)
    order = {}
    for yes in (True, False):
        items = [r for r in rows if r["results"][0]["treat"] is yes]
        group = [
            (s, a, b) for s, a, b in matched if s["index"] in {v["spec"]["index"] for v in items}
        ]
        order["treatment_first" if yes else "control_first"] = {
            "n": len(items),
            "primary": compare(group)[PRIMARY + "/endpoint"]["counts"],
        }
    summary = report["matched"][PRIMARY + "/endpoint"]["counts"]
    gains = summary.get("gain", 0)
    losses = summary.get("loss", 0)
    score = mixture(gains, losses)
    report["primary"] = {
        "gains": gains,
        "losses": losses,
        "E": str(score),
        "score": float(score),
        "bound": float(min(Fraction(1), 1 / score)),
        "order": order,
    }
    return report


def run(root, out, verify):
    rows = []
    for record, results in trial.stream(root, out):
        current = [period(v, d) for v, d in zip(results, record["periods"], strict=True)]
        rows.append({"spec": record["spec"], "results": current})
    report = aggregate(rows)
    ledger = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
        for r in rows
    )
    results = out / "study.json"
    detail = out / "audit.jsonl.gz"
    if verify:
        if (
            json.loads(results.read_text()) != report
            or gzip.decompress(detail.read_bytes()) != ledger
        ):
            raise ValueError("Retained-index replay changed")
    else:
        with results.open("x") as f:
            json.dump(report, f, allow_nan=False, indent=2, sort_keys=True)
            f.write("\n")
        with detail.open("xb") as f:
            f.write(gzip.compress(ledger, mtime=0))
    print(report["calls"], "physical calls", report["primary"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=trial.ROOT)
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    run(arg.root, arg.out, arg.verify)
