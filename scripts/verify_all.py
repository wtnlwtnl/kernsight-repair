"""Reconstruct paper statistics offline. Does not import, run or download benchmark code."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from numbers import Real
from pathlib import Path

import pandas as pd

from kernsight.metrics import paired_bootstrap

ROOT = Path(__file__).resolve().parents[1]
REPLAY = {
    "jobs": "replay_jobs",
    "factorial": "factorial",
    "published": "published_timings",
    "packages": "replay_packages",
    "history": "replay_history",
    "reports": "replay_reports",
    "django": "django_trial",
    "workloads": "workload_trial",
    "landscape": "landscape_trial",
    "brotli": "brotli_table",
    "mixed": "mixed_releases",
    "monitors": "calibrate_jobs",
    "pipelines": "linked_jobs",
    "processes": "process_trial",
}


def same(got, expected, key="result"):
    """Compare complete trees. Allow only CSV roundoff in floating point fields."""
    if isinstance(expected, dict) and isinstance(got, dict):
        if got.keys() != expected.keys():
            raise ValueError(f"{key} fields changed by {got.keys() ^ expected.keys()}")
        for k in expected:
            same(got[k], expected[k], f"{key}.{k}")
        return
    if isinstance(expected, list) and isinstance(got, list) and len(expected) == len(got):
        for i, (a, b) in enumerate(zip(got, expected)):
            same(a, b, f"{key}[{i}]")
        return
    if isinstance(expected, Real) and isinstance(got, Real):
        if math.isfinite(got) and math.isclose(got, expected, rel_tol=1e-12, abs_tol=1e-12):
            return
    elif got == expected:
        return
    raise ValueError(f"{key} expected {expected!r}, got {got!r}")


def subset(row, expected, name):
    same(row, {k: expected[k] for k in row}, name)


def read(root, name):
    return json.loads((root / (name + ".json")).read_text(encoding="utf8"))


def units(root, name):
    return pd.read_csv(root / "units" / (name + ".csv.gz"), dtype={"method": str}, low_memory=False)


def consistency(t, name):
    if (
        t.event.isna().any()
        or t.event.duplicated().any()
        or not t.detected.isin([True, False]).all()
        or not t.right1.between(0, 1).all()
        or not t.right3.between(0, 1).all()
        or (t.right1 > t.right3).any()
        or (t.right3 > t.detected).any()
    ):
        raise ValueError(f"{name} repeated, missing or invalid units")


def host_metrics(t, stats, name):
    consistency(t, name)
    if not t.detected.eq(t.delay.notna()).all() or not (t.delay.dropna() >= 0).all():
        raise ValueError(f"Invalid delay for {name}")
    n, h, a = len(t), int(t.detected.sum()), stats["alarms"]
    if a < h:
        raise ValueError(f"Fewer alerts than detections for {name}")
    primary = t.label_benchmark_recommendation.isin(["primary", "primary_weighted"])
    metrics = {
        "events": n,
        "matched": h,
        "precision": h / max(a, 1),
        "recall": h / n,
        "f1": 2 * h / (n + a),
        "exact_rate": (t.delay == 0).mean(),
        "single_min_recall": t.loc[t.length == 1, "detected"].mean(),
        "within_one_rate": (t.delay <= 1).mean(),
        "primary_n": primary.sum(),
        "primary_yield1": t.loc[primary, "right1"].mean(),
        "macro_yield1": t.groupby("root_metric").right1.mean().mean(),
    }
    for k in (1, 3):
        right = t["right" + str(k)].sum()
        metrics["yield" + str(k)] = right / n
        metrics["hit" + str(k)] = right / h if h else None
    subset(metrics, stats, name)


def check_hosts(root):
    data = units(root, "amtrace")
    a = read(root, "amtrace")
    base = data[data.method == "full"].reset_index(drop=True)
    fixed = [
        "event",
        "host",
        "length",
        "root_metric",
        "label_benchmark_recommendation",
        "first_correct",
        "first_hit",
        "reported_before_end",
        "overlap",
        "overlap_one",
    ]
    same(read(root, "ablation")["full"], a["methods"]["full"], "ablation.full")
    same(set(data.method), set(a["paired_full_minus"]) | {"full"}, "paired designs")
    for method, t in data.groupby("method"):
        t = t.reset_index(drop=True)
        if not base[fixed].equals(t[fixed]) or (t.delay >= t.length).any():
            raise ValueError(f"Inconsistent host events for {method}")
        host_metrics(t, a["methods"][method], method)
        if method != "full":
            paired = {k: paired_bootstrap(base[k], t[k], base.host) for k in ["detected", "right1"]}
            same(paired, a["paired_full_minus"][method], "contrast." + method)
    legacy = read(root, "legacy")
    for key, col in [
        ("overlap", "overlap"),
        ("overlap_one", "overlap_one"),
        ("strict", "first_hit"),
    ]:
        row = legacy[key]
        tp = base[col].sum()
        p = row["hit_segments"] / legacy["alarms"]
        r = tp / len(base)
        if key != "overlap":
            same(row["hit_segments"], tp, key + ".hit_segments")
        subset({"p": p, "r": r, "hit_events": tp, "f1": 2 * p * r / (p + r)}, row, key)
    subset(
        {
            "events": len(base),
            "strict_correct": base.first_correct.sum(),
            "strict_yield1": base.first_correct.mean(),
            "correct_if_segment_finishes_within_event": base.reported_before_end.sum(),
            "conditional_report_hit1": legacy["correct_reports"] / legacy["reports"],
            "paired_full_minus_legacy": paired_bootstrap(
                base.right1, base.first_correct, base.host
            ),
        },
        legacy,
        "legacy",
    )
    print(f"Reconstructed host outcomes for {len(base)} events across {base.host.nunique()} hosts")
    return base


def external(root):
    for name in ("dejavu", "nezha"):
        data = units(root, name)
        doc = read(root, name)
        keys = ["dataset", "method"] if name == "dejavu" else ["system", "clock", "method"]
        covered = set()
        for group, t in data.groupby(keys):
            consistency(t, str(group))
            dataset, method = group[0], group[-1]
            view = "methods" if name == "dejavu" else group[1]
            r = doc[dataset][view][method]
            covered.add((dataset, view, method))
            h, n, a = t.detected.sum(), len(t), r["alarms"]
            if h > a:
                raise ValueError("Impossible number of continuous-stream detections")
            metrics = {
                "events": n,
                "hits": h,
                "f1": 2 * h / (n + a),
                "precision": h / max(1, a),
                "recall": h / n,
            }
            for k in ("1", "3"):
                credit = t["right" + k].sum()
                metrics.update(
                    {
                        "correct" + k: credit,
                        "yield" + k: credit / n,
                        "hit" + k: credit / h if h else None,
                    }
                )
            subset(metrics, r, ".".join(group))
        tags = ["methods"] if name == "dejavu" else ["dev", "source", "dev_numeric"]
        same(covered, {(d, k, m) for d, v in doc.items() for k in tags for m in v[k]}, name)
        print(f"Checked {len(data)} method-event observations for {name}")
    t = units(root, "traces")
    if t.duplicated(["method", "event"]).any() or not t.groupby("event").size().eq(4).all():
        raise ValueError("Mismatched trace attribution cases")
    sums = {}
    for k, by in (
        ("all", ["method"]),
        ("by_day", ["app", "day", "method"]),
        ("by_type", ["app", "type", "method"]),
        ("by_split", ["split", "network", "method"]),
    ):
        groups = t.groupby(by)
        v = groups[["top1", "top3", "evidence"]].sum()
        v["n"] = groups.size()
        sums[k] = v.reset_index().to_dict(orient="records")
    same(sums, read(root, "traces"), "trace attribution")
    print(f"Checked {t.event.nunique()} trace comparisons")


def check_extra(root, base):
    from kernsight.persistent import diagnostics

    result = read(root, "persistent")
    data = units(root, "persistent")
    expected = {"base", "state", "retuned", "0.05", "0.1", "0.2", "common-rank"}
    same(set(data.method), expected, "persistent strategies")
    same(set(result["methods"]), expected, "persistent results")
    a = read(root, "amtrace")
    subset(result["methods"]["base"], a["methods"]["full"], "repeat onset")
    durations = pd.cut(
        base.length, [0, 1, 5, 15, float("inf")], labels=["one", "2-5", "6-15", "16+"]
    )
    same(result["validation"]["base"]["rule"], a["methods"]["full"]["selection"], "onset rule")
    val = result["validation"]
    for b in ["retuned", "0.05", "0.1", "0.2"]:
        if val[b]["f1"] < val["base"]["f1"] or val[b]["alarms"] > val["base"]["alarms"] * (
            1 + (0.1 if b == "retuned" else float(b))
        ):
            raise ValueError(f"Invalid validation budget at {b}")
    shifts = {}
    for name, t in data.groupby("method"):
        t = t.reset_index(drop=True)
        if not base[["host", "event"]].equals(t[["host", "event"]]) or not (
            (t.duration == durations).all() and not (t.delay >= base.length).any()
        ):
            raise ValueError(f"Changed events in {name}")
        t = t.join(base[["length", "root_metric", "label_benchmark_recommendation"]])
        host_metrics(t, result["methods"][name], name)
        shifts[name] = diagnostics(t, base, t.host, durations)
        if name == "base" and not base[["right1", "right3", "delay", "detected"]].equals(
            t[["right1", "right3", "delay", "detected"]]
        ):
            raise ValueError("Onset observations changed between repeated evaluations")
        lost = (base.detected & (~t.detected | (t.delay > base.delay))).any()
        changed = ((base.delay == 0) & (t.right1 != base.right1)).any()
        if name not in ("state", "retuned") and (lost or changed):
            raise ValueError("A fast alarm was lost")
    same(shifts, result["detail"], "persistence by duration")
    selected = data.query("method=='0.1'").reset_index(drop=True)
    same_rank = data.query("method=='common-rank'").reset_index(drop=True)
    if not selected[["detected", "delay"]].equals(same_rank[["detected", "delay"]]):
        raise ValueError("Ranker control changed the alarm")
    print(f"Checked {len(data)} host-method outcomes including all duration strata")


def check_budget(root, base):
    from kernsight.budget import CAPS, ledger_stats
    from kernsight.persistent import diagnostics

    doc = read(root, "budget")
    data = units(root, "budget")
    ledger = units(root, "budget-alarms")
    expected = {"base", "clip", *map(str, CAPS)}
    same(set(data.method), expected, "capped strategies")
    same(set(doc["methods"]), expected, "capped methods")
    same(ledger_stats(ledger), doc["cost"], "alert prefixes")
    val = read(root, "persistent")["validation"]["base"]
    same(set(doc["validation"]), set(map(str, CAPS)), "caps")
    for key, entry in doc["validation"].items():
        if (entry["alarms"] - val["alarms"]) * 100 > int(key) * val["alarms"] or entry["f1"] < val[
            "f1"
        ]:
            raise ValueError(f"Invalid capped validation budget at {key}")
    durations = pd.cut(
        base.length, [0, 1, 5, 15, float("inf")], labels=["one", "2-5", "6-15", "16+"]
    )
    shifts = {}
    for name, t in data.groupby("method"):
        t = t.reset_index(drop=True)
        if (
            not base[["host", "event"]].equals(t[["host", "event"]])
            or (t.delay >= base.length).any()
        ):
            raise ValueError(f"Changed units at {name}")
        if (base.detected & (~t.detected | (t.delay > base.delay))).any() or (
            (base.delay == 0) & (t.right1 != base.right1)
        ).any():
            raise ValueError("A primary alarm was lost")
        if name == "base":
            cols = ["detected", "delay", "right1", "right3"]
            if not base[cols].equals(t[cols]):
                raise ValueError("Base decisions changed")
        stats = doc["methods"][name]
        same(stats["alarms"], ledger.method.eq(name).sum(), name + " alarm totals")
        host_metrics(
            t.join(base[["length", "root_metric", "label_benchmark_recommendation"]]), stats, name
        )
        shifts[name] = diagnostics(t, base, t.host, durations)
    same(shifts, doc["detail"], "capped strata")
    print(f"Verified {len(ledger)} alarm prefixes and all duration groups")


def check_kube(root):
    from kernsight.kubewatch import reduce_events

    results = reduce_events(units(root, "kubewatch-events"), units(root, "kubewatch-series"))
    same(results, read(root, "kubewatch")["results"], "KubeWatch")
    print("Checked KubeWatch events, evaluation windows and false alarm rates")


def check_propagation(root):
    from kernsight.propagation_study import rebuild

    for d in ("propagation", "unmarked"):
        path = root / d
        same(rebuild(path / "evidence"), read(path, "propagation"), d)
    print("Reconstructed held-out types and chronological first alarms for both cohorts")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument("--verbose", action="store_true", help="Also print the underlying study tables")
    args = p.parse_args()
    root = args.results.resolve(strict=True)
    base = check_hosts(root)
    check_extra(root, base)
    check_budget(root, base)
    check_kube(root)
    check_propagation(root)
    external(root)
    steps = [
        ("study", "--results", root),
        ("gate_audit",),
        ("scoped_gates",),
        ("ci_timeouts",),
        ("ctest_study", "--out", root / "ctest", "--paused", "power", "copy", "--verify"),
        ("chainer_study", "--out", root / "chainer", "--index", root / "index", "--verify"),
        ("retained_study", "--root", root, "--out", root / "retained-index", "--verify"),
        (
            "priority_study",
            "--cohort",
            "gems",
            "--out",
            root / "priority",
            "--results",
            root,
            "--verify",
        ),
        (
            "neutral_study",
            "--cohort",
            "gems",
            "--out",
            root / "neutral",
            "--results",
            root,
            "--verify",
        ),
        (
            "immediate_study",
            "--cohort",
            "gems",
            "--out",
            root / "immediate",
            "--results",
            root,
            "--verify",
        ),
        (
            "order_range_study",
            "--cohort",
            "gems",
            "--out",
            root / "order-range",
            "--results",
            root,
            "--verify",
        ),
        ("gem_study", "--out", root / "gems", "--language", root / "language", "--verify"),
        ("plan_choice_study", "--root", root, "--out", root / "plan-choices", "--verify"),
        ("flag_images_study", "--out", root / "flag-images", "--verify"),
        ("plan_study", "--root", root, "--out", root / "plan-pilot", "--verify"),
        ("stage_study", "--root", root, "--out", root / "stage-pilot", "--verify"),
        ("late_study", "--root", root, "--out", root / "late-steps", "--verify"),
        ("counter_study", "--root", root, "--out", root / "counters", "--verify"),
        ("counter_study", "--root", root, "--out", root / "counters", "--sql", "--verify"),
        ("counter_scale", "--out", root / "counters", "--verify"),
        ("balance_sql_study", "--out", root / "balance-sql", "--verify"),
        ("copy_study", "--out", root / "copy-phases", "--verify"),
        ("locality_study", "--root", root, "--out", root / "locality", "--verify"),
        ("flag_study", "--out", root / "flag-runs", "--verify"),
        ("balance_study", "--root", root, "--out", root / "balance", "--verify"),
        ("batch_intervals", "--out", root / "batch", "--verify"),
        ("batch_images", "--out", root / "batch", "--results", root, "--verify"),
        ("neutral_images_study", "--out", root / "neutral-images", "--verify"),
        (
            "immediate_study",
            "--cohort",
            "neutral-images",
            "--out",
            root / "immediate",
            "--results",
            root,
            "--verify",
        ),
        ("batch_law", "--out", root / "batch", "--results", root, "--verify"),
        ("batch_study", "--out", root / "batch", "--verify"),
        ("serial_package_audit", "--results", root, "--verify"),
        (
            "priority_study",
            "--cohort",
            "serial-packages",
            "--out",
            root / "priority",
            "--results",
            root,
            "--verify",
        ),
        (
            "neutral_study",
            "--cohort",
            "serial-packages",
            "--out",
            root / "neutral",
            "--results",
            root,
            "--verify",
        ),
        (
            "immediate_study",
            "--cohort",
            "serial-packages",
            "--out",
            root / "immediate",
            "--results",
            root,
            "--verify",
        ),
        (
            "order_range_study",
            "--cohort",
            "serial-packages",
            "--out",
            root / "order-range",
            "--results",
            root,
            "--verify",
        ),
        ("serial_packages_study", "--out", root / "serial-packages", "--results", root, "--verify"),
        ("timeout_framing", "--results", root, "--out", root / "timeout-framing", "--verify"),
        (
            "immediate_study",
            "--cohort",
            "serial-images",
            "--out",
            root / "immediate",
            "--results",
            root,
            "--verify",
        ),
        (
            "immediate_study",
            "--cohort",
            "shadow",
            "--out",
            root / "immediate",
            "--results",
            root,
            "--verify",
        ),
        ("immediate_proof", "--out", root / "immediate", "--verify"),
        ("neutral_proof", "--out", root / "neutral", "--verify"),
        ("neutral_tree", "--out", root / "neutral", "--verify"),
        ("neutral_audit", "--out", root / "neutral", "--verify"),
        (
            "neutral_study",
            "--cohort",
            "serial-images",
            "--results",
            root,
            "--out",
            root / "neutral",
            "--verify",
        ),
        (
            "neutral_study",
            "--cohort",
            "shadow",
            "--results",
            root,
            "--out",
            root / "neutral",
            "--verify",
        ),
        ("cppperf_data", "--out", root / "cppperf", "--verify"),
        ("cppperf_study", "--out", root / "cppperf", "--verify"),
        ("cppperf_audit", "--out", root / "cppperf", "--verify"),
        ("priority_proof", "--out", root / "priority", "--verify"),
        (
            "priority_study",
            "--results",
            root,
            "--cohort",
            "order-game",
            "--out",
            root / "priority",
            "--verify",
        ),
        (
            "priority_study",
            "--results",
            root,
            "--cohort",
            "serial-images",
            "--out",
            root / "priority",
            "--verify",
        ),
        (
            "stream_scope",
            "--out",
            root / "stream-scope",
            "--language",
            root / "language",
            "--verify",
        ),
        ("language_study", "--out", root / "language", "--verify"),
        ("language_tests", "--out", root / "language", "--verify"),
        (
            "order_range_study",
            "--out",
            root / "order-range",
            "--results",
            root,
            "--cohort",
            "order-game",
            "--verify",
        ),
        (
            "order_range_study",
            "--out",
            root / "order-range",
            "--results",
            root,
            "--cohort",
            "serial-images",
            "--verify",
        ),
        ("shadow_proof", "--out", root / "shadow", "--verify"),
        ("shadow_study", "--out", root / "shadow", "--verify"),
        ("serial_images_study", "--out", root / "serial-images", "--verify"),
        ("order_range_proof", "--out", root / "order-range", "--verify"),
        ("order_bounds", "--out", root / "order-game", "--verify"),
        ("order_study", "--out", root / "order-game", "--verify"),
        ("downstream_study", "--out", root / "downstream", "--root", root, "--verify"),
        ("serial_proof", "--out", root / "serial", "--verify"),
        ("key_layout", "--root", root / "dbregress", "--out", root / "guarded", "--verify"),
        ("guarded_build", "--root", root / "dbregress", "--out", root / "guarded", "--verify"),
        ("guarded_tests", "--root", root / "dbregress", "--out", root / "guarded", "--verify"),
        ("guarded_queries", "--root", root / "dbregress", "--out", root / "guarded", "--verify"),
        ("guarded_options", "--root", root / "dbregress", "--out", root / "guarded", "--verify"),
        ("guarded_study", "--root", root / "dbregress", "--out", root / "guarded", "--verify"),
        ("dbregress_fixture", "--out", root / "dbregress", "--verify"),
        ("bipec_grid_study", "--root", root, "--out", root / "bipec-grid", "--verify"),
        ("dbregress_study", "--out", root / "dbregress", "--verify"),
        ("dbregress_tests", "--out", root / "dbregress", "--verify"),
        ("dbregress_scope", "--out", root / "dbregress", "--verify"),
        ("dbregress_behavior", "--out", root / "dbregress", "--verify"),
        ("dbregress_examples", "--out", root / "dbregress", "--verify"),
        ("dbregress_decisions", "--out", root / "dbregress", "--verify"),
        ("ttmde_study", "--out", root / "ttmde", "--verify"),
        ("carryover_study", "--root", root, "--out", root / "carryover", "--verify"),
        ("self_study", "--root", root, "--out", root / "self", "--verify"),
        ("rank_order", "--out", root / "rank-live", "--verify"),
        ("rank_live", "--out", root / "rank-live", "--verify"),
        ("rank_noise", "--out", root / "rank", "--verify"),
        ("rank_study", "--out", root / "rank", "--root", root, "--verify"),
        (
            "workflow_pairs",
            "--base",
            root / "workflow-validation",
            "--out",
            root / "workflow-pairs",
            "--verify",
        ),
        ("headroom_points", "--out", root / "headroom", "--verify"),
        ("lab_cost", "--out", root / "lab-cost", "--verify"),
        ("headroom_study", "--out", root / "headroom", "--verify"),
        *(
            (
                "scale_study",
                "--panel",
                panel,
                "--root",
                root,
                "--out",
                root / folder,
                *option,
                "--verify",
            )
            for panel in ("routines", "stress", "dbregress", "language")
            for folder, option in (("scale", ()), ("scale-parts", ("--parts",)))
        ),
        ("fedora_select", "--out", root / "fedora", "--verify"),
        (
            "fedora_study",
            "--out",
            root / "fedora",
            "--live",
            root / "live",
            "--refresh",
            root / "refresh",
            "--verify",
        ),
        ("assignment_study", "--root", root, "--out", root / "assignment", "--verify"),
        ("legacy_speed", "--out", root / "legacy-speed", "--verify"),
        ("legacy_pairs", "--out", root / "legacy-speed", "--verify"),
        ("bipec_study", "--root", root, "--out", root / "bipec", "--verify"),
        ("mongo_study", "--root", root / "mongo", "--out", root / "mongo", "--verify"),
        (
            "ghrun_panel",
            "--history",
            root / "workflow-history",
            "--out",
            root / "observed-timeouts",
            "--verify",
        ),
        (
            "workflow_validation",
            "--history",
            root / "workflow-history",
            "--out",
            root / "workflow-validation",
            "--verify",
        ),
        ("proj_study", "--out", root / "proj", "--verify"),
        ("workflow_history", "--out", root / "workflow-history", "--verify"),
        (
            "workflow_examples",
            "--history",
            root / "workflow-history",
            "--out",
            root / "workflow-history",
            "--verify",
        ),
        ("pairing_study", "--root", root, "--out", root / "pairing", "--verify"),
        ("bench_data", "--out", root / "bench", "--verify"),
        ("bench_study", "--inputs", root / "bench", "--out", root / "bench", "--verify"),
        ("bench_omit", "--bench", root / "bench", "--out", root / "bench-omit", "--verify"),
        ("compare_sets", "--out", root / "mixed", "--verify"),
        ("search_trial", "--out", root / "mixed", "--verify"),
        ("monitor_study", "--out", root / "monitors", "--verify"),
        ("forecast_study", "--root", root, "--verify"),
        ("window_study", "--root", root, "--source", "mixed", "--verify"),
        ("window_study", "--root", root, "--source", "catalog", "--verify"),
        ("catalog_study", "--out", root / "catalog", "--verify"),
        ("path_study", "--out", root / "paths", "--verify"),
        ("operation_study", "--out", root / "operations", "--verify"),
        ("engine_study", "--out", root / "engine", "--verify"),
        ("suite_study", "--out", root / "suite", "--verify"),
        ("suite_order_study", "--out", root / "suite-order", "--suite", root / "suite", "--verify"),
        (
            "preparation_study",
            "--out",
            root / "preparation",
            "--engine",
            root / "engine",
            "--verify",
        ),
        ("duck_study", "--out", root / "duck", "--verify"),
        ("grouping_study", "--out", root / "grouping", "--catalog", root / "catalog", "--verify"),
        ("schedule_study", "--out", root / "schedule", "--paths", root / "paths", "--verify"),
        ("context_study", "--out", root / "context", "--catalog", root / "catalog", "--verify"),
        ("support_study", "--root", root, "--verify"),
        ("structure_study", "--root", root, "--out", root / "structure", "--verify"),
        ("pivotal_study", "--out", root / "wide", "--verify"),
        ("fixture_study", "--out", root / "fixtures", "--reports", root / "reports", "--verify"),
        ("index_study", "--out", root / "index", "--verify"),
        ("full_setup", "--out", root / "full-setup", "--index", root / "index", "--verify"),
        ("lookup_study", "--out", root / "lookup", "--verify"),
        ("refresh_study", "--out", root / "refresh", "--lookup", root / "lookup", "--verify"),
        ("live_study", "--out", root / "live", "--refresh", root / "refresh", "--verify"),
        ("imaging_study", "--out", root / "imaging", "--verify"),
        ("question_study", "--root", root, "--out", root / "questions", "--verify"),
        ("waiver_study", "--root", root, "--out", root / "waivers", "--verify"),
        ("ordering_study", "--root", root, "--out", root / "ordering", "--verify"),
        ("physical_study", "--out", root / "physical", "--imaging", root / "imaging", "--verify"),
        (
            "interleave_study",
            "--out",
            root / "interleaving",
            "--physical",
            root / "physical",
            "--verify",
        ),
        (
            "redraw_study",
            "--root",
            root,
            "--source",
            "physical",
            "--out",
            root / "redraw",
            "--verify",
        ),
        (
            "redraw_study",
            "--root",
            root,
            "--source",
            "schedule",
            "--out",
            root / "redraw",
            "--verify",
        ),
        ("split_study", "--root", root, "--out", root / "split", "--verify"),
        ("remaining_study", "--root", root, "--out", root / "remaining", "--verify"),
        ("remaining_budget", "--root", root, "--out", root / "remaining-budget", "--verify"),
        ("window_votes", "--root", root, "--out", root / "window-votes", "--verify"),
        ("consistency", "--root", root, "--verify"),
        ("alarm_rules", "--root", root, "--out", root / "alarm-rules", "--verify"),
        ("range_example", "--root", root, "--verify"),
        ("deadline_example", "--root", root, "--verify"),
        ("power_study", "--root", root, "--verify"),
        ("range_external", "--source", root / "workloads", "--out", root / "workloads", "--verify"),
        ("brotli_review", "--out", root / "brotli", "--verify"),
        ("family_study", "--root", root, "--source", "brotli", "--verify"),
        ("propagation_audit", "--root", root, "--verify"),
        ("clock_study", "--root", root, "--verify"),
        ("paired_study", "--root", root),
        ("response_windows", "--results", root),
        ("check_evidence", "--results", root),
        ("loop_trial", "--out", root / "loop", "--history", root / "history", "--verify"),
        ("fix_trial", "--out", root / "fixes", "--history", root / "history", "--verify"),
        ("forms_trial", "--out", root / "forms", "--django", root / "django", "--verify"),
        ("grade_external", "--source", root / "workloads", "--out", root / "workloads", "--verify"),
        (
            "isolated_trial",
            "--out",
            root / "isolated",
            "--forms",
            root / "forms",
            "--django",
            root / "django",
            "--verify",
        ),
        ("package_panel", "--out", root / "packages", "--verify"),
    ]
    steps += [
        (script, "--root", root, "--source", source, "--verify")
        for source in ("mixed", "pipelines")
        for script in ("pilot_study", "grade_study", "family_study")
    ]
    steps += [
        ("family_external", "--source", root, "--root", root, "--study", key, "--verify")
        for key in ("workloads", "landscape")
    ]
    steps += [
        ("replication_study", "--root", root, "--source", source, "--verify")
        for source in ("discovery", "original", "one")
    ]
    steps += [
        ("range_study", "--root", root, "--source", source, "--verify")
        for source in ("discovery", "original", "one", "pipelines", "brotli")
    ]
    steps += [
        ("otava_study", "--root", root, "--out", root / "otava", "--source", name, "--verify")
        for name in ("discovery", "original", "one", "paths")
    ]
    steps += [
        (
            "deadline_study",
            "--root",
            root,
            "--out",
            root / "deadlines",
            "--source",
            name,
            "--verify",
        )
        for name in ("discovery", "original", "one", "pipelines", "catalog", "paths", "duck")
    ]
    steps += [
        ("wide_study", "--root", root, "--out", root / "wide", "--source", name, "--verify")
        for name in ("discovery", "paths", "imaging")
    ]
    steps += [
        ("policy_study", "--root", root, "--out", root / "policies", "--source", name, "--verify")
        for name in ("discovery", "original", "one", "catalog", "paths", "duck", "engine")
    ]
    steps += [
        (
            "deadline_cost",
            "--root",
            root,
            "--out",
            root / "deadline-cost",
            "--source",
            name,
            "--verify",
        )
        for name in (
            "discovery",
            "original",
            "one",
            "pipelines",
            "catalog",
            "paths",
            "duck",
            "engine",
        )
    ]
    steps += [(name, "--out", root / subdir, "--verify") for subdir, name in REPLAY.items()]
    for step, *flags in steps:
        result = subprocess.run(
            [sys.executable, ROOT / "scripts" / (step + ".py"), *flags],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        if result.returncode or args.verbose:
            print(result.stdout.strip())
        result.check_returncode()
        print(f"Verified {step}", flush=True)
    print("Passed all offline evidence checks. No new timings, training, or raw input validation.")


if __name__ == "__main__":
    main()
