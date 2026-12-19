#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import pickle
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from run_round3_v3_hgb import (
    FORBIDDEN_INPUT_COLUMNS,
    audit_features,
    best_point_threshold_by_f1,
    build_event_outputs,
    event_level_metrics,
    fit_robust_stats,
    hit_event_ids,
    load_root_metric_map,
    metrics_at_threshold,
    read_strict_features,
    robust_matrices,
    write_json,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parents[2]
MODELS_ROOT = REPO_ROOT / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.dataset_registry import get_dataset_spec  # noqa: E402


DEFAULT_DATASET = "v3-base-archive"
V3_DATASET_CHOICES = ["kernsight-clean", "kernsight-robust", "v3-base-archive"]
DEFAULT_V3_OUTPUT = get_dataset_spec(DEFAULT_DATASET).data_output_dir
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs" / "final_round3_v3_native"

MODEL_NAME = "PRO46-Round3-V3-Native-HGB"
DATASET_PROTOCOL = "v3_24h_strong_label_node_exporter"

NATIVE_SPLIT_SEMANTICS = {
    "native_train": "v3_native_train",
    "native_val": "v3_native_validation_for_threshold_and_segment_policy",
    "native_test": "v3_native_main_test",
    "v3_mixed_holdout_stress": "v3_mixed_holdout_stress",
}

CONTEXT_COLUMNS = [
    "timestamp_iso",
    "timestamp",
    "t_window",
    "host_id",
    "platform",
    "role",
    "is_anomaly",
    "event_id",
    "event_quality",
    "is_event_boundary_window",
    "strict_train_usable",
]

POINT_OUTPUT_COLUMNS = [
    "node_id",
    "split",
    "split_semantic",
    "t_window",
    "timestamp_iso",
    "robust_deviation_raw",
    "hgb_probability",
    "point_score",
    "predicted_is_anomaly",
    "threshold",
    "threshold_source",
    "operating_policy",
]

EVENT_OUTPUT_COLUMNS = [
    "event_id",
    "node_id",
    "split",
    "split_semantic",
    "start_time",
    "end_time",
    "event_score",
    "detected_at_threshold",
    "detected_by_predicted_segment",
    "predicted_top_metrics",
    "predicted_symptom_top_features",
    "root_candidate_scores_json",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train/evaluate the v3-native first-module HGB detector.")
    parser.add_argument(
        "--dataset",
        choices=V3_DATASET_CHOICES,
        default=DEFAULT_DATASET,
        help="Dataset preset. --v3-output-dir overrides this path when supplied.",
    )
    parser.add_argument("--v3-output-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--sample-seconds", type=int, default=15)
    parser.add_argument("--robust-clip", type=float, default=20.0)
    parser.add_argument("--deviation-top-k", type=int, default=3)
    parser.add_argument("--event-channel-top-k", type=int, default=10)
    parser.add_argument("--pre-window-seconds", type=int, default=300)
    parser.add_argument("--channel-onset-z", type=float, default=3.0)
    parser.add_argument("--threshold-candidates", default="0.10,0.20,0.30,0.40,0.50,0.60,0.70,0.80,0.90")
    parser.add_argument("--merge-gap-candidates", default="0,30,60")
    parser.add_argument("--max-segment-candidates", default="300,450")
    parser.add_argument("--min-segment-points-candidates", default="1,2")
    parser.add_argument("--valley-split-ratio-candidates", default="0,0.55")
    parser.add_argument("--min-event-recall", type=float, default=0.88)
    parser.add_argument("--max-overmerge-rate", type=float, default=0.06)
    parser.add_argument("--max-oversplit-rate", type=float, default=0.45)
    parser.add_argument("--max-false-segment-rate", type=float, default=0.35)
    parser.add_argument("--max-predicted-positive-rate", type=float, default=0.60)
    parser.add_argument("--hgb-max-iter", type=int, default=220)
    parser.add_argument("--hgb-learning-rate", type=float, default=0.08)
    parser.add_argument("--hgb-max-leaf-nodes", type=int, default=31)
    parser.add_argument("--random-state", type=int, default=46)
    args = parser.parse_args()
    if args.v3_output_dir is None:
        args.v3_output_dir = get_dataset_spec(args.dataset).data_output_dir
    return args


def parse_float_candidates(value: str) -> list[float]:
    return sorted({float(item.strip()) for item in str(value).split(",") if item.strip()})


def parse_int_candidates(value: str) -> list[int]:
    return sorted({int(float(item.strip())) for item in str(value).split(",") if item.strip()})


def json_default(value: Any) -> Any:
    if isinstance(value, (np.integer, np.floating, np.bool_)):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def top_k_mean(values: np.ndarray, k: int) -> np.ndarray:
    if values.size == 0:
        return np.zeros(values.shape[0], dtype=np.float32)
    k = max(1, min(int(k), values.shape[1]))
    partitioned = np.partition(values, values.shape[1] - k, axis=1)[:, values.shape[1] - k :]
    return partitioned.mean(axis=1).astype(np.float32)


def load_native_frame(v3_dir: Path, strict_features: list[str]) -> pd.DataFrame:
    metrics_path = v3_dir / "multiview_metrics_15s.csv.gz"
    row_split_path = v3_dir / "row_split_v3_native.csv"
    header = pd.read_csv(metrics_path, nrows=0).columns.tolist()
    missing = [column for column in strict_features if column not in header]
    if missing:
        raise ValueError(f"Strict features missing from v3 metrics: {missing}")
    if not row_split_path.exists():
        raise FileNotFoundError(f"Missing native row split: {row_split_path}")

    usecols = [column for column in CONTEXT_COLUMNS + strict_features if column in header]
    frame = pd.read_csv(metrics_path, usecols=usecols, low_memory=False)
    frame["row_id"] = np.arange(len(frame), dtype=np.int64)
    split_cols = [
        "row_id",
        "native_split",
        "native_split_reason",
        "purge_gap_excluded",
        "purge_gap_train_excluded",
        "usable_for_first_module_train",
        "usable_for_first_module_val_selection",
        "usable_for_first_module_test_eval",
        "usable_for_first_module_stress_eval",
    ]
    row_split = pd.read_csv(row_split_path, usecols=split_cols)
    frame = frame.merge(row_split, on="row_id", how="left", validate="one_to_one")
    if frame["native_split"].isna().any():
        raise ValueError("Some metric rows are missing native split assignments")

    frame["node_id"] = frame["host_id"].astype(str)
    frame["split"] = frame["native_split"].astype(str)
    frame["split_semantic"] = frame["split"].map(NATIVE_SPLIT_SEMANTICS).fillna(frame["split"])
    frame["t_window"] = pd.to_numeric(frame["t_window"], errors="coerce").astype(np.int64)
    frame["is_anomaly"] = pd.to_numeric(frame["is_anomaly"], errors="coerce").fillna(0).astype(np.int8)
    frame["usable_for_first_module_train"] = pd.to_numeric(
        frame["usable_for_first_module_train"], errors="coerce"
    ).fillna(0).astype(np.int8)
    return frame.sort_values(["node_id", "t_window"]).reset_index(drop=True)


def load_native_events(v3_dir: Path) -> pd.DataFrame:
    event_path = v3_dir / "event_split_v3_native.csv"
    if not event_path.exists():
        raise FileNotFoundError(f"Missing native event split: {event_path}")
    events = pd.read_csv(event_path)
    events["strict_event_usable"] = pd.to_numeric(events["strict_event_usable"], errors="coerce").fillna(0).astype(int)
    events = events[events["strict_event_usable"].eq(1)].copy()
    events["node_id"] = events["host_id"].astype(str)
    events["split"] = events["native_split"].astype(str)
    events["split_semantic"] = events["split"].map(NATIVE_SPLIT_SEMANTICS).fillna(events["split"])
    events["start_t_window"] = pd.to_numeric(events["start_time"], errors="coerce").astype(np.int64)
    events["end_t_window"] = pd.to_numeric(events["end_time"], errors="coerce").astype(np.int64)
    return events.sort_values(["node_id", "start_t_window", "event_id"]).reset_index(drop=True)


def model_matrix(signed: np.ndarray, abs_dev: np.ndarray, feature_columns: list[str]) -> tuple[np.ndarray, list[str]]:
    signed_names = [f"robust_signed__{feature}" for feature in feature_columns]
    abs_names = [f"robust_abs__{feature}" for feature in feature_columns]
    return np.concatenate([signed, abs_dev], axis=1).astype(np.float32), signed_names + abs_names


def balanced_sample_weight(labels: np.ndarray) -> np.ndarray:
    labels = labels.astype(int)
    n_total = len(labels)
    n_pos = int(labels.sum())
    n_neg = int(n_total - n_pos)
    if n_total == 0 or n_pos == 0 or n_neg == 0:
        return np.ones(n_total, dtype=np.float32)
    pos_weight = n_total / (2.0 * n_pos)
    neg_weight = n_total / (2.0 * n_neg)
    return np.where(labels == 1, pos_weight, neg_weight).astype(np.float32)


def fit_hgb(args: argparse.Namespace, train_x: np.ndarray, train_y: np.ndarray) -> HistGradientBoostingClassifier:
    model = HistGradientBoostingClassifier(
        max_iter=int(args.hgb_max_iter),
        learning_rate=float(args.hgb_learning_rate),
        max_leaf_nodes=int(args.hgb_max_leaf_nodes),
        l2_regularization=0.01,
        early_stopping=True,
        validation_fraction=0.12,
        random_state=int(args.random_state),
    )
    model.fit(train_x, train_y.astype(int), sample_weight=balanced_sample_weight(train_y))
    return model


def make_point_frame(frame: pd.DataFrame, scores: np.ndarray, raw_deviation: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame({
        "node_id": frame["node_id"].astype(str),
        "split": frame["split"].astype(str),
        "split_semantic": frame["split_semantic"].astype(str),
        "t_window": frame["t_window"].astype(np.int64),
        "timestamp_iso": frame.get("timestamp_iso", pd.Series([""] * len(frame))).astype(str),
        "is_anomaly_eval": frame["is_anomaly"].astype(np.int8),
        "robust_deviation_raw": raw_deviation.astype(np.float32),
        "hgb_probability": scores.astype(np.float32),
        "point_score": scores.astype(np.float32),
    })


def split_span_by_valley(
    scores: np.ndarray,
    start_idx: int,
    end_idx: int,
    threshold: float,
    valley_ratio: float,
    min_segment_points: int,
) -> list[tuple[int, int]]:
    if valley_ratio <= 0.0 or end_idx <= start_idx:
        return [(start_idx, end_idx)]
    low_threshold = float(threshold) * float(valley_ratio)
    local = scores[start_idx : end_idx + 1]
    keep = local > low_threshold
    spans: list[tuple[int, int]] = []
    run_start: int | None = None
    for offset, flag in enumerate(keep):
        if flag and run_start is None:
            run_start = offset
        if (not flag or offset == len(keep) - 1) and run_start is not None:
            run_end = offset if flag and offset == len(keep) - 1 else offset - 1
            left = start_idx + run_start
            right = start_idx + run_end
            segment_scores = scores[left : right + 1]
            if np.nanmax(segment_scores) >= threshold and int((segment_scores >= threshold).sum()) >= min_segment_points:
                spans.append((left, right))
            run_start = None
    return spans or [(start_idx, end_idx)]


def predicted_segments_native(
    point_scores: pd.DataFrame,
    threshold: float,
    min_segment_points: int,
    sample_seconds: int,
    merge_gap_seconds: int,
    max_segment_seconds: int,
    valley_split_ratio: float,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    frame = point_scores.sort_values(["split", "node_id", "t_window"]).reset_index(drop=True)
    allowed_gap_seconds = int(sample_seconds) + max(0, int(merge_gap_seconds))
    duration_cap = int(max_segment_seconds) if int(max_segment_seconds) > 0 else None

    segment_number = 0
    for (split, node_id), group in frame.groupby(["split", "node_id"], sort=False):
        values = group.reset_index(drop=True)
        times = values["t_window"].to_numpy(dtype=np.int64)
        scores = values["point_score"].to_numpy(dtype=float)
        timestamps = values["timestamp_iso"].astype(str).to_numpy()
        positive_indices = np.flatnonzero(scores >= threshold)
        if positive_indices.size == 0:
            continue

        spans: list[tuple[int, int]] = []
        start_idx = int(positive_indices[0])
        end_idx = int(positive_indices[0])
        positive_count = 1
        for raw_idx in positive_indices[1:]:
            idx = int(raw_idx)
            can_merge = int(times[idx]) <= int(times[end_idx]) + allowed_gap_seconds
            if can_merge and duration_cap is not None:
                can_merge = int(times[idx]) - int(times[start_idx]) + sample_seconds <= duration_cap
            if can_merge:
                end_idx = idx
                positive_count += 1
                continue
            if positive_count >= min_segment_points:
                spans.extend(split_span_by_valley(scores, start_idx, end_idx, threshold, valley_split_ratio, min_segment_points))
            start_idx = idx
            end_idx = idx
            positive_count = 1
        if positive_count >= min_segment_points:
            spans.extend(split_span_by_valley(scores, start_idx, end_idx, threshold, valley_split_ratio, min_segment_points))

        for left, right in spans:
            segment_scores = scores[left : right + 1]
            positive_points = int((segment_scores >= threshold).sum())
            if positive_points < min_segment_points:
                continue
            total_points = int(right - left + 1)
            duration_seconds = int(times[right] - times[left] + sample_seconds)
            score_area = float(np.nansum(segment_scores) * sample_seconds)
            mean_score = float(np.nanmean(segment_scores))
            peak_score = float(np.nanmax(segment_scores))
            positive_ratio = float(positive_points / total_points) if total_points else 0.0
            segment_confidence = float(np.clip(0.50 * peak_score + 0.30 * mean_score + 0.20 * positive_ratio, 0.0, 1.0))
            segment_number += 1
            rows.append({
                "segment_id": f"SEG_{segment_number:06d}",
                "split": str(split),
                "split_semantic": NATIVE_SPLIT_SEMANTICS.get(str(split), str(split)),
                "node_id": str(node_id),
                "start_t_window": int(times[left]),
                "end_t_window": int(times[right]),
                "start_time": int(times[left]),
                "end_time": int(times[right]),
                "start_timestamp_iso": str(timestamps[left]),
                "end_timestamp_iso": str(timestamps[right]),
                "score": peak_score,
                "peak_score": peak_score,
                "mean_score": mean_score,
                "segment_confidence": segment_confidence,
                "segment_score_area": score_area,
                "positive_points": positive_points,
                "total_points": total_points,
                "positive_ratio": positive_ratio,
                "n_points": positive_points,
                "duration_seconds": duration_seconds,
                "merge_gap_seconds": int(merge_gap_seconds),
                "max_segment_seconds": int(max_segment_seconds),
                "min_segment_points": int(min_segment_points),
                "valley_split_ratio": float(valley_split_ratio),
            })
    return pd.DataFrame(rows)


def normalize_event_keys(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "event_precision": metrics.get("Event Precision"),
        "event_recall": metrics.get("Event Recall"),
        "event_f1": metrics.get("Event F1"),
        "n_true_events": metrics.get("n_true_events"),
        "n_predicted_segments": metrics.get("n_predicted_segments"),
        "n_hit_events": metrics.get("n_hit_events"),
        "n_hit_segments": metrics.get("n_hit_segments"),
        "n_false_segments": metrics.get("n_false_segments"),
        "n_overmerged_segments": metrics.get("n_overmerged_segments"),
        "overmerge_rate": metrics.get("overmerge_rate"),
        "hit_segment_overmerge_rate": metrics.get("hit_segment_overmerge_rate"),
        "false_segment_rate": metrics.get("false_segment_rate"),
        "n_oversplit_events": metrics.get("n_oversplit_events"),
        "oversplit_event_rate": metrics.get("oversplit_event_rate"),
        "avg_segments_per_event": metrics.get("avg_segments_per_event"),
        "avg_segments_per_hit_event": metrics.get("avg_segments_per_hit_event"),
        "avg_predicted_segment_duration_seconds": metrics.get("avg_predicted_segment_duration_seconds"),
        "avg_true_event_duration_seconds": metrics.get("avg_true_event_duration_seconds"),
        "avg_duration_bias_seconds": metrics.get("avg_duration_bias_seconds"),
    }


def select_operating_point(
    point_frame: pd.DataFrame,
    events: pd.DataFrame,
    args: argparse.Namespace,
) -> dict[str, Any]:
    val_split = "native_val"
    val_points = point_frame[point_frame["split"].eq(val_split)].copy()
    val_events = events[events["split"].eq(val_split)].copy()
    labels = val_points["is_anomaly_eval"].to_numpy(dtype=np.int8)
    scores = val_points["point_score"].to_numpy(dtype=np.float32)

    candidates = set(float(np.clip(value, 0.0, 1.0)) for value in parse_float_candidates(args.threshold_candidates))
    best_point = best_point_threshold_by_f1(labels, scores)
    if best_point["threshold"] is not None:
        candidates.add(float(best_point["threshold"]))

    candidate_results: list[dict[str, Any]] = []
    for threshold in sorted(candidates):
        for merge_gap in parse_int_candidates(args.merge_gap_candidates):
            for max_segment in parse_int_candidates(args.max_segment_candidates):
                for min_points in parse_int_candidates(args.min_segment_points_candidates):
                    for valley_ratio in parse_float_candidates(args.valley_split_ratio_candidates):
                        segments = predicted_segments_native(
                            val_points,
                            threshold,
                            min_points,
                            args.sample_seconds,
                            merge_gap,
                            max_segment,
                            valley_ratio,
                        )
                        point_metrics = metrics_at_threshold(labels, scores, threshold)
                        event_metrics = normalize_event_keys(event_level_metrics(val_events, segments))
                        candidate_results.append({
                            "threshold": float(threshold),
                            "merge_gap_seconds": int(merge_gap),
                            "max_segment_seconds": int(max_segment),
                            "min_segment_points": int(min_points),
                            "valley_split_ratio": float(valley_ratio),
                            "point_precision": point_metrics["precision"],
                            "point_recall": point_metrics["recall"],
                            "point_f1": point_metrics["f1"],
                            "predicted_positive_rate": point_metrics["predicted_positive_rate"],
                            **event_metrics,
                        })

    eligible = [
        item
        for item in candidate_results
        if float(item.get("event_recall") or 0.0) >= float(args.min_event_recall)
        and float(item.get("overmerge_rate") or 0.0) <= float(args.max_overmerge_rate)
        and float(item.get("oversplit_event_rate") or 0.0) <= float(args.max_oversplit_rate)
        and float(item.get("false_segment_rate") or 0.0) <= float(args.max_false_segment_rate)
        and float(item.get("predicted_positive_rate") or 0.0) <= float(args.max_predicted_positive_rate)
    ]
    used_fallback = False
    if eligible:
        selected = max(
            eligible,
            key=lambda item: (
                float(item.get("event_f1") or 0.0),
                float(item.get("event_precision") or 0.0),
                float(item.get("event_recall") or 0.0),
                -float(item.get("overmerge_rate") or 0.0),
                -float(item.get("oversplit_event_rate") or 0.0),
                -float(item.get("false_segment_rate") or 0.0),
                -float(item.get("avg_duration_bias_seconds") or 0.0),
            ),
        )
    else:
        used_fallback = True
        selected = max(
            candidate_results,
            key=lambda item: (
                float(item.get("event_f1") or 0.0)
                - 0.80 * max(0.0, float(item.get("overmerge_rate") or 0.0) - float(args.max_overmerge_rate))
                - 0.35 * max(0.0, float(item.get("oversplit_event_rate") or 0.0) - float(args.max_oversplit_rate))
                - 0.25 * max(0.0, float(item.get("false_segment_rate") or 0.0) - float(args.max_false_segment_rate))
                - 0.40 * max(0.0, float(item.get("predicted_positive_rate") or 0.0) - float(args.max_predicted_positive_rate)),
                float(item.get("event_recall") or 0.0),
                float(item.get("event_precision") or 0.0),
            ),
        )

    return {
        "selected_policy": "native_val_constrained_event_f1_segment_quality",
        "selected": {
            "policy": "native_val_constrained_event_f1_segment_quality",
            "selected_on": "native_val",
            "selection_rule": "maximize native_val event-F1 under recall, overmerge, oversplit, false segment, and positive-rate constraints",
            "used_fallback": used_fallback,
            **selected,
        },
        "point_f1_reference": best_point,
        "constraints": {
            "min_event_recall": float(args.min_event_recall),
            "max_overmerge_rate": float(args.max_overmerge_rate),
            "max_oversplit_rate": float(args.max_oversplit_rate),
            "max_false_segment_rate": float(args.max_false_segment_rate),
            "max_predicted_positive_rate": float(args.max_predicted_positive_rate),
        },
        "candidate_count": len(candidate_results),
        "eligible_candidate_count": len(eligible),
        "candidate_results": candidate_results,
        "selection_split": "native_val",
        "selection_split_semantic": NATIVE_SPLIT_SEMANTICS["native_val"],
        "native_test_or_stress_used_for_selection": False,
    }


def grouped_event_recall(events: pd.DataFrame, hit_ids: set[str], column: str) -> dict[str, Any]:
    if events.empty:
        return {}
    frame = events.copy()
    frame["_hit"] = frame["event_id"].astype(str).isin(hit_ids)
    output: dict[str, Any] = {}
    for label, group in frame.groupby(column, dropna=False):
        output[str(label)] = {
            "event_recall": float(group["_hit"].mean()) if len(group) else None,
            "n_events": int(len(group)),
            "n_hit_events": int(group["_hit"].sum()),
        }
    return output


def evaluate_all_splits(
    frame: pd.DataFrame,
    events: pd.DataFrame,
    segments: pd.DataFrame,
    scores: np.ndarray,
    threshold: float,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    labels = frame["is_anomaly"].astype(np.int8).to_numpy()
    point_metrics: dict[str, Any] = {}
    event_metrics: dict[str, Any] = {}
    grouped: dict[str, Any] = {}
    for split, semantic in NATIVE_SPLIT_SEMANTICS.items():
        mask = frame["split"].eq(split).to_numpy()
        split_segments = segments[segments["split"].astype(str).eq(split)] if not segments.empty else segments
        split_events = events[events["split"].astype(str).eq(split)]
        point_metrics[split] = {"split_semantic": semantic, **metrics_at_threshold(labels[mask], scores[mask], threshold)}
        event_metric = event_level_metrics(split_events, split_segments)
        event_metrics[split] = {"split_semantic": semantic, **event_metric}
        hits = hit_event_ids(split_events, split_segments)
        grouped[split] = {
            "split_semantic": semantic,
            "root_type_recall": grouped_event_recall(split_events, hits, "root_type"),
            "root_metric_recall": grouped_event_recall(split_events, hits, "root_metric"),
        }
    return point_metrics, event_metrics, grouped


def feature_root_lookup(root_metric_map: dict[str, list[str]]) -> dict[str, list[str]]:
    lookup: dict[str, list[str]] = {}
    for root_metric, features in root_metric_map.items():
        for feature in features:
            lookup.setdefault(feature, []).append(root_metric)
    return lookup


def slope_per_second(times: np.ndarray, values: np.ndarray) -> float | None:
    if len(times) < 2 or len(values) < 2:
        return None
    x = times.astype(float) - float(times[0])
    y = values.astype(float)
    finite = np.isfinite(x) & np.isfinite(y)
    if finite.sum() < 2:
        return None
    x = x[finite]
    y = y[finite]
    denom = float(np.sum((x - x.mean()) ** 2))
    if denom <= 1e-12:
        return None
    return float(np.sum((x - x.mean()) * (y - y.mean())) / denom)


def build_segment_feature_summary(
    frame: pd.DataFrame,
    segments: pd.DataFrame,
    strict_features: list[str],
    stats: dict[str, Any],
    signed: np.ndarray,
    abs_dev: np.ndarray,
    root_metric_map: dict[str, list[str]],
    pre_window_seconds: int,
    onset_z: float,
) -> pd.DataFrame:
    if segments.empty:
        return pd.DataFrame()
    feature_roots = feature_root_lookup(root_metric_map)
    raw_values = frame[strict_features].apply(pd.to_numeric, errors="coerce")
    medians = pd.Series(stats["median"], dtype=float)
    raw_values = raw_values.fillna(medians)
    raw_np = raw_values.to_numpy(dtype=np.float32)
    feature_index = {feature: idx for idx, feature in enumerate(strict_features)}
    by_host: dict[str, dict[str, Any]] = {}
    for host_id, index in frame.groupby("node_id", sort=False).groups.items():
        idx = np.asarray(list(index), dtype=np.int64)
        order = np.argsort(frame.loc[idx, "t_window"].to_numpy(dtype=np.int64))
        ordered_idx = idx[order]
        by_host[str(host_id)] = {
            "indices": ordered_idx,
            "times": frame.loc[ordered_idx, "t_window"].to_numpy(dtype=np.int64),
        }

    rows: list[dict[str, Any]] = []
    for _, segment in segments.iterrows():
        host_info = by_host.get(str(segment["node_id"]))
        if host_info is None:
            continue
        times = host_info["times"]
        indices = host_info["indices"]
        left = int(np.searchsorted(times, int(segment["start_t_window"]), side="left"))
        right = int(np.searchsorted(times, int(segment["end_t_window"]), side="right"))
        if right <= left:
            continue
        during_idx = indices[left:right]
        pre_start_time = int(segment["start_t_window"]) - int(pre_window_seconds)
        pre_left = int(np.searchsorted(times, pre_start_time, side="left"))
        pre_right = int(np.searchsorted(times, int(segment["start_t_window"]), side="left"))
        pre_idx = indices[pre_left:pre_right]
        during_times = frame.loc[during_idx, "t_window"].to_numpy(dtype=np.int64)

        during_raw = raw_np[during_idx]
        pre_raw = raw_np[pre_idx] if len(pre_idx) else np.empty((0, len(strict_features)), dtype=np.float32)
        during_signed = signed[during_idx]
        during_abs = abs_dev[during_idx]

        raw_mean = np.nanmean(during_raw, axis=0)
        raw_max = np.nanmax(during_raw, axis=0)
        signed_mean = np.nanmean(during_signed, axis=0)
        abs_mean = np.nanmean(during_abs, axis=0)
        abs_max = np.nanmax(during_abs, axis=0)
        pre_mean = np.nanmean(pre_raw, axis=0) if len(pre_idx) else np.full(len(strict_features), np.nan)

        for feature in strict_features:
            idx = feature_index[feature]
            feature_abs = during_abs[:, idx]
            onset_positions = np.flatnonzero(feature_abs >= float(onset_z))
            onset_sec = None
            if onset_positions.size:
                onset_sec = int(during_times[int(onset_positions[0])] - int(segment["start_t_window"]))
            delta = None if not np.isfinite(pre_mean[idx]) else float(raw_mean[idx] - pre_mean[idx])
            rows.append({
                "segment_id": segment["segment_id"],
                "split": segment["split"],
                "split_semantic": segment["split_semantic"],
                "node_id": segment["node_id"],
                "start_t_window": int(segment["start_t_window"]),
                "end_t_window": int(segment["end_t_window"]),
                "metric_name": feature,
                "mapped_root_metrics": "|".join(sorted(feature_roots.get(feature, []))),
                "during_mean": float(raw_mean[idx]),
                "during_max": float(raw_max[idx]),
                "pre_mean": None if not np.isfinite(pre_mean[idx]) else float(pre_mean[idx]),
                "pre_during_delta": delta,
                "robust_signed_mean": float(signed_mean[idx]),
                "robust_abs_mean": float(abs_mean[idx]),
                "robust_abs_max": float(abs_max[idx]),
                "slope_per_second": slope_per_second(during_times, during_raw[:, idx]),
                "onset_seconds_from_segment_start": onset_sec,
                "channel_contribution_score": float(abs_max[idx]),
            })
    return pd.DataFrame(rows)


def write_output_readme(output_dir: Path, metrics_summary: dict[str, Any]) -> None:
    native_test = metrics_summary["event_level"].get("native_test", {})
    stress = metrics_summary["event_level"].get("v3_mixed_holdout_stress", {})
    text = f"""# Round 3 FirstModule v3-native HGB

This is the third-round v3-native clean first-module output.

The model trains a supervised `HistGradientBoostingClassifier` on `native_train`, selects the point/segment operating policy on `native_val`, and evaluates `native_test` plus `v3_mixed_holdout_stress` without using those labels for selection.

## Key Metrics

| split | Event Precision | Event Recall | Event F1 | Overmerge | Oversplit | False Segment |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| native_test | {native_test.get('Event Precision')} | {native_test.get('Event Recall')} | {native_test.get('Event F1')} | {native_test.get('overmerge_rate')} | {native_test.get('oversplit_event_rate')} | {native_test.get('false_segment_rate')} |
| stress | {stress.get('Event Precision')} | {stress.get('Event Recall')} | {stress.get('Event F1')} | {stress.get('overmerge_rate')} | {stress.get('oversplit_event_rate')} | {stress.get('false_segment_rate')} |

## Files

- `point_scores.csv`: label-free point anomaly scores and predictions.
- `predicted_segments.csv`: no-oracle anomaly segments for downstream RCA.
- `event_predictions.csv`: event-level detection/evidence view without root truth runtime inputs.
- `event_channel_scores.csv`: event-window strict-feature evidence scores for offline audit.
- `segment_feature_summary.csv`: per-predicted-segment strict-feature evidence for the supervised root ranker.
- `metrics_summary.json`: aggregate point/event/segment metrics.
- `selected_config.json`: native validation selected operating policy.
- `metadata.json`: data paths, split usage, features, preprocessing, model parameters.
- `leakage_audit.json`: no-leak audit for feature and split usage.
"""
    (output_dir / "README.md").write_text(text, encoding="utf-8")


def main() -> None:
    started = time.perf_counter()
    args = parse_args()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    strict_features = read_strict_features(args.v3_output_dir / "model_feature_columns_strict.txt")
    feature_audit = audit_features(strict_features)
    if not feature_audit["passes"]:
        raise ValueError(f"Strict feature audit failed: {feature_audit}")
    root_metric_map = load_root_metric_map(args.v3_output_dir / "root_metric_feature_map.csv", strict_features)

    print(f"[DATA] Loading v3-native metrics from {args.v3_output_dir}", flush=True)
    frame = load_native_frame(args.v3_output_dir, strict_features)
    events = load_native_events(args.v3_output_dir)
    train_mask = frame["usable_for_first_module_train"].astype(int).eq(1).to_numpy()
    train_y = frame.loc[train_mask, "is_anomaly"].to_numpy(dtype=np.int8)
    if len(np.unique(train_y)) < 2:
        raise ValueError("native_train mask must include both normal and anomaly rows")

    print(f"[DATA] rows={len(frame)}, events={len(events)}, train_rows={int(train_mask.sum())}", flush=True)
    stats = fit_robust_stats(frame, strict_features, train_mask)
    signed, abs_dev = robust_matrices(frame, strict_features, stats, args.robust_clip)
    x_all, model_feature_names = model_matrix(signed, abs_dev, strict_features)
    print(f"[MODEL] training HGB on {int(train_mask.sum())} rows, {x_all.shape[1]} derived strict features", flush=True)
    model = fit_hgb(args, x_all[train_mask], train_y)
    probabilities = model.predict_proba(x_all)[:, 1].astype(np.float32)
    raw_deviation = top_k_mean(abs_dev, args.deviation_top_k)
    point_frame = make_point_frame(frame, probabilities, raw_deviation)

    selection = select_operating_point(point_frame, events, args)
    print(
        f"[SELECT] evaluated {selection['candidate_count']} candidates; "
        f"eligible={selection['eligible_candidate_count']}",
        flush=True,
    )
    selected = selection["selected"]
    threshold = float(selected["threshold"])
    merge_gap = int(selected["merge_gap_seconds"])
    max_segment = int(selected["max_segment_seconds"])
    min_segment_points = int(selected["min_segment_points"])
    valley_ratio = float(selected["valley_split_ratio"])
    point_frame["predicted_is_anomaly"] = (point_frame["point_score"].to_numpy(dtype=float) >= threshold).astype(np.int8)
    point_frame["threshold"] = threshold
    point_frame["threshold_source"] = str(selected["selected_on"])
    point_frame["operating_policy"] = str(selected["policy"])

    segments = predicted_segments_native(
        point_frame,
        threshold,
        min_segment_points,
        args.sample_seconds,
        merge_gap,
        max_segment,
        valley_ratio,
    )
    hit_ids = hit_event_ids(events, segments)
    event_predictions, event_channel_scores = build_event_outputs(
        frame,
        events,
        probabilities,
        abs_dev,
        strict_features,
        root_metric_map,
        threshold,
        args.event_channel_top_k,
        hit_ids,
    )
    segment_summary = build_segment_feature_summary(
        frame,
        segments,
        strict_features,
        stats,
        signed,
        abs_dev,
        root_metric_map,
        args.pre_window_seconds,
        args.channel_onset_z,
    )
    point_metrics, event_metrics, grouped_recall = evaluate_all_splits(frame, events, segments, probabilities, threshold)

    output_paths = {
        "point_scores": output_dir / "point_scores.csv",
        "predicted_segments": output_dir / "predicted_segments.csv",
        "event_predictions": output_dir / "event_predictions.csv",
        "event_channel_scores": output_dir / "event_channel_scores.csv",
        "segment_feature_summary": output_dir / "segment_feature_summary.csv",
        "metrics_summary": output_dir / "metrics_summary.json",
        "selected_config": output_dir / "selected_config.json",
        "metadata": output_dir / "metadata.json",
        "leakage_audit": output_dir / "leakage_audit.json",
        "model_artifact": output_dir / "model_artifact.pkl",
    }

    point_frame[POINT_OUTPUT_COLUMNS].to_csv(output_paths["point_scores"], index=False)
    segments.to_csv(output_paths["predicted_segments"], index=False)
    event_predictions[EVENT_OUTPUT_COLUMNS].to_csv(output_paths["event_predictions"], index=False)
    event_channel_scores.to_csv(output_paths["event_channel_scores"], index=False)
    segment_summary.to_csv(output_paths["segment_feature_summary"], index=False)
    write_json(output_paths["selected_config"], selection)

    runtime = {
        "total_runtime_seconds": float(time.perf_counter() - started),
        "n_rows_scored": int(len(frame)),
        "n_predicted_segments": int(len(segments)),
        "n_segment_feature_rows": int(len(segment_summary)),
    }
    metrics_summary = {
        "dataset_protocol": DATASET_PROTOCOL,
        "model": MODEL_NAME,
        "point_level": point_metrics,
        "event_level": event_metrics,
        "grouped_event_recall": grouped_recall,
        "threshold_selection": selection,
        "data": {
            "n_rows": int(len(frame)),
            "n_events": int(len(events)),
            "split_rows": {split: int(frame["split"].eq(split).sum()) for split in NATIVE_SPLIT_SEMANTICS},
            "split_events": {split: int(events["split"].eq(split).sum()) for split in NATIVE_SPLIT_SEMANTICS},
            "train_rows_used": int(train_mask.sum()),
            "train_positive_rows_used": int(train_y.sum()),
            "train_negative_rows_used": int(len(train_y) - train_y.sum()),
        },
        "runtime": runtime,
    }
    write_json(output_paths["metrics_summary"], metrics_summary)

    metadata = {
        "model_name": MODEL_NAME,
        "model_type": "HistGradientBoostingClassifier supervised v3-native anomaly detector",
        "dataset_protocol": DATASET_PROTOCOL,
        "input_data_paths": {
            "multiview_metrics_15s": str(args.v3_output_dir / "multiview_metrics_15s.csv.gz"),
            "model_feature_columns_strict": str(args.v3_output_dir / "model_feature_columns_strict.txt"),
            "event_split_v3_native": str(args.v3_output_dir / "event_split_v3_native.csv"),
            "row_split_v3_native": str(args.v3_output_dir / "row_split_v3_native.csv"),
            "split_quality_v3_native": str(args.v3_output_dir / "split_quality_v3_native.json"),
            "root_metric_feature_map": str(args.v3_output_dir / "root_metric_feature_map.csv"),
        },
        "split_usage": {
            "native_train": "fit preprocessing statistics and train HGB only",
            "native_val": "select point threshold and segment operating policy",
            "native_test": "main test evaluation only",
            "v3_mixed_holdout_stress": "mixed/chain/combination stress evaluation only",
        },
        "feature_column_source": "model_feature_columns_strict.txt",
        "input_features": strict_features,
        "derived_model_features": model_feature_names,
        "feature_audit": feature_audit,
        "root_metric_feature_map_clean": root_metric_map,
        "preprocessing": {
            "method": stats.get("method"),
            "fit_split": "native_train",
            "fit_mask": "usable_for_first_module_train",
            "robust_clip": float(args.robust_clip),
            "median": stats["median"],
            "scale": stats["scale"],
        },
        "hgb_params": model.get_params(),
        "threshold_selection": selection,
        "threshold_or_weight_selection_split": "native_val",
        "native_test_or_stress_used_for_selection": False,
        "no_oracle": True,
        "hyperparameters": {
            "sample_seconds": args.sample_seconds,
            "deviation_top_k": args.deviation_top_k,
            "event_channel_top_k": args.event_channel_top_k,
            "pre_window_seconds": args.pre_window_seconds,
            "channel_onset_z": args.channel_onset_z,
            "threshold_candidates": parse_float_candidates(args.threshold_candidates),
            "merge_gap_candidates": parse_int_candidates(args.merge_gap_candidates),
            "max_segment_candidates": parse_int_candidates(args.max_segment_candidates),
            "min_segment_points_candidates": parse_int_candidates(args.min_segment_points_candidates),
            "valley_split_ratio_candidates": parse_float_candidates(args.valley_split_ratio_candidates),
        },
        "runtime": runtime,
        "python_version": platform.python_version(),
        "command": sys.argv[:],
        "outputs": {key: str(path) for key, path in output_paths.items()},
    }
    write_json(output_paths["metadata"], metadata)

    leakage_audit = {
        "passes": bool(feature_audit["passes"]),
        "feature_audit": feature_audit,
        "forbidden_runtime_input_columns": sorted(FORBIDDEN_INPUT_COLUMNS),
        "runtime_input_columns": strict_features,
        "derived_runtime_features": model_feature_names,
        "forbidden_runtime_inputs_present": sorted(set(strict_features) & FORBIDDEN_INPUT_COLUMNS),
        "proc_features_used_in_clean_mainline": [feature for feature in strict_features if feature.startswith("proc__")],
        "labels_used_for_training": ["is_anomaly"],
        "labels_used_for_threshold_selection": ["is_anomaly", "event interval overlap on native_val"],
        "root_type_used_as_runtime_input": False,
        "root_metric_used_as_runtime_input": False,
        "scenario_name_used_as_runtime_input": False,
        "event_id_used_as_runtime_input": False,
        "native_test_labels_used_for_selection": False,
        "stress_labels_used_for_selection": False,
        "test_or_stress_unlabeled_distribution_used_for_preprocessing": False,
        "preprocessing_fit_split": "native_train",
        "model_fit_split": "native_train",
        "threshold_selection_split": "native_val",
        "payload_truth_columns_written_to_label_free_outputs": {
            "point_scores.csv": [],
            "predicted_segments.csv": [],
            "segment_feature_summary.csv": [],
            "event_predictions.csv": ["event_id as offline event key only"],
            "event_channel_scores.csv": ["event_id as offline event key only"],
        },
        "notes": (
            "event_id appears only in offline event-level audit outputs. It is never used for point scoring, "
            "segment generation, model training, or runtime downstream segment features."
        ),
    }
    write_json(output_paths["leakage_audit"], leakage_audit)

    with output_paths["model_artifact"].open("wb") as handle:
        pickle.dump({
            "model": model,
            "strict_features": strict_features,
            "derived_model_features": model_feature_names,
            "preprocessing": stats,
            "selected_config": selected,
            "metadata": {
                "model_name": MODEL_NAME,
                "dataset_protocol": DATASET_PROTOCOL,
                "created_by": Path(__file__).name,
            },
        }, handle)

    write_output_readme(output_dir, metrics_summary)
    native_test = event_metrics.get("native_test", {})
    stress = event_metrics.get("v3_mixed_holdout_stress", {})
    print(f"[DONE] wrote {output_dir}")
    print(
        "[METRIC] native_test "
        f"event_f1={native_test.get('Event F1')} recall={native_test.get('Event Recall')} "
        f"overmerge={native_test.get('overmerge_rate')}"
    )
    print(
        "[METRIC] stress "
        f"event_f1={stress.get('Event F1')} recall={stress.get('Event Recall')} "
        f"overmerge={stress.get('overmerge_rate')}"
    )


if __name__ == "__main__":
    main()
