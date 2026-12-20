# -*- coding: utf-8 -*-
import argparse
from collections import Counter
import json
import math
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PIPELINE_ROOT / "outputs" / "pyrca_round2_eventop_val_tuned"

SIGNALS = ("raw", "deviation", "directional", "onset", "hgb")
SIGNAL_COLUMNS = {
    "raw": "pyrca_raw_scores_json",
    "deviation": "deviation_scores_json",
    "directional": "directional_deviation_scores_json",
    "onset": "onset_scores_json",
    "hgb": "hgb_root_candidate_scores_json",
}
METRIC_ALIASES = {
    "z_cpi": "cpi",
    "z_ipc": "ipc",
    "z_mpki": "mpki",
    "z_mem_bw_total_mibs": "mem_bw_total_mibs",
    "z_mem_latency_avg_ns": "mem_latency_avg_ns",
    "z_socket_latency_skew": "socket_latency_skew",
    "z_socket_bw_skew": "socket_bw_skew",
    "z_freq_ratio": "freq_ratio",
    "freq_ratio_low": "freq_ratio",
    "z_freq_ratio_low": "freq_ratio",
}


def _canonical_metric(metric):
    metric = str(metric).strip()
    return METRIC_ALIASES.get(metric, metric)


def _is_blank(value):
    if value is None:
        return True
    if pd.isna(value):
        return True
    return str(value).strip() == ""


def _split_metrics(value):
    if _is_blank(value):
        return []
    seen = set()
    out = []
    for item in str(value).split("|"):
        metric = _canonical_metric(item)
        if not metric or metric in seen:
            continue
        seen.add(metric)
        out.append(metric)
    return out


def _parse_score_json(value):
    if _is_blank(value):
        return {}
    try:
        raw = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    scores = {}
    for key, val in raw.items():
        metric = _canonical_metric(key)
        try:
            score = float(val)
        except (TypeError, ValueError):
            continue
        if np.isfinite(score):
            scores[metric] = score
    return scores


def _normalize_score_map(scores, candidates):
    values = {}
    for metric in candidates:
        value = float(scores.get(metric, 0.0))
        values[metric] = value if np.isfinite(value) else 0.0
    if not values:
        return {}
    lo = min(values.values())
    hi = max(values.values())
    if hi - lo < 1e-12:
        return {metric: 0.0 for metric in values}
    return {metric: (value - lo) / (hi - lo) for metric, value in values.items()}


def _rank_of_true(root_metric, top_metrics):
    root = _canonical_metric(root_metric)
    for idx, metric in enumerate(top_metrics, start=1):
        if _canonical_metric(metric) == root:
            return idx
    return None


def _metric_scores(rank):
    return {
        "hit_at_1": 1 if rank == 1 else 0,
        "hit_at_3": 1 if rank is not None and rank <= 3 else 0,
        "hit_at_5": 1 if rank is not None and rank <= 5 else 0,
        "mrr": (1.0 / rank) if rank is not None else 0.0,
        "ndcg_at_5": (1.0 / math.log2(rank + 1)) if rank is not None and rank <= 5 else 0.0,
    }


def _safe_get(row, col, default=""):
    if col not in row:
        return default
    value = row[col]
    return default if _is_blank(value) else value


def _prepare_records(df):
    records = []
    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        candidates = _split_metrics(_safe_get(row, "candidate_metrics"))
        if not candidates:
            candidates = _split_metrics(_safe_get(row, "features_used"))
        if not candidates:
            candidates = _split_metrics(_safe_get(row, "pyrca_raw_top_metrics")) + _split_metrics(_safe_get(row, "pyrca_top_metrics"))
        seen = set()
        candidates = [m for m in candidates if not (m in seen or seen.add(m))]

        signal_scores = {}
        for name, col in SIGNAL_COLUMNS.items():
            scores = _parse_score_json(_safe_get(row, col))
            if name == "raw" and not scores:
                scores = _parse_score_json(_safe_get(row, "pyrca_scores_json"))
            signal_scores[name] = _normalize_score_map(scores, candidates)

        fallback_order = []
        for col in ("pyrca_raw_top_metrics", "pyrca_top_metrics", "candidate_metrics", "features_used"):
            for metric in _split_metrics(_safe_get(row, col)):
                if metric not in fallback_order:
                    fallback_order.append(metric)
        for metric in candidates:
            if metric not in fallback_order:
                fallback_order.append(metric)
        fallback_rank = {metric: rank for rank, metric in enumerate(fallback_order)}

        records.append(
            {
                "index": idx,
                "row": row_dict,
                "status": str(_safe_get(row, "status", "ok")),
                "skip_reason": str(_safe_get(row, "skip_reason")),
                "root_metric": _canonical_metric(_safe_get(row, "root_metric")),
                "root_type": str(_safe_get(row, "root_type")),
                "candidates": candidates,
                "signal_scores": signal_scores,
                "fallback_rank": fallback_rank,
            }
        )
    return records


def _rank_record(record, weights, top_k):
    candidates = record["candidates"]
    if record["status"] != "ok" or not candidates:
        top_metrics = _split_metrics(_safe_get(record["row"], "pyrca_top_metrics"))[:top_k]
        scores = _parse_score_json(_safe_get(record["row"], "pyrca_scores_json"))
        return top_metrics, {metric: float(scores.get(metric, 0.0)) for metric in top_metrics}

    weight_sum = max(1e-12, sum(float(weights.get(name, 0.0)) for name in SIGNALS))
    scores = {}
    for metric in candidates:
        score = 0.0
        for name in SIGNALS:
            score += (float(weights.get(name, 0.0)) / weight_sum) * record["signal_scores"][name].get(metric, 0.0)
        scores[metric] = float(score)

    top_metrics = sorted(
        candidates,
        key=lambda metric: (-scores.get(metric, 0.0), record["fallback_rank"].get(metric, len(record["fallback_rank"])), metric),
    )[:top_k]
    return top_metrics, {metric: float(scores.get(metric, 0.0)) for metric in top_metrics}


def _rank_metrics_summary(ranks):
    out = {}
    for k in (1, 3, 5):
        vals = [1.0 if rank is not None and rank <= k else 0.0 for rank in ranks]
        out[f"RootMetric Hit@{k}"] = float(np.mean(vals)) if vals else None
    rr = [1.0 / rank if rank is not None else 0.0 for rank in ranks]
    ndcg5 = [1.0 / math.log2(rank + 1) if rank is not None and rank <= 5 else 0.0 for rank in ranks]
    out["MRR"] = float(np.mean(rr)) if rr else None
    out["NDCG@5"] = float(np.mean(ndcg5)) if ndcg5 else None
    return out


def _evaluate_records(records, weights, top_k):
    rows = []
    for record in records:
        top_metrics, scores = _rank_record(record, weights, top_k)
        rank = _rank_of_true(record["root_metric"], top_metrics)
        rows.append(
            {
                "status": record["status"],
                "skip_reason": record["skip_reason"],
                "root_type": record["root_type"],
                "candidate_count": len(record["candidates"]),
                "rank": rank,
                "top_metrics": top_metrics,
                "scores": scores,
            }
        )
    return _summarize_ranked(rows)


def _summarize_ranked(rows):
    ok_rows = [r for r in rows if r["status"] == "ok"]
    ranks = [r["rank"] for r in ok_rows]
    out = {
        "events_total": len(rows),
        "events_ok": len(ok_rows),
        "events_skipped_or_failed": len(rows) - len(ok_rows),
    }
    out.update(_rank_metrics_summary(ranks))
    out["avg_candidate_count"] = float(np.mean([r["candidate_count"] for r in rows])) if rows else None
    out["skip_reason_counts"] = dict(Counter(r["skip_reason"] for r in rows if r["status"] != "ok"))

    per_root_type = {}
    for root_type in sorted({str(r["root_type"]) for r in ok_rows}):
        group = [r for r in ok_rows if str(r["root_type"]) == root_type]
        stats = {"events_ok": len(group)}
        stats.update(_rank_metrics_summary([r["rank"] for r in group]))
        per_root_type[root_type] = stats
    out["per_root_type"] = per_root_type
    return out


def _objective_tuple(summary):
    def value(key):
        metric = summary.get(key)
        return 0.0 if metric is None else float(metric)

    return (
        value("RootMetric Hit@1"),
        value("MRR"),
        value("NDCG@5"),
        value("RootMetric Hit@3"),
        value("RootMetric Hit@5"),
    )


def _generate_weight_grid(grid_step):
    if not (0.0 < grid_step <= 1.0):
        raise ValueError("--grid-step must be in (0, 1].")
    units = int(round(1.0 / grid_step))
    if abs((1.0 / units) - grid_step) > 1e-9:
        raise ValueError("--grid-step must divide 1.0 exactly, e.g. 0.1, 0.2, 0.25, or 0.5.")

    weights = []

    def add_compositions(prefix, remaining, signal_index):
        if signal_index == len(SIGNALS) - 1:
            values = [*prefix, remaining]
            weights.append({name: value / units for name, value in zip(SIGNALS, values)})
            return
        for value in range(remaining + 1):
            add_compositions([*prefix, value], remaining - value, signal_index + 1)

    add_compositions([], units, 0)
    return weights


def _validation_batch(records, top_k):
    """Cache tie order and score columns for this validation set only.

    The objective needs the rank of one metric per OK event. It never
    reads per-root summaries or scores of the other metrics. Reconstruct
    those for the winning setting with the normal, label-blind ranker.
    """
    valid = [record for record in records if record["status"] == "ok"]
    if not valid or top_k <= 0:
        return None
    n = len(valid)
    width = max(len(record["candidates"]) for record in valid)
    if width > 128 or n * width > 2_000_000:
        return None

    scores = np.zeros((len(SIGNALS), n, width), dtype=np.float64)
    size = np.empty(n, dtype=np.int64)
    target = np.full(n, -1, dtype=np.int64)
    for row, record in enumerate(valid):
        candidates = record["candidates"]
        if not candidates or len(set(candidates)) != len(candidates):
            return None
        fallback = record["fallback_rank"]
        order = sorted(candidates, key=lambda m: (fallback.get(m, len(fallback)), m))
        root = _canonical_metric(record["root_metric"])
        size[row] = len(order)
        for col, metric in enumerate(order):
            if metric != _canonical_metric(metric):
                return None
            if metric == root:
                target[row] = col
            for idx, name in enumerate(SIGNALS):
                scores[idx, row, col] = record["signal_scores"][name].get(metric, 0.0)
    if not np.isfinite(scores).all() or np.min(scores) < 0.0 or np.max(scores) > 1.0:
        return None

    cols = np.arange(width)[None, :]
    present = cols < size[:, None]
    earlier = cols < target[:, None]
    rows = np.arange(n)
    reciprocal = np.array([0.0] + [1.0 / k for k in range(1, width + 1)])
    dcg = np.array([0.0] + [
        1.0 / math.log2(k + 1) if k <= 5 else 0.0 for k in range(1, width + 1)
    ])

    def evaluate(weights):
        weight_sum = max(1e-12, sum(float(weights.get(name, 0.0)) for name in SIGNALS))
        values = np.zeros((n, width), dtype=np.float64)
        # No dot product or reassociation. Even a one-ulp change can break ties.
        for name, matrix in zip(SIGNALS, scores):
            values += (float(weights.get(name, 0.0)) / weight_sum) * matrix
        truth = values[rows, target][:, None]
        ahead = (values > truth) | ((values == truth) & earlier)
        ranks = 1 + np.count_nonzero(present & ahead, axis=1)
        found = (target >= 0) & (ranks <= top_k)
        ranks[~found] = 0
        out = {"events_ok": n}
        for k in (1, 3, 5):
            out[f"RootMetric Hit@{k}"] = float(np.mean(found & (ranks <= k)))
        out["MRR"] = float(np.mean(reciprocal[ranks]))
        out["NDCG@5"] = float(np.mean(dcg[ranks]))
        return out

    return evaluate


def _tune_weights(records, grid_step, top_k, *, reference=False):
    grid = _generate_weight_grid(grid_step)
    batch = None if reference else _validation_batch(records, top_k)
    results = []
    best = None
    for weights in grid:
        summary = batch(weights) if batch else _evaluate_records(records, weights, top_k)
        item = {
            **{f"weight_{name}": weights[name] for name in SIGNALS},
            **{key: summary.get(key) for key in ("RootMetric Hit@1", "RootMetric Hit@3", "RootMetric Hit@5", "MRR", "NDCG@5")},
            "events_ok": summary.get("events_ok"),
        }
        objective = _objective_tuple(summary)
        item["_objective"] = objective
        results.append(item)
        if best is None or objective > best["_objective"]:
            best = {**item, "weights": weights, "summary": summary}
    results = sorted(results, key=lambda item: item["_objective"], reverse=True)
    for rank, item in enumerate(results, start=1):
        item["objective_rank"] = rank
        del item["_objective"]
    if batch:
        full = _evaluate_records(records, best["weights"], top_k)
        if any(full[key] != value for key, value in best["summary"].items()):
            raise ArithmeticError("Validation rank summaries disagree.")
        best["summary"] = full
    return best, results


def _annotate_dataframe(df, records, weights, top_k, policy_name):
    rows = []
    for record in records:
        row = record["row"].copy()
        top_metrics, scores = _rank_record(record, weights, top_k)
        rank = _rank_of_true(record["root_metric"], top_metrics)
        row["pyrca_top_metrics"] = "|".join(top_metrics)
        row["pyrca_scores_json"] = json.dumps(scores, ensure_ascii=False)
        row["rerank_policy"] = policy_name
        row["selected_weights_json"] = json.dumps(weights, ensure_ascii=False)
        row["rank_of_root_metric"] = rank if rank is not None else ""
        metric_scores = _metric_scores(rank)
        row["hit_at_1"] = metric_scores["hit_at_1"]
        row["hit_at_3"] = metric_scores["hit_at_3"]
        row["hit_at_5"] = metric_scores["hit_at_5"]
        row["mrr"] = metric_scores["mrr"]
        row["ndcg_at_5"] = metric_scores["ndcg_at_5"]
        rows.append(row)
    return pd.DataFrame(rows, columns=[*df.columns, *[c for c in ["selected_weights_json"] if c not in df.columns]])


def _read_input(path):
    return pd.read_csv(path, dtype={"event_id": "string", "node_id": "string", "split": "string"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--val-input", type=Path, required=True)
    parser.add_argument("--test-input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--grid-step", type=float, default=0.1)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--policy-name", default="val_tuned_multi_signal")
    args = parser.parse_args()

    started = time.perf_counter()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    val_df = _read_input(args.val_input)
    test_df = _read_input(args.test_input)
    val_records = _prepare_records(val_df)
    test_records = _prepare_records(test_df)

    best, tuning_results = _tune_weights(val_records, args.grid_step, args.top_k)
    selected_weights = best["weights"]

    val_output = _annotate_dataframe(val_df, val_records, selected_weights, args.top_k, args.policy_name)
    test_output = _annotate_dataframe(test_df, test_records, selected_weights, args.top_k, args.policy_name)
    val_output.to_csv(output_dir / "val_pyrca_root_metric_topk.csv", index=False)
    test_output.to_csv(output_dir / "pyrca_root_metric_topk.csv", index=False)

    tuning_df = pd.DataFrame(tuning_results)
    tuning_df.to_csv(output_dir / "val_tuning_results.csv", index=False)

    val_summary = _evaluate_records(val_records, selected_weights, args.top_k)
    test_summary = _evaluate_records(test_records, selected_weights, args.top_k)
    summary = {
        **test_summary,
        "split": "test",
        "top_k": args.top_k,
        "rerank_policy": args.policy_name,
        "selected_weights": selected_weights,
        "selection_split": "val",
        "test_used_for_weight_selection": False,
        "selected_val_summary": val_summary,
        "runtime_seconds": time.perf_counter() - started,
    }
    with (output_dir / "pyrca_metrics_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    selected_config = {
        "policy_name": args.policy_name,
        "weights": selected_weights,
        "selection_split": "val",
        "val_summary": val_summary,
        "test_summary": test_summary,
    }
    with (output_dir / "selected_config.json").open("w", encoding="utf-8") as f:
        json.dump(selected_config, f, indent=2, ensure_ascii=False)
        f.write("\n")

    metadata = {
        "task": "Validation-selected no-leakage reranking for AMTrace PyRCA outputs",
        "args": {
            "val_input": str(args.val_input),
            "test_input": str(args.test_input),
            "output_dir": str(output_dir),
            "grid_step": args.grid_step,
            "top_k": args.top_k,
            "policy_name": args.policy_name,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "inputs": {
            "val_pyrca_topk": str(args.val_input),
            "test_pyrca_topk": str(args.test_input),
            "scoring_signal_columns": SIGNAL_COLUMNS,
        },
        "outputs": {
            "test_topk": str(output_dir / "pyrca_root_metric_topk.csv"),
            "val_topk": str(output_dir / "val_pyrca_root_metric_topk.csv"),
            "summary": str(output_dir / "pyrca_metrics_summary.json"),
            "tuning_results": str(output_dir / "val_tuning_results.csv"),
            "selected_config": str(output_dir / "selected_config.json"),
        },
        "label_leakage_guard": {
            "test_used_for_weight_selection": False,
            "graph_direct_used_for_reranking": False,
            "label_fields_used_for_scoring": [],
            "label_fields_used_for_val_weight_selection_objective": ["root_metric"],
            "label_fields_used_for_test_metrics_only": ["root_metric", "root_type"],
            "ignored_label_like_columns": ["suggested_root_metric_top3"],
            "note": "Scores are computed from PyRCA raw scores, robust deviations, direction-aware deviations, and label-free FirstModule candidate scores. Validation labels select weights; test labels are only used after ranking for metrics.",
        },
    }
    with (output_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
