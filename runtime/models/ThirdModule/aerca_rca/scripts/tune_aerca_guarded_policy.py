# -*- coding: utf-8 -*-
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


MODULE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VAL_RUN_DIR = MODULE_ROOT / "outputs" / "validation" / "score_generation_default"
DEFAULT_OUTPUT_DIR = MODULE_ROOT / "outputs" / "experiments" / "subgroup_guarded" / "policy_search"


COMPONENT_PRESETS = {
    "current": {"residual": 0.45, "deviation": 0.25, "upstream": 0.20, "early": 0.10},
    "residual_deviation": {"residual": 0.50, "deviation": 0.50, "upstream": 0.00, "early": 0.00},
    "deviation_heavy": {"residual": 0.20, "deviation": 0.55, "upstream": 0.15, "early": 0.10},
    "no_upstream": {"residual": 0.50, "deviation": 0.35, "upstream": 0.00, "early": 0.15},
    "late_safe": {"residual": 0.50, "deviation": 0.30, "upstream": 0.20, "early": 0.00},
}

PROTECT_PRESETS = {
    "none": set(),
    "freq_socket_latency": {"freq_ratio", "socket_latency_skew"},
    "freq_socket_latency_mpki": {"freq_ratio", "socket_latency_skew", "mpki"},
    "freq_socket_latency_mpki_memlat": {"freq_ratio", "socket_latency_skew", "mpki", "mem_latency_avg_ns"},
    "freq_socket_latency_contention_roots": {
        "freq_ratio",
        "socket_latency_skew",
        "mpki",
        "mem_latency_avg_ns",
        "mem_bw_total_mibs",
    },
}

TOP1_BLEND_OVERRIDES = {
    "mem_latency_avg_ns": 0.40,
    "mpki": 0.75,
    "cpi": 0.70,
    "socket_bw_skew": 1.00,
    "ipc": 0.95,
    "mem_bw_total_mibs": 0.95,
}


def _split_metrics(value):
    if value is None or pd.isna(value):
        return []
    out = []
    seen = set()
    for item in str(value).split("|"):
        metric = item.strip()
        if metric and metric not in seen:
            seen.add(metric)
            out.append(metric)
    return out


def _parse_scores(value):
    if value is None or pd.isna(value) or str(value).strip() == "":
        return {}
    try:
        raw = json.loads(str(value))
    except json.JSONDecodeError:
        return {}
    out = {}
    if not isinstance(raw, dict):
        return out
    for key, val in raw.items():
        try:
            score = float(val)
        except (TypeError, ValueError):
            continue
        if math.isfinite(score):
            out[str(key)] = score
    return out


def _normalize(values):
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return arr
    finite = np.isfinite(arr)
    if not finite.any():
        return np.zeros_like(arr)
    arr = np.where(finite, arr, 0.0)
    lo = float(arr.min())
    hi = float(arr.max())
    if abs(hi - lo) < 1e-12:
        return np.ones_like(arr) if hi > 0 else np.zeros_like(arr)
    return (arr - lo) / (hi - lo)


def _rank_of_true(root_metric, metrics):
    root = str(root_metric)
    for idx, metric in enumerate(metrics, start=1):
        if str(metric) == root:
            return idx
    return None


def _metric_values(rank):
    return {
        "hit_at_1": 1.0 if rank == 1 else 0.0,
        "hit_at_3": 1.0 if rank is not None and rank <= 3 else 0.0,
        "hit_at_5": 1.0 if rank is not None and rank <= 5 else 0.0,
        "mrr": (1.0 / rank) if rank is not None else 0.0,
        "ndcg_at_5": (1.0 / math.log2(rank + 1)) if rank is not None and rank <= 5 else 0.0,
    }


def _summarize(records, top_col):
    ok = [r for r in records if r["status"] == "ok"]
    ranks = [_rank_of_true(r["root_metric"], r[top_col]) for r in ok]
    out = {}
    for k in (1, 3, 5):
        vals = [1.0 if rank is not None and rank <= k else 0.0 for rank in ranks]
        out[f"hit_at_{k}"] = float(np.mean(vals)) if vals else None
    rr = [1.0 / rank if rank is not None else 0.0 for rank in ranks]
    ndcg5 = [1.0 / math.log2(rank + 1) if rank is not None and rank <= 5 else 0.0 for rank in ranks]
    out["mrr"] = float(np.mean(rr)) if rr else None
    out["ndcg_at_5"] = float(np.mean(ndcg5)) if ndcg5 else None
    out["events_ok"] = len(ok)
    return out


def _transition_summary(records):
    out = {
        "rank_improved": 0,
        "rank_degraded": 0,
        "rank_unchanged": 0,
        "hit1_gained": 0,
        "hit1_lost": 0,
        "hit3_gained": 0,
        "hit3_lost": 0,
        "hit5_gained": 0,
        "hit5_lost": 0,
    }
    for r in records:
        if r["status"] != "ok":
            continue
        before = _rank_of_true(r["root_metric"], r["pyrca_top_metrics"])
        after = _rank_of_true(r["root_metric"], r["candidate_top_metrics"])
        before_eff = before if before is not None else 10**9
        after_eff = after if after is not None else 10**9
        if after_eff < before_eff:
            out["rank_improved"] += 1
        elif after_eff > before_eff:
            out["rank_degraded"] += 1
        else:
            out["rank_unchanged"] += 1
        for k in (1, 3, 5):
            before_hit = before is not None and before <= k
            after_hit = after is not None and after <= k
            if after_hit and not before_hit:
                out[f"hit{k}_gained"] += 1
            elif before_hit and not after_hit:
                out[f"hit{k}_lost"] += 1
    return out


def _summarize_root_types(records, top_col, root_types):
    out = {}
    for root_type in root_types:
        sub = [r for r in records if r["status"] == "ok" and r["root_type"] == root_type]
        out[root_type] = _summarize(sub, top_col) if sub else {}
    return out


def _build_records(topk_path, scores_path):
    topk = pd.read_csv(topk_path, dtype={"event_id": "string", "node_id": "string"})
    scores = pd.read_csv(scores_path, dtype={"event_id": "string", "node_id": "string"})
    score_groups = {
        str(event_id): group.copy()
        for event_id, group in scores.groupby(scores["event_id"].astype(str), sort=False)
    }

    records = []
    for row in topk.itertuples(index=False):
        event_id = str(row.event_id)
        pyrca_order = _split_metrics(getattr(row, "pyrca_top_metrics", ""))
        base = {
            "event_id": event_id,
            "node_id": str(row.node_id),
            "status": str(getattr(row, "status", "")),
            "root_metric": str(getattr(row, "root_metric", "")),
            "root_type": str(getattr(row, "root_type", "")),
            "pyrca_top_metrics": pyrca_order,
            "candidate_top_metrics": pyrca_order[:5],
            "pyrca_top1": pyrca_order[0] if pyrca_order else "",
            "pyrca_top1_margin": float(getattr(row, "pyrca_top1_margin", 0.0) or 0.0),
            "metric_rows": [],
        }
        group = score_groups.get(event_id)
        if group is not None and not group.empty:
            metric_rows = []
            for item in group.itertuples(index=False):
                metric_rows.append(
                    {
                        "metric": str(item.metric_name),
                        "residual": float(item.residual_score),
                        "deviation": float(item.deviation_score),
                        "upstream": float(item.upstream_score),
                        "early": float(item.early_score),
                        "pyrca": float(item.pyrca_score),
                    }
                )
            base["metric_rows"] = metric_rows
            metrics = [x["metric"] for x in metric_rows]
            base["metric_set"] = set(metrics)
            base["component_norms"] = {
                name: dict(zip(metrics, _normalize([x[name] for x in metric_rows])))
                for name in ("residual", "deviation", "upstream", "early", "pyrca")
            }
        else:
            base["metric_set"] = set()
            base["component_norms"] = {}
        records.append(base)
    return records


def _score_event(record, config, top_k):
    metric_rows = record["metric_rows"]
    pyrca_order = [m for m in record["pyrca_top_metrics"] if m in record["metric_set"]]
    if record["status"] != "ok" or not metric_rows or not pyrca_order:
        return record["pyrca_top_metrics"][:top_k], {}

    metrics = [x["metric"] for x in metric_rows]
    components = record["component_norms"]
    weight_sum = max(1e-12, sum(config[f"{name}_weight"] for name in ("residual", "deviation", "upstream", "early")))
    aerca = {}
    for metric in metrics:
        aerca[metric] = (
            config["residual_weight"] / weight_sum * components["residual"].get(metric, 0.0)
            + config["deviation_weight"] / weight_sum * components["deviation"].get(metric, 0.0)
            + config["upstream_weight"] / weight_sum * components["upstream"].get(metric, 0.0)
            + config["early_weight"] / weight_sum * components["early"].get(metric, 0.0)
        )
    event_blend = config["aerca_blend"]
    if config["blend_mode"] == "legacy_top1_overrides":
        event_blend = TOP1_BLEND_OVERRIDES.get(record["pyrca_top1"], event_blend)

    final = {
        metric: event_blend * aerca.get(metric, 0.0)
        + (1.0 - event_blend) * components["pyrca"].get(metric, 0.0)
        for metric in metrics
    }

    pyrca_top1 = pyrca_order[0]
    if pyrca_top1 in config["protect_metrics"] and record["pyrca_top1_margin"] >= config["protect_margin"]:
        ordered = list(pyrca_order)
        ordered.extend(metric for metric in sorted(metrics, key=lambda m: (-final[m], m)) if metric not in ordered)
        return ordered[:top_k], {metric: float(final.get(metric, 0.0)) for metric in ordered[:top_k]}

    protected_count = min(max(config["preserve_pyrca_topn"], 1), top_k, len(pyrca_order))
    protected = pyrca_order[:protected_count]
    protected_ranked = sorted(protected, key=lambda m: (-final.get(m, 0.0), pyrca_order.index(m)))
    challenger = protected_ranked[0] if protected_ranked else pyrca_top1
    if challenger != pyrca_top1:
        advantage = final.get(challenger, 0.0) - final.get(pyrca_top1, 0.0)
        if advantage < config["min_rerank_score_advantage"]:
            protected_ranked = [pyrca_top1] + [m for m in protected_ranked if m != pyrca_top1]

    ordered = list(protected_ranked)
    ordered.extend(metric for metric in pyrca_order if metric not in ordered)
    ordered.extend(metric for metric in sorted(metrics, key=lambda m: (-final[m], m)) if metric not in ordered)
    return ordered[:top_k], {metric: float(final.get(metric, 0.0)) for metric in ordered[:top_k]}


def _evaluate_config(records, config, top_k, baseline):
    evaluated = []
    for record in records:
        out = dict(record)
        top_metrics, scores = _score_event(record, config, top_k)
        out["candidate_top_metrics"] = top_metrics
        out["candidate_scores"] = scores
        evaluated.append(out)
    after = _summarize(evaluated, "candidate_top_metrics")
    delta = {
        key: None if baseline.get(key) is None or after.get(key) is None else after[key] - baseline[key]
        for key in ("hit_at_1", "hit_at_3", "hit_at_5", "mrr", "ndcg_at_5")
    }
    transitions = _transition_summary(evaluated)
    root_types = ("LLC_CONTENTION", "MEM_BW_CONTENTION")
    before_groups = _summarize_root_types(evaluated, "pyrca_top_metrics", root_types)
    after_groups = _summarize_root_types(evaluated, "candidate_top_metrics", root_types)
    group_deltas = {}
    for root_type in root_types:
        before = before_groups.get(root_type, {})
        group_after = after_groups.get(root_type, {})
        for metric in ("hit_at_1", "mrr", "ndcg_at_5"):
            key = f"{root_type.lower()}_{metric}_delta"
            group_deltas[key] = (
                None
                if before.get(metric) is None or group_after.get(metric) is None
                else group_after[metric] - before[metric]
            )
        group_deltas[f"{root_type.lower()}_hit_at_1_after"] = group_after.get("hit_at_1")
    return after, delta, transitions, group_deltas


def _config_grid():
    component_names = ("current",)
    for component_name in component_names:
        component_weights = COMPONENT_PRESETS[component_name]
        for blend_mode in ("uniform", "legacy_top1_overrides"):
            for blend in (0.50, 0.65):
                for preserve_topn in (2, 3):
                    for min_advantage in (0.03, 0.05, 0.08, 0.12, 0.18):
                        for protect_name, protect_metrics in PROTECT_PRESETS.items():
                            for protect_margin in (0.00, 0.08):
                                config = {
                                    "component_preset": component_name,
                                    "blend_mode": blend_mode,
                                    "aerca_blend": blend,
                                    "preserve_pyrca_topn": preserve_topn,
                                    "min_rerank_score_advantage": min_advantage,
                                    "protect_preset": protect_name,
                                    "protect_metrics": protect_metrics,
                                    "protect_margin": protect_margin,
                                    "residual_weight": component_weights["residual"],
                                    "deviation_weight": component_weights["deviation"],
                                    "upstream_weight": component_weights["upstream"],
                                    "early_weight": component_weights["early"],
                                }
                                yield config


def _objective(row):
    valid = row["delta_hit_at_3"] >= -1e-12 and row["delta_hit_at_5"] >= -1e-12
    llc_ok = row["llc_contention_hit_at_1_delta"] >= -0.01
    mem_ok = row["mem_bw_contention_hit_at_1_delta"] >= -0.01
    return (
        1 if valid else 0,
        1 if llc_ok else 0,
        1 if mem_ok else 0,
        row["llc_contention_hit_at_1_delta"] + row["mem_bw_contention_hit_at_1_delta"],
        row["after_hit_at_1"],
        row["after_mrr"],
        row["after_ndcg_at_5"],
        row["delta_hit_at_3"],
        row["delta_hit_at_5"],
        -row["hit1_lost"],
    )


def _jsonable_config(config):
    out = {k: v for k, v in config.items() if k != "protect_metrics"}
    out["protect_metrics"] = sorted(config["protect_metrics"])
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--val-run-dir", type=Path, default=DEFAULT_VAL_RUN_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = _build_records(args.val_run_dir / "root_metric_topk_final.csv", args.val_run_dir / "aerca_root_scores.csv")
    baseline = _summarize(records, "pyrca_top_metrics")

    rows = []
    best = None
    for config in _config_grid():
        after, delta, transitions, group_deltas = _evaluate_config(records, config, args.top_k, baseline)
        row = {
            **{f"after_{k}": v for k, v in after.items()},
            **{f"delta_{k}": v for k, v in delta.items()},
            **transitions,
            **group_deltas,
            **{k: v for k, v in _jsonable_config(config).items() if k != "protect_metrics"},
            "protect_metrics": "|".join(sorted(config["protect_metrics"])),
        }
        rows.append(row)
        if best is None or _objective(row) > _objective(best):
            best = row

    tuning = pd.DataFrame(rows)
    tuning = tuning.sort_values(
        by=["after_hit_at_1", "after_mrr", "after_ndcg_at_5", "delta_hit_at_3", "delta_hit_at_5"],
        ascending=[False, False, False, False, False],
    ).reset_index(drop=True)
    tuning.to_csv(args.output_dir / "val_tuning_results.csv", index=False)

    selected = dict(best)
    selected_config = {
        "component_preset": selected["component_preset"],
        "blend_mode": selected["blend_mode"],
        "aerca_blend": selected["aerca_blend"],
        "top1_blend_overrides": TOP1_BLEND_OVERRIDES if selected["blend_mode"] == "legacy_top1_overrides" else {},
        "preserve_pyrca_topn": int(selected["preserve_pyrca_topn"]),
        "min_rerank_score_advantage": selected["min_rerank_score_advantage"],
        "protect_preset": selected["protect_preset"],
        "protect_metrics": _split_metrics(selected["protect_metrics"]),
        "protect_margin": selected["protect_margin"],
        "weights": {
            "residual": selected["residual_weight"],
            "deviation": selected["deviation_weight"],
            "upstream": selected["upstream_weight"],
            "early": selected["early_weight"],
        },
    }
    summary = {
        "selection_split": "val",
        "test_used_for_selection": False,
        "baseline_pyrca": baseline,
        "selected_config": selected_config,
        "selected_val_metrics": {
            "hit_at_1": selected["after_hit_at_1"],
            "hit_at_3": selected["after_hit_at_3"],
            "hit_at_5": selected["after_hit_at_5"],
            "mrr": selected["after_mrr"],
            "ndcg_at_5": selected["after_ndcg_at_5"],
        },
        "selected_delta": {
            "hit_at_1": selected["delta_hit_at_1"],
            "hit_at_3": selected["delta_hit_at_3"],
            "hit_at_5": selected["delta_hit_at_5"],
            "mrr": selected["delta_mrr"],
            "ndcg_at_5": selected["delta_ndcg_at_5"],
        },
        "selected_transitions": {
            "rank_improved": int(selected["rank_improved"]),
            "rank_degraded": int(selected["rank_degraded"]),
            "rank_unchanged": int(selected["rank_unchanged"]),
            "hit1_gained": int(selected["hit1_gained"]),
            "hit1_lost": int(selected["hit1_lost"]),
            "hit3_gained": int(selected["hit3_gained"]),
            "hit3_lost": int(selected["hit3_lost"]),
            "hit5_gained": int(selected["hit5_gained"]),
            "hit5_lost": int(selected["hit5_lost"]),
        },
        "selected_validation_subgroup_deltas": {
            "llc_contention_hit_at_1_delta": selected["llc_contention_hit_at_1_delta"],
            "mem_bw_contention_hit_at_1_delta": selected["mem_bw_contention_hit_at_1_delta"],
            "llc_contention_mrr_delta": selected["llc_contention_mrr_delta"],
            "mem_bw_contention_mrr_delta": selected["mem_bw_contention_mrr_delta"],
        },
        "search_space": {
            "component_presets": COMPONENT_PRESETS,
            "protect_presets": {k: sorted(v) for k, v in PROTECT_PRESETS.items()},
            "blend_mode": ["uniform", "legacy_top1_overrides"],
            "top1_blend_overrides_candidate": TOP1_BLEND_OVERRIDES,
            "aerca_blend": [0.50, 0.65],
            "preserve_pyrca_topn": [2, 3],
            "min_rerank_score_advantage": [0.03, 0.05, 0.08, 0.12, 0.18],
            "protect_margin": [0.00, 0.08],
        },
        "label_leakage_guard": {
            "test_rows_loaded": False,
            "label_fields_used_for_scoring": [],
            "label_fields_used_for_validation_selection_objective": ["root_metric", "root_type"],
            "label_fields_used_for_diagnostics_only": [],
            "note": "The selected policy is chosen on validation metrics and validation root-type subgroup constraints only. Root type is not used by the runtime policy.",
        },
    }
    with (args.output_dir / "selected_config.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
