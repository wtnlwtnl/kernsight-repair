"""Read-only, prefix-by-prefix review of a conditional rollback in a two- or three-stage job."""

from __future__ import annotations

import hashlib
import json

from . import deadlines as dd
from . import inspection as io
from . import jobs, minimal, pilot, ranges, scope

VERSION = "stage-rule-v1"


def labels(mask):
    return "".join(c for j, c in enumerate(io.LABELS) if mask & (1 << j)) or "none"


def protected(text, d):
    if text == "none":
        return 0
    if text == "all":
        return (1 << d) - 1
    if not text or len(set(text)) != len(text) or set(text) - set(io.LABELS[:d]):
        raise ValueError("Use all, none or distinct stage letters")
    return sum(1 << io.LABELS.index(c) for c in text)


def validate(path, needed):
    outcomes = {m: {} for m in needed}
    for key, name, before, after in scope.records(path, scope.CHECKS):
        if name not in io.ARMS or not scope.flag(before):
            raise ValueError("Each test must pass on the current binding")
        m = io.ARMS.index(name)
        if m not in needed or key in outcomes[m]:
            raise ValueError("Duplicate test or check on an unrequested action")
        outcomes[m][key] = scope.flag(after)
    if not all(outcomes.values()) or len({frozenset(t) for t in outcomes.values()}) != 1:
        raise ValueError("Need the same nonempty check list on every requested binding")
    return outcomes


def certificate(panel, k, level):
    if level < 0:
        return None
    rule = panel.rule
    r = max(0, level - 1)
    goals = range(rule.all + 1) if level else (rule.all,)
    votes = {}
    for d in goals:
        m = rule.lookup(d)
        h = panel.hits(m, d, r)
        misses = {io.ARMS[a]: panel.misses(a, d, r) for a in pilot.subsets(m) if a != m}
        if not panel.good[m] or h < k or min(misses.values(), default=k) < k:
            raise ValueError("The proposed assignment lacks the required votes")
        votes[labels(d)] = {
            "action": io.ARMS[m],
            "valid_hits": h,
            "proper_subset_valid_misses": misses,
        }
    mapping = {
        "applicability": io.box(level),
        "conditions_at_extremes": votes,
    }
    if level >= 1 and rule.single_gate:
        mapping["decisive_stage"] = labels(rule.single_gate)
    return mapping


def review(
    history,
    *,
    d=3,
    blocks=None,
    checks=None,
    pin=None,
    protect="all",
    radius_bp=0,
    explain=False,
    roster=None,
    draw=None,
    full_budget=False,
):
    """Do not return a recommendation without all checks. No operation changes software."""
    if type(radius_bp) is not int or not 0 <= radius_bp <= ranges.GAIN:
        raise ValueError("Request a symmetric radius between 0 and 2000 basis points")
    if (roster is None) != (draw is None):
        raise ValueError("Provide both the request roster and the saved draw path")
    if type(full_budget) is not bool or (full_budget and roster is None):
        raise ValueError("Full budget is an option for a fixed roster only")
    selected = protected(protect, d)
    onset = io.alarm(history, d)
    if onset is None:
        if blocks or checks or pin or roster:
            raise ValueError("No alarm for this history")
        return {"status": "no_alarm", "warmup": jobs.WARM, "modified_software": False}
    context = [VERSION, d, onset]
    if roster is not None:
        from . import roster as sampling

        requests = sampling.load(roster)
        context.extend([sampling.VERSION, requests])
        if full_budget:
            context.append("full_budget")
    payload = json.dumps(context, sort_keys=True).encode()
    ident = hashlib.sha256(payload).hexdigest()
    if pin is not None and pin != ident:
        raise ValueError("Prefix or contract changed")
    onset.pop("prefix")
    rank = tuple(io.LABELS.index(x) for x in onset["ranking"])
    limits = minimal.Target(tuple(onset["limits_ns"]), rank[:2])
    report = {
        "protocol": VERSION,
        "plan_sha256": ident,
        "alarm": onset,
        "modified_software": False,
        "requested": {"stages": labels(selected), "radius_basis_points": radius_bp},
        "observed_executions": 0,
        "next_arms": [],
        "check_arms": [],
        "review_candidate": None,
    }
    screen, fresh = [], []
    fixed = None
    need = (0, *pilot.family(rank))
    for x in io.observations(blocks, d) if blocks else ():
        if not need or set(x.order) != set(need):
            raise ValueError("Supply only the required actions, once each, before the horizon")
        report["observed_executions"] += len(need)
        if len(screen) < 3:
            screen.append(x)
            if len(screen) == 3:
                fixed = dd.plan(screen, limits, rank)
                if fixed is None:
                    need = ()
                else:
                    need = fixed.arms
                    horizon = (80 - fixed.screening) // len(need) if full_budget else fixed.design.n
                    report["frozen_pilot"] = {
                        "all_stages": io.ARMS[fixed.rule.default],
                        "first_matching_subset_of": [
                            {"stages": labels(g), "action": io.ARMS[m]} for g, m in fixed.rule.cases
                        ],
                        "requests": horizon,
                        "votes_per_condition": fixed.design.k,
                    }
        else:
            fresh.append(x)
            if len(fresh) == horizon:
                need = ()
    if roster is not None:
        if not fixed:
            raise ValueError("Start a fixed roster only after three eligible pilot rows")
        if need and checks:
            raise ValueError("Only supply checks after a completed, positive trial")
        trial, record = sampling.draw_once(ident, requests, draw, screen, fixed, fresh, horizon)
        report["finite_roster"] = record
        report["frozen_pilot"]["votes_per_condition"] = trial.k
        if not trial.possible:
            report["status"] = "insufficient_roster"
            return report
        if need:
            report["next_request"] = record["requests"][len(fresh)]
    if need or not fixed:
        if checks:
            raise ValueError("Only supply checks after a completed, positive trial")
        report["status"] = "no_nominee" if not need else "confirm" if fixed else "pilot"
        report["next_arms"] = [io.ARMS[m] for m in need]
        return report

    flags = dict.fromkeys(fixed.arms, True)
    k = report["frozen_pilot"]["votes_per_condition"]

    def confirm():
        if roster is None:
            return fixed.confirm(fresh, flags)
        cost = fixed.screening + len(fixed.arms) * horizon
        if len(fresh) != horizon or cost > 80:
            raise ValueError("Unexpected roster horizon")
        return dd.Report(fixed.rule, dd.Panel(fixed, fresh, flags).level(k), cost)

    timing = confirm()
    if timing.cost != report["observed_executions"]:
        raise ValueError("Incomplete trial")
    if timing.level < 0:
        if checks:
            raise ValueError("No eligible action")
        report["status"] = (
            "invalid_output"
            if any(not x.valid[fixed.rule.default] for x in fresh)
            else "insufficient"
        )
        return report
    needed = timing.rule.outputs if timing.level else {timing.rule.default}
    report["timing_level"] = timing.level
    if not checks:
        report["status"] = "needs_checks"
        report["check_arms"] = [io.ARMS[m] for m in sorted(needed)]
        return report
    tested = validate(checks, needed)
    flags.update({m: all(data.values()) for m, data in tested.items()})
    report["checks"] = {
        io.ARMS[m]: {"count": len(t), "lost": sorted(key for key, ok in t.items() if not ok)}
        for m, t in sorted(tested.items())
    }
    decision = confirm()
    report["certificate"] = certificate(dd.Panel(fixed, fresh, flags), k, decision.level)
    action = decision.recommend(selected, radius_bp)
    report["review_candidate"] = io.ARMS[action] if action else None
    if explain:
        from .explain import explain as describe

        report["explanation"] = describe(
            decision, selected, stages=io.LABELS[:d], edits=io.LABELS[:d], radius_bp=radius_bp
        )
    if not flags[fixed.rule.default]:
        report["status"] = "behavior_loss"
    elif timing.level != decision.level:
        report["status"] = "branch_veto_anchor_only"
    elif not action:
        report["status"] = "outside_report"
    else:
        report["status"] = "review_candidate"
    return report
