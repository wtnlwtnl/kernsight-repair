"""Detect, rank, probe, apply and verify a bounded local rollback."""

from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from .contrast import contrast
from .verification import POLICIES, Gate, Pair, check, choose
from .workload import (
    ACTIONS,
    PREVIOUS,
    RELEASE,
    STAGES,
    ExportService,
    make_request,
    patch,
    rollback_edit,
)


@dataclass(frozen=True)
class Scenario:
    name: str
    kind: str
    routes: tuple[str, ...]
    targets: tuple[str, ...]

    @property
    def repairable(self):
        return self.kind == "single"


SCENARIOS = (
    *(Scenario(key, "single", (key,), (key,)) for key in sorted(RELEASE)),
    Scenario("no-change", "normal", (), ()),
    Scenario("larger-report", "load", (), ()),
    Scenario("traffic-burst", "transient", (), ()),
    Scenario("padded-key", "contract", ("catalog.key",), ()),
    Scenario("unicode-space", "contract", ("render.space",), ()),
    Scenario("late-padded-key", "late", ("catalog.key",), ()),
    Scenario("two-stages", "joint", ("catalog.top", "render.json"), ()),
)


def request(sc, seed, size, time_from_change, phase="trace", index=0):
    """The workload generator is on the environment side of the decision boundary."""
    large = (sc.kind == "load" and time_from_change >= 0) or (
        sc.kind == "transient" and 0 <= time_from_change < 5
    )
    edge = (sc.kind == "contract" and phase in ("probe", "audit")) or (
        sc.kind == "late" and phase == "audit"
    )
    return make_request(sc.routes, seed, size, edge=edge and index % 4 == 1, load=large)


def monitor(records, warm=16):
    """First sustained change in wall and CPU time, then stage-level diagnosis."""
    times = np.asarray([m.features() for m in records], float)
    if len(times) < warm:
        raise ValueError("A stable reference is required")
    med = np.median(times[:warm], axis=0)
    mad = np.median(np.abs(times[:warm] - med), axis=0)
    limit = max(1.5 * med[0], med[0] + 6 * 1.4826 * mad[0])
    z = contrast(times, history=warm, horizons=(1, 2, 3), floor=0.05)
    high = (times[:, 0] > limit) & (z.persistence[:, 0] > 1) & (z.persistence[:, 4] > 1)
    high[:warm] = False
    alarm = np.flatnonzero(high[1:] & high[:-1]) + 1
    if not alarm.size:
        return None, [], float(limit)
    a = int(alarm[0])
    # Account for both absolute excess work and its consistency over possible onsets.
    growth = np.maximum(0, times[a - 1 : a + 1, 1:4].mean(0) - med[1:4])
    impact = growth * np.log1p(np.maximum(0, z.persistence[a, 1:4]))
    ranks = [STAGES[i] for i in np.argsort(-impact, kind="stable")]
    return a, ranks, float(limit)


def propose(stages, current, previous, budget=2):
    """Only edits in the observed release diff are eligible."""
    return [a for s in stages for a in ACTIONS[s] if a in current - previous][:budget]


def iter_pairs(service, batches, before, after, coins, *, committed=False):
    """Draw order after batch generation. Neither arm mutates the shared database."""
    for q in batches:
        edited_first = bool(coins.getrandbits(1))
        sample = {}
        for edited in (edited_first, not edited_first):
            config = (None if committed else after) if edited else before
            sample[edited] = service.measure(q, config)
        control, old = sample[False]
        treatment, new = sample[True]
        yield Pair(control.elapsed, treatment.elapsed, old == new, edited_first)


def measure_pairs(service, batches, before, after, coins, *, committed=False):
    return list(iter_pairs(service, batches, before, after, coins, committed=committed))


DEFAULT_GATE = Gate()


def episode(service, sc: Scenario, seed: int, gate: Gate = DEFAULT_GATE, *, trace=False):
    if gate.budget != 2:
        raise ValueError("This experiment uses exactly two proposals")
    rng = random.Random(seed)
    size = rng.choice((0.35, 0.65, 1.0, 1.25))
    change = rng.randint(20, 32)
    service.config = PREVIOUS
    # Preheat the process; warmup calls are not observations.
    for _ in range(4):
        service.measure(request(sc, rng.getrandbits(32), size, -1))
    records = []
    decision_ns = 0
    for i in range(change + 12):
        if i == change:
            service.config = RELEASE
        q = request(sc, rng.getrandbits(32), size, i - change)
        records.append(service.measure(q)[0])
        if len(records) >= 16:
            decision_start = time.perf_counter_ns()
            a, stages, limit = monitor(records)
            decision_ns += time.perf_counter_ns() - decision_start
            if a is not None:
                break
    early = a is not None and a < change
    before = service.config
    actions = propose(stages, before, PREVIOUS, gate.budget)
    probes = []
    audits = []
    probe_ms = []
    audit_ms = []
    detail = []
    # All policies use the same intervention outcomes for paired comparisons.
    # Log both candidates, even if the first would pass the deployed stopping rule.
    probe_batch = (
        [
            request(sc, rng.getrandbits(32), size, a - change + 1 + j, "probe", j)
            for j in range(gate.samples)
        ]
        if actions
        else []
    )
    for action in actions:
        after = rollback_edit(before, action)
        batches = probe_batch
        coin = random.Random(rng.getrandbits(64))
        start = time.perf_counter_ns()
        pairs = measure_pairs(service, batches, before, after, coin)
        ev = check(pairs, limit, gate)
        probe_ms.append((time.perf_counter_ns() - start) / 1e6)
        probes.append(ev)
        detail.append({"action": action, "probe": asdict(ev), "pairs": [asdict(p) for p in pairs]})
    decisions = {name: choose(name, probes, gate) for name in POLICIES}
    selected = decisions["verified"]
    status = "abstain"
    physical = before
    # Use distinct workload seeds for post-decision auditing. Run the selected
    # candidate last to prevent the live commit from contaminating other audits.
    check_order = sorted(range(len(actions)), key=lambda j: j == selected)
    audits = [None] * len(actions)
    audit_batch = (
        [
            request(sc, rng.getrandbits(32), size, a - change + gate.samples + 1 + j, "audit", j)
            for j in range(gate.samples)
        ]
        if actions
        else []
    )
    for i in check_order:
        action = actions[i]
        after = rollback_edit(before, action)
        batches = audit_batch
        coin = random.Random(rng.getrandbits(64))
        start = time.perf_counter_ns()

        def postcheck(i=i, batches=batches, after=after, coin=coin):
            pairs = measure_pairs(service, batches, before, after, coin, committed=i == selected)
            ev = check(pairs, limit, gate)
            audits[i] = ev
            detail[i].update(audit=asdict(ev), holdout_pairs=[asdict(p) for p in pairs])
            return ev.accepted

        if i == selected:
            kept = service.guarded_commit(before, action, postcheck)
            physical = service.config
            status = "kept" if kept else "rolled_back"
        else:
            postcheck()
        audit_ms.append((time.perf_counter_ns() - start) / 1e6)
    results = []
    for policy, i in decisions.items():
        edited = i is not None
        heldout = bool(edited and audits[i].accepted)
        valid = bool(edited and audits[i].valid)
        correct = bool(heldout and actions[i] in sc.targets)
        unnecessary = bool(edited and not correct)
        examined = 1 if policy == "top1" else (i + 1 if edited else len(actions))
        latency = 0 if policy == "blind" else sum(probe_ms[:examined])
        results.append(
            {
                "scenario": sc.name,
                "kind": sc.kind,
                "seed": seed,
                "size": size,
                "change": change,
                "alarm": a,
                "early": early,
                "delay": a - change if a is not None and not early else None,
                "stage": stages[0] if stages else None,
                "stage_ok": bool(
                    sc.repairable
                    and stages
                    and not early
                    and sc.targets[0].split(".")[0] == stages[0]
                ),
                "policy": policy,
                "action": actions[i] if edited else None,
                "repairable": sc.repairable,
                "applied": edited,
                "audit_pass": heldout,
                "wrong_or_unverified": unnecessary,
                "semantic_failure": edited and not valid,
                "success": correct,
                "probe_ms": latency,
                "pairs": 0 if policy == "blind" else gate.samples * min(len(actions), examined),
                "limit_ns": limit,
                "probe_gain": probes[i].median_gain if edited else None,
                "audit_gain": audits[i].median_gain if edited else None,
            }
        )
    record = {
        "scenario": sc.name,
        "seed": seed,
        "change": change,
        "alarm": a,
        "limit_ns": limit,
        "stages": stages,
        "probes": detail,
        "status": status,
        "patch": patch(before, physical),
        "decisions": decisions,
        "decision_ms": decision_ns / 1e6,
        "probe_ms": probe_ms,
        "audit_ms": audit_ms,
    }
    if trace:
        record["trace"] = [asdict(r) for r in records]
    return results, record


def summaries(t):
    def group(g):
        good = g[g.repairable]
        other = g[~g.repairable]
        accepted = g[g.applied]
        active = g[g.pairs > 0]
        return {
            "episodes": len(g),
            "single": len(good),
            "single_alarms": int(good.delay.notna().sum()),
            "stage_correct": int(good.stage_ok.sum()),
            "early": int(g.early.sum()),
            "accepted": int(g.applied.sum()),
            "abstained": int((~g.applied).sum()),
            "accepted_other": int(other.applied.sum()),
            "successes": int(g.success.sum()),
            "wrong_or_unverified": int(g.wrong_or_unverified.sum()),
            "semantic_failures": int(g.semantic_failure.sum()),
            "conditional_success": float(accepted.success.mean()) if len(accepted) else None,
            "single_yield": float(good.success.mean()) if len(good) else None,
            "median_audit_gain_success": float(g[g.success].audit_gain.median())
            if g.success.any()
            else None,
            "median_probe_ms": float(active.probe_ms.median()) if len(active) else None,
            "p95_probe_ms": float(active.probe_ms.quantile(0.95)) if len(active) else None,
            "pairs_total": int(g.pairs.sum()),
        }

    return {k: group(g) for k, g in t.groupby("policy")}


def run(out: Path, repeats=30, seed=50281, scenarios=SCENARIOS):
    """Run the logged policy and the counterfactual policy comparisons."""
    if repeats < 1 or not scenarios:
        raise ValueError("Need at least one trial")
    from .metrics import paired_bootstrap

    start = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    jobs = list(product(scenarios, range(repeats)))
    rng = random.Random(seed)
    rng.shuffle(jobs)
    service = ExportService()
    rows = []
    statuses = []
    sample = None
    try:
        with (out / "traces.jsonl").open("w") as traces:
            for ix, (sc, _) in enumerate(jobs):
                trial_seed = rng.getrandbits(52)
                result, record = episode(service, sc, trial_seed, trace=True)
                rows.extend(result)
                statuses.append(
                    {
                        "status": record["status"],
                        "setup": sc.name,
                        "decision_ms": record["decision_ms"],
                    }
                )
                traces.write(json.dumps(record, allow_nan=False) + "\n")
                if record["status"] == "kept" and sample is None:
                    sample = record
                if ix % 50 == 0:
                    print(ix + 1, len(jobs), sc.name, record["status"], flush=True)
    finally:
        service.close()
    t = pd.DataFrame(rows)
    t.to_csv(out / "trials.csv", index=False)
    actions = pd.DataFrame(statuses)
    info = {
        "seed": seed,
        "repeats": repeats,
        "gate": asdict(Gate()),
        "overall": summaries(t),
        "by_scenario": {k: summaries(g) for k, g in t.groupby("scenario")},
        "physical": actions.status.value_counts().to_dict(),
        "decision_ms_median": float(actions.decision_ms.median()),
        "seconds": time.perf_counter() - start,
    }
    if len(scenarios) > 1:
        delta = {}
        for outcome in ("success", "wrong_or_unverified"):
            base = t[t.repairable] if outcome == "success" else t
            if base.empty:
                continue
            v = base.pivot(index=["scenario", "seed"], columns="policy", values=outcome)
            delta[outcome] = {
                p: paired_bootstrap(v.verified, v[p], v.index.get_level_values("scenario"))
                for p in POLICIES
                if p != "verified"
            }
        info["paired_verified_minus"] = delta
    (out / "repair.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")
    if sample:
        (out / "example.json").write_text(json.dumps(sample, indent=2, allow_nan=False) + "\n")
        (out / "example.patch").write_text(sample["patch"])
    print(json.dumps(info["overall"]["verified"], indent=2))
    return info
