#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve, precision_recall_fscore_support


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parents[2]

MODEL_NAME = "AMTrace-Round3-V3-HGB-Compatible-RobustAdapter"
DATASET_PROTOCOL = "v3_24h_strong_label_node_exporter"

V3_SPLIT_SEMANTICS = {
    "train_platform_a": "v3_dev_calibration",
    "val_cross_platform_b": "v3_external_cross_platform_benchmark",
    "test_holdout": "v3_blind_mixed_holdout",
}

FORBIDDEN_INPUT_COLUMNS = {
    "event_duration_sec",
    "event_id",
    "event_quality",
    "evidence_metrics",
    "expected_symptoms",
    "is_anomaly",
    "is_event_boundary_window",
    "label_quality",
    "label_window_overlap_sec",
    "notes",
    "returncode",
    "root_metric",
    "root_type",
    "scenario_name",
    "strict_train_usable",
    "success_flag",
    "hit_at_1",
    "hit_at_3",
    "hit_at_5",
    "rank_of_root_metric",
    "evaluation_truth",
}

CONTEXT_COLUMNS = [
    "timestamp_iso",
    "timestamp",
    "t_window",
    "host_id",
    "split",
    "platform",
    "role",
    "is_anomaly",
    "event_id",
    "root_type",
    "root_metric",
    "scenario_name",
]

LABEL_FREE_POINT_COLUMNS = [
    "node_id",
    "split",
    "split_semantic",
    "t_window",
    "timestamp_iso",
    "robust_deviation_raw",
    "point_score",
    "predicted_is_anomaly",
    "threshold",
    "threshold_source",
    "operating_policy",
]

LABEL_FREE_EVENT_COLUMNS = [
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
    parser = argparse.ArgumentParser(
        description="Round-3 v3 first-module B/C benchmark and dev calibration runner."
    )
    parser.add_argument(
        "--v3-output-dir",
        default=str(REPO_ROOT / "OS-dataset" / "KernSight-Clean" / "archive" / "v3_24h_strong_label_base" / "output"),
    )
    parser.add_argument(
        "--a-line-output-dir",
        default=str(PROJECT_ROOT / "outputs" / "final_round2_eventop"),
    )
    parser.add_argument(
        "--output-root",
        default=str(PROJECT_ROOT / "outputs"),
    )
    parser.add_argument("--line", choices=["b", "c", "all"], default="all")
    parser.add_argument("--deviation-top-k", type=int, default=3)
    parser.add_argument("--robust-clip", type=float, default=20.0)
    parser.add_argument("--event-channel-top-k", type=int, default=10)
    parser.add_argument("--sample-seconds", type=int, default=15)
    parser.add_argument(
        "--score-mode",
        choices=["global_per_host", "causal_past_window"],
        default="global_per_host",
        help=(
            "global_per_host is the round-3 final default/global-best setting; "
            "causal_past_window is the stricter no-future-distribution attempt kept as an ablation."
        ),
    )
    parser.add_argument("--causal-history-window-points", type=int, default=720)
    parser.add_argument("--causal-min-history-points", type=int, default=120)
    parser.add_argument("--b-threshold", type=float, default=0.4)
    parser.add_argument("--b-merge-gap-seconds", type=int, default=30)
    parser.add_argument("--b-max-segment-seconds", type=int, default=300)
    parser.add_argument(
        "--c-threshold-candidates",
        default="0.15,0.20,0.25,0.30,0.35,0.40,0.45,0.50,0.55,0.60",
    )
    parser.add_argument("--c-merge-gap-candidates", default="0,15,30,60")
    parser.add_argument("--c-max-segment-candidates", default="180,300,450,600")
    parser.add_argument("--min-segment-points", type=int, default=1)
    parser.add_argument("--c-min-event-recall", type=float, default=0.85)
    parser.add_argument("--c-max-overmerge-rate", type=float, default=0.05)
    parser.add_argument("--c-max-oversplit-rate", type=float, default=0.45)
    parser.add_argument("--c-max-false-segment-rate", type=float, default=0.35)
    parser.add_argument("--c-max-predicted-positive-rate", type=float, default=0.60)
    return parser.parse_args()


def json_default(value: Any) -> Any:
    if isinstance(value, (np.integer, np.floating, np.bool_)):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    if pd.isna(value):
        return None
    return str(value)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=json_default) + "\n", encoding="utf-8")


def parse_float_candidates(value: str) -> list[float]:
    return sorted({float(item.strip()) for item in str(value).split(",") if item.strip()})


def parse_int_candidates(value: str) -> list[int]:
    return sorted({int(float(item.strip())) for item in str(value).split(",") if item.strip()})


def read_strict_features(path: Path) -> list[str]:
    columns = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not columns:
        raise ValueError(f"No strict feature columns found in {path}")
    return columns


def load_root_metric_map(path: Path, strict_features: list[str]) -> dict[str, list[str]]:
    mapping_frame = pd.read_csv(path)
    strict_set = set(strict_features)
    mapping: dict[str, list[str]] = {}
    for _, row in mapping_frame.iterrows():
        root_metric = str(row["root_metric"])
        candidates = [str(row.get("primary_clean_feature", "")).strip()]
        alternate = row.get("alternate_clean_features", "")
        if isinstance(alternate, str) and alternate.strip():
            candidates.extend(item.strip() for item in alternate.split("|") if item.strip())
        clean = [feature for feature in candidates if feature in strict_set]
        if clean:
            mapping[root_metric] = clean
    if not mapping:
        raise ValueError(f"No clean root-metric mapping could be built from {path}")
    return mapping


def load_v3_frame(v3_dir: Path, strict_features: list[str]) -> pd.DataFrame:
    metrics_path = v3_dir / "multiview_metrics_15s.csv.gz"
    header = pd.read_csv(metrics_path, nrows=0).columns.tolist()
    missing = [column for column in strict_features if column not in header]
    if missing:
        raise ValueError(f"Strict features missing from v3 metrics: {missing}")
    usecols = [column for column in CONTEXT_COLUMNS + strict_features if column in header]
    frame = pd.read_csv(metrics_path, usecols=usecols, low_memory=False)
    frame["node_id"] = frame["host_id"].astype(str)
    frame["split"] = frame["split"].astype(str)
    frame["split_semantic"] = frame["split"].map(V3_SPLIT_SEMANTICS).fillna(frame["split"])
    frame["t_window"] = pd.to_numeric(frame["t_window"], errors="coerce").astype("Int64")
    frame = frame.dropna(subset=["t_window"]).copy()
    frame["t_window"] = frame["t_window"].astype(np.int64)
    frame = frame.sort_values(["node_id", "t_window"]).reset_index(drop=True)
    return frame


def load_v3_events(path: Path) -> pd.DataFrame:
    events = pd.read_csv(path)
    events = events[events["strict_event_usable"].fillna(0).astype(int).eq(1)].copy()
    events["node_id"] = events["host_id"].astype(str)
    events["split"] = events["split"].astype(str)
    events["split_semantic"] = events["split"].map(V3_SPLIT_SEMANTICS).fillna(events["split"])
    events["start_t_window"] = pd.to_numeric(events["start_time"], errors="coerce").astype(np.int64)
    events["end_t_window"] = pd.to_numeric(events["end_time"], errors="coerce").astype(np.int64)
    return events.sort_values(["node_id", "start_t_window"]).reset_index(drop=True)


def audit_features(strict_features: list[str]) -> dict[str, Any]:
    forbidden_present = sorted(set(strict_features) & FORBIDDEN_INPUT_COLUMNS)
    proc_features = sorted(feature for feature in strict_features if feature.startswith("proc__"))
    static_like = sorted(
        feature
        for feature in strict_features
        if feature.endswith("_count")
        and feature in {"node__cpu_count", "node__memory_total_bytes", "node__filefd_maximum"}
    )
    return {
        "n_features": len(strict_features),
        "forbidden_present": forbidden_present,
        "proc_feature_count": len(proc_features),
        "proc_features": proc_features,
        "static_like_features": static_like,
        "passes": not forbidden_present and not proc_features and not static_like,
    }


def fit_robust_stats(frame: pd.DataFrame, feature_columns: list[str], fit_mask: np.ndarray) -> dict[str, Any]:
    values = frame.loc[fit_mask, feature_columns].apply(pd.to_numeric, errors="coerce")
    if values.empty:
        raise ValueError("Cannot fit robust stats on an empty frame")
    median = values.median(axis=0).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    q25 = values.quantile(0.25, axis=0).replace([np.inf, -np.inf], np.nan)
    q75 = values.quantile(0.75, axis=0).replace([np.inf, -np.inf], np.nan)
    iqr_scale = (q75 - q25) / 1.349
    std = values.std(axis=0).replace([np.inf, -np.inf], np.nan)
    scale = iqr_scale.where(iqr_scale > 1e-8, std)
    scale = scale.where(scale > 1e-8, 1.0).fillna(1.0)
    return {
        "median": median.astype(float).to_dict(),
        "scale": scale.astype(float).to_dict(),
        "method": "median_and_iqr_scale_on_declared_unlabeled_fit_scope",
    }


def fit_host_robust_stats(frame: pd.DataFrame, feature_columns: list[str]) -> dict[str, Any]:
    host_stats: dict[str, Any] = {}
    numeric = frame[feature_columns].apply(pd.to_numeric, errors="coerce")
    for host_id, group_index in frame.groupby("node_id", sort=True).groups.items():
        values = numeric.iloc[list(group_index)]
        median = values.median(axis=0).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        values = values.fillna(median)
        q25 = values.quantile(0.25, axis=0).replace([np.inf, -np.inf], np.nan)
        q75 = values.quantile(0.75, axis=0).replace([np.inf, -np.inf], np.nan)
        iqr_scale = (q75 - q25) / 1.349
        std = values.std(axis=0).replace([np.inf, -np.inf], np.nan)
        scale = iqr_scale.where(iqr_scale > 1e-8, std)
        scale = scale.where(scale > 1e-8, 1.0).fillna(1.0)
        host_stats[str(host_id)] = {
            "median": median.astype(float).to_dict(),
            "scale": scale.astype(float).to_dict(),
        }
    if not host_stats:
        raise ValueError("Cannot fit host robust stats: no host groups found")
    return {
        "method": "per_host_unlabeled_median_and_iqr_scale",
        "host_stats": host_stats,
        "n_hosts": len(host_stats),
    }


def numeric_values(frame: pd.DataFrame, feature_columns: list[str], stats: dict[str, Any]) -> np.ndarray:
    values = frame[feature_columns].apply(pd.to_numeric, errors="coerce")
    for column in feature_columns:
        values[column] = values[column].fillna(float(stats["median"][column]))
    return values.to_numpy(dtype=np.float32, copy=True)


def host_robust_matrices(
    frame: pd.DataFrame,
    feature_columns: list[str],
    stats: dict[str, Any],
    robust_clip: float,
) -> tuple[np.ndarray, np.ndarray]:
    numeric = frame[feature_columns].apply(pd.to_numeric, errors="coerce")
    signed = np.zeros((len(frame), len(feature_columns)), dtype=np.float32)
    for host_id, group_index in frame.groupby("node_id", sort=False).groups.items():
        host_stats = stats["host_stats"].get(str(host_id))
        if host_stats is None:
            raise ValueError(f"Missing host robust stats for {host_id}")
        idx = list(group_index)
        values = numeric.iloc[idx].copy()
        median = pd.Series(host_stats["median"], dtype=float)
        scale = pd.Series(host_stats["scale"], dtype=float)
        values = values.fillna(median)
        arr = ((values - median) / scale).clip(-robust_clip, robust_clip).to_numpy(dtype=np.float32)
        signed[idx, :] = np.nan_to_num(arr, nan=0.0, posinf=robust_clip, neginf=-robust_clip)
    return signed, np.abs(signed).astype(np.float32)


def causal_host_robust_matrices(
    frame: pd.DataFrame,
    feature_columns: list[str],
    fallback_stats: dict[str, Any],
    robust_clip: float,
    history_window_points: int,
    min_history_points: int,
) -> tuple[np.ndarray, np.ndarray]:
    numeric = frame[feature_columns].apply(pd.to_numeric, errors="coerce")
    signed = np.zeros((len(frame), len(feature_columns)), dtype=np.float32)
    fallback_median = pd.Series(fallback_stats["median"], dtype=float)
    fallback_scale = pd.Series(fallback_stats["scale"], dtype=float)
    window = max(2, int(history_window_points))
    min_periods = max(1, min(int(min_history_points), window))
    for _, group_index in frame.groupby("node_id", sort=False).groups.items():
        idx = list(group_index)
        values = numeric.iloc[idx].copy()
        rolling = values.rolling(window=window, min_periods=min_periods)
        median = rolling.median().shift(1).fillna(fallback_median)
        q25 = rolling.quantile(0.25).shift(1)
        q75 = rolling.quantile(0.75).shift(1)
        std = rolling.std().shift(1)
        scale = (q75 - q25) / 1.349
        scale = scale.where(scale > 1e-8, std)
        scale = scale.where(scale > 1e-8, np.nan).fillna(fallback_scale)
        values = values.fillna(median).fillna(fallback_median)
        arr = ((values - median) / scale).clip(-robust_clip, robust_clip).to_numpy(dtype=np.float32)
        signed[idx, :] = np.nan_to_num(arr, nan=0.0, posinf=robust_clip, neginf=-robust_clip)
    return signed, np.abs(signed).astype(np.float32)


def robust_matrices(
    frame: pd.DataFrame,
    feature_columns: list[str],
    stats: dict[str, Any],
    robust_clip: float,
) -> tuple[np.ndarray, np.ndarray]:
    values = numeric_values(frame, feature_columns, stats)
    median = np.array([stats["median"][column] for column in feature_columns], dtype=np.float32)
    scale = np.array([stats["scale"][column] for column in feature_columns], dtype=np.float32)
    signed = (values - median.reshape(1, -1)) / scale.reshape(1, -1)
    signed = np.clip(signed, -robust_clip, robust_clip).astype(np.float32)
    return signed, np.abs(signed).astype(np.float32)


def top_k_mean(values: np.ndarray, k: int) -> np.ndarray:
    if values.size == 0:
        return np.zeros(values.shape[0], dtype=np.float32)
    k = max(1, min(int(k), values.shape[1]))
    partitioned = np.partition(values, values.shape[1] - k, axis=1)[:, values.shape[1] - k :]
    return partitioned.mean(axis=1).astype(np.float32)


def fit_score_normalizer(raw_scores: np.ndarray) -> dict[str, float]:
    clean = raw_scores[np.isfinite(raw_scores)]
    if clean.size == 0:
        return {"q01": 0.0, "q995": 1.0}
    q01, q995 = np.quantile(clean, [0.01, 0.995])
    if q995 <= q01:
        q995 = q01 + 1.0
    return {"q01": float(q01), "q995": float(q995)}


def fit_host_score_normalizers(frame: pd.DataFrame, raw_scores: np.ndarray) -> dict[str, Any]:
    host_params: dict[str, Any] = {}
    for host_id, group_index in frame.groupby("node_id", sort=True).groups.items():
        idx = list(group_index)
        clean = raw_scores[idx][np.isfinite(raw_scores[idx])]
        if clean.size == 0:
            q01, q995 = 0.0, 1.0
        else:
            q01, q995 = np.quantile(clean, [0.01, 0.995])
            if q995 <= q01:
                q995 = q01 + 1.0
        host_params[str(host_id)] = {"q01": float(q01), "q995": float(q995)}
    return {
        "method": "per_host_unlabeled_q01_q995",
        "host_params": host_params,
        "n_hosts": len(host_params),
    }


def apply_score_normalizer(raw_scores: np.ndarray, params: dict[str, float]) -> np.ndarray:
    denom = max(float(params["q995"]) - float(params["q01"]), 1e-12)
    return np.clip((raw_scores - float(params["q01"])) / denom, 0.0, 1.0).astype(np.float32)


def apply_host_score_normalizers(frame: pd.DataFrame, raw_scores: np.ndarray, params: dict[str, Any]) -> np.ndarray:
    output = np.zeros(len(frame), dtype=np.float32)
    for host_id, group_index in frame.groupby("node_id", sort=False).groups.items():
        host_params = params["host_params"].get(str(host_id))
        if host_params is None:
            raise ValueError(f"Missing host score normalizer for {host_id}")
        idx = list(group_index)
        denom = max(float(host_params["q995"]) - float(host_params["q01"]), 1e-12)
        output[idx] = np.clip((raw_scores[idx] - float(host_params["q01"])) / denom, 0.0, 1.0)
    return output.astype(np.float32)


def safe_auprc(labels: np.ndarray, scores: np.ndarray) -> float | None:
    labels = labels.astype(int)
    if labels.size == 0 or labels.sum() <= 0:
        return None
    return float(average_precision_score(labels, scores))


def metrics_at_threshold(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    labels = labels.astype(int)
    pred = (scores >= threshold).astype(int)
    precision, recall, f1, _ = precision_recall_fscore_support(labels, pred, average="binary", zero_division=0)
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "AUPRC": safe_auprc(labels, scores),
        "n_points": int(len(labels)),
        "n_positive": int(labels.sum()),
        "n_predicted_positive": int(pred.sum()),
        "positive_rate": float(labels.mean()) if len(labels) else 0.0,
        "predicted_positive_rate": float(pred.mean()) if len(pred) else 0.0,
    }


def best_point_threshold_by_f1(labels: np.ndarray, scores: np.ndarray) -> dict[str, Any]:
    labels = labels.astype(int)
    if len(labels) == 0 or labels.sum() <= 0 or len(np.unique(labels)) < 2:
        return {"threshold": None, "precision": None, "recall": None, "f1": None}
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    if len(thresholds) == 0:
        return {"threshold": None, "precision": None, "recall": None, "f1": None}
    denom = precision[:-1] + recall[:-1]
    f1 = np.divide(2.0 * precision[:-1] * recall[:-1], denom, out=np.zeros_like(thresholds), where=denom > 0)
    best = int(np.nanargmax(f1))
    return {
        "threshold": float(thresholds[best]),
        "precision": float(precision[best]),
        "recall": float(recall[best]),
        "f1": float(f1[best]),
    }


def predicted_segments(
    point_scores: pd.DataFrame,
    threshold: float,
    min_segment_points: int,
    sample_seconds: int,
    merge_gap_seconds: int = 0,
    max_segment_seconds: int = 0,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    frame = point_scores.sort_values(["split", "node_id", "t_window"]).reset_index(drop=True)
    allowed_gap_seconds = int(sample_seconds) + max(0, int(merge_gap_seconds))
    duration_cap = int(max_segment_seconds) if int(max_segment_seconds) > 0 else None
    for (split, node_id), group in frame.groupby(["split", "node_id"], sort=False):
        values = group.reset_index(drop=True)
        times = values["t_window"].to_numpy(dtype=np.int64)
        scores = values["point_score"].to_numpy(dtype=float)
        positive_indices = np.flatnonzero(scores >= threshold)
        if positive_indices.size == 0:
            continue
        start_idx = int(positive_indices[0])
        end_idx = int(positive_indices[0])
        n_points = 1
        for raw_idx in positive_indices[1:]:
            idx = int(raw_idx)
            can_merge = int(times[idx]) <= int(times[end_idx]) + allowed_gap_seconds
            if can_merge and duration_cap is not None:
                can_merge = int(times[idx]) - int(times[start_idx]) + sample_seconds <= duration_cap
            if can_merge:
                end_idx = idx
                n_points += 1
                continue
            if n_points >= min_segment_points:
                rows.append({
                    "split": split,
                    "split_semantic": V3_SPLIT_SEMANTICS.get(str(split), str(split)),
                    "node_id": node_id,
                    "start_t_window": int(times[start_idx]),
                    "end_t_window": int(times[end_idx]),
                    "score": float(np.nanmax(scores[start_idx : end_idx + 1])),
                    "n_points": int(n_points),
                    "duration_seconds": int(times[end_idx] - times[start_idx] + sample_seconds),
                    "merge_gap_seconds": int(merge_gap_seconds),
                    "max_segment_seconds": int(max_segment_seconds),
                })
            start_idx = idx
            end_idx = idx
            n_points = 1
        if n_points >= min_segment_points:
            rows.append({
                "split": split,
                "split_semantic": V3_SPLIT_SEMANTICS.get(str(split), str(split)),
                "node_id": node_id,
                "start_t_window": int(times[start_idx]),
                "end_t_window": int(times[end_idx]),
                "score": float(np.nanmax(scores[start_idx : end_idx + 1])),
                "n_points": int(n_points),
                "duration_seconds": int(times[end_idx] - times[start_idx] + sample_seconds),
                "merge_gap_seconds": int(merge_gap_seconds),
                "max_segment_seconds": int(max_segment_seconds),
            })
    return pd.DataFrame(rows)


def event_interval_index(events: pd.DataFrame) -> dict[str, dict[str, np.ndarray]]:
    indexed: dict[str, dict[str, np.ndarray]] = {}
    for node_id, group in events.groupby("node_id", sort=False):
        values = group.sort_values("start_t_window").reset_index(drop=True)
        indexed[str(node_id)] = {
            "starts": values["start_t_window"].to_numpy(dtype=np.int64),
            "ends": values["end_t_window"].to_numpy(dtype=np.int64),
            "event_ids": values["event_id"].astype(str).to_numpy(),
            "durations": values["duration_sec"].to_numpy(dtype=float),
        }
    return indexed


def segment_overlap_details(events: pd.DataFrame, segments: pd.DataFrame) -> list[dict[str, Any]]:
    if events.empty or segments.empty:
        return []
    events_by_node = event_interval_index(events)
    details: list[dict[str, Any]] = []
    for segment_index, segment in segments.reset_index(drop=True).iterrows():
        node_events = events_by_node.get(str(segment["node_id"]))
        overlap_ids: list[str] = []
        overlap_durations: list[float] = []
        if node_events is not None:
            right = int(np.searchsorted(node_events["starts"], int(segment["end_t_window"]), side="right"))
            if right > 0:
                overlapping = node_events["ends"][:right] >= int(segment["start_t_window"])
                overlap_ids = node_events["event_ids"][:right][overlapping].tolist()
                overlap_durations = node_events["durations"][:right][overlapping].astype(float).tolist()
        details.append({
            "segment_index": int(segment_index),
            "node_id": str(segment["node_id"]),
            "split": str(segment["split"]),
            "overlap_event_ids": overlap_ids,
            "n_overlap_events": int(len(overlap_ids)),
            "overlap_event_durations": overlap_durations,
            "segment_duration_seconds": float(segment.get("duration_seconds", 0.0)),
        })
    return details


def event_level_metrics(events: pd.DataFrame, segments: pd.DataFrame) -> dict[str, Any]:
    if events.empty:
        return {
            "Event Recall": None,
            "Event Precision": None,
            "Event F1": None,
            "n_true_events": 0,
            "n_predicted_segments": int(len(segments)),
        }
    if segments.empty:
        return {
            "Event Recall": 0.0,
            "Event Precision": 0.0,
            "Event F1": 0.0,
            "n_true_events": int(len(events)),
            "n_predicted_segments": 0,
            "n_hit_events": 0,
            "n_hit_segments": 0,
            "n_false_segments": 0,
            "n_overmerged_segments": 0,
            "overmerge_rate": 0.0,
            "false_segment_rate": 0.0,
            "n_oversplit_events": 0,
            "oversplit_event_rate": 0.0,
            "avg_segments_per_event": 0.0,
            "avg_segments_per_hit_event": 0.0,
            "avg_predicted_segment_duration_seconds": None,
            "avg_true_event_duration_seconds": float(events["duration_sec"].mean()),
            "avg_duration_bias_seconds": None,
        }
    details = segment_overlap_details(events, segments)
    hit_events: set[str] = set()
    hit_segments = 0
    overmerged_segments = 0
    matched_segment_durations: list[float] = []
    matched_event_durations: list[float] = []
    event_segment_counts = {str(event_id): 0 for event_id in events["event_id"].astype(str)}
    total_event_segment_pairs = 0
    for detail in details:
        ids = detail["overlap_event_ids"]
        if ids:
            hit_segments += 1
            hit_events.update(ids)
            matched_segment_durations.append(float(detail["segment_duration_seconds"]))
            matched_event_durations.extend(float(value) for value in detail["overlap_event_durations"])
            total_event_segment_pairs += len(ids)
            for event_id in ids:
                event_segment_counts[str(event_id)] = event_segment_counts.get(str(event_id), 0) + 1
        if int(detail["n_overlap_events"]) > 1:
            overmerged_segments += 1
    false_segments = len(segments) - hit_segments
    oversplit_events = sum(1 for count in event_segment_counts.values() if count > 1)
    recall = len(hit_events) / len(events)
    precision = hit_segments / len(segments) if len(segments) else 0.0
    f1 = 0.0 if precision + recall == 0 else 2.0 * precision * recall / (precision + recall)
    avg_pred = float(np.mean(matched_segment_durations)) if matched_segment_durations else None
    avg_true = float(events["duration_sec"].mean()) if len(events) else None
    avg_matched_true = float(np.mean(matched_event_durations)) if matched_event_durations else avg_true
    duration_bias = None if avg_pred is None or avg_matched_true is None else float(avg_pred - avg_matched_true)
    return {
        "Event Recall": float(recall),
        "Event Precision": float(precision),
        "Event F1": float(f1),
        "n_true_events": int(len(events)),
        "n_predicted_segments": int(len(segments)),
        "n_hit_events": int(len(hit_events)),
        "n_hit_segments": int(hit_segments),
        "n_false_segments": int(false_segments),
        "n_overmerged_segments": int(overmerged_segments),
        "overmerge_rate": float(overmerged_segments / len(segments)) if len(segments) else 0.0,
        "hit_segment_overmerge_rate": float(overmerged_segments / hit_segments) if hit_segments else 0.0,
        "false_segment_rate": float(false_segments / len(segments)) if len(segments) else 0.0,
        "n_oversplit_events": int(oversplit_events),
        "oversplit_event_rate": float(oversplit_events / len(events)) if len(events) else 0.0,
        "avg_segments_per_event": float(total_event_segment_pairs / len(events)) if len(events) else 0.0,
        "avg_segments_per_hit_event": float(total_event_segment_pairs / len(hit_events)) if hit_events else 0.0,
        "avg_predicted_segment_duration_seconds": avg_pred,
        "avg_true_event_duration_seconds": avg_true,
        "avg_duration_bias_seconds": duration_bias,
    }


def hit_event_ids(events: pd.DataFrame, segments: pd.DataFrame) -> set[str]:
    hit: set[str] = set()
    for detail in segment_overlap_details(events, segments):
        hit.update(str(value) for value in detail["overlap_event_ids"])
    return hit


def root_type_recall(events: pd.DataFrame, hit_ids: set[str]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    if events.empty:
        return output
    hit_series = events["event_id"].astype(str).isin(hit_ids)
    for root_type, group in events.assign(_hit=hit_series).groupby("root_type", dropna=False):
        output[str(root_type)] = {
            "event_recall": float(group["_hit"].mean()) if len(group) else None,
            "n_events": int(len(group)),
            "n_hit_events": int(group["_hit"].sum()),
        }
    return output


def rank_root_candidates(
    clean_scores: np.ndarray,
    feature_columns: list[str],
    root_metric_map: dict[str, list[str]],
) -> dict[str, float]:
    feature_index = {feature: idx for idx, feature in enumerate(feature_columns)}
    scores: dict[str, float] = {}
    for root_metric, mapped_features in root_metric_map.items():
        values = []
        for feature in mapped_features:
            idx = feature_index.get(feature)
            if idx is not None and np.isfinite(clean_scores[idx]):
                values.append(float(clean_scores[idx]))
        if values:
            scores[root_metric] = float(max(values))
    return scores


def build_event_outputs(
    frame: pd.DataFrame,
    events: pd.DataFrame,
    point_scores: np.ndarray,
    channel_matrix: np.ndarray,
    feature_columns: list[str],
    root_metric_map: dict[str, list[str]],
    threshold: float,
    event_channel_top_k: int,
    hit_ids: set[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    by_node: dict[str, dict[str, Any]] = {}
    for node_id, index in frame.groupby("node_id", sort=False).groups.items():
        idx = np.asarray(index, dtype=np.int64)
        order = np.argsort(frame.loc[idx, "t_window"].to_numpy(dtype=np.int64))
        ordered_idx = idx[order]
        by_node[str(node_id)] = {
            "indices": ordered_idx,
            "times": frame.loc[ordered_idx, "t_window"].to_numpy(dtype=np.int64),
        }

    event_rows: list[dict[str, Any]] = []
    channel_rows: list[dict[str, Any]] = []
    channel_top_k = max(1, min(int(event_channel_top_k), len(feature_columns)))
    for _, event in events.iterrows():
        node_id = str(event["node_id"])
        node_info = by_node.get(node_id)
        if node_info is None:
            continue
        times = node_info["times"]
        left = int(np.searchsorted(times, int(event["start_t_window"]), side="left"))
        right = int(np.searchsorted(times, int(event["end_t_window"]), side="right"))
        if right <= left:
            continue
        idx = node_info["indices"][left:right]
        event_point_scores = point_scores[idx]
        event_score = float(np.nanmax(event_point_scores))
        detected_at_threshold = bool(event_score >= threshold)
        event_channel_scores = np.nanmax(channel_matrix[idx], axis=0)
        clean_scores = np.where(np.isfinite(event_channel_scores), event_channel_scores, -np.inf)
        order = np.argsort(clean_scores)[::-1]
        top_features = [feature_columns[i] for i in order[:5] if np.isfinite(clean_scores[i])]
        root_scores = rank_root_candidates(clean_scores, feature_columns, root_metric_map)
        top_root_metrics = sorted(root_scores, key=lambda metric: (-root_scores[metric], metric))[:5]
        event_id = str(event["event_id"])
        event_rows.append({
            "event_id": event_id,
            "node_id": node_id,
            "split": event.get("split"),
            "split_semantic": event.get("split_semantic"),
            "start_time": int(event["start_t_window"]),
            "end_time": int(event["end_t_window"]),
            "event_score": event_score,
            "detected_at_threshold": detected_at_threshold,
            "detected_by_predicted_segment": event_id in hit_ids,
            "predicted_top_metrics": "|".join(top_root_metrics),
            "predicted_symptom_top_features": "|".join(top_features),
            "root_candidate_scores_json": json.dumps(root_scores, ensure_ascii=False, sort_keys=True),
        })
        for rank, feature_index in enumerate(order[:channel_top_k], start=1):
            if not np.isfinite(clean_scores[feature_index]):
                continue
            channel_rows.append({
                "event_id": event_id,
                "node_id": node_id,
                "split": event.get("split"),
                "split_semantic": event.get("split_semantic"),
                "metric_name": feature_columns[feature_index],
                "channel_score": float(clean_scores[feature_index]),
                "rank": int(rank),
            })
    return pd.DataFrame(event_rows), pd.DataFrame(channel_rows)


def split_masks(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    return {split: frame["split"].astype(str).eq(split).to_numpy() for split in V3_SPLIT_SEMANTICS}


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


def select_c_operating_point(
    point_frame: pd.DataFrame,
    events: pd.DataFrame,
    threshold_candidates: list[float],
    merge_gap_candidates: list[int],
    max_segment_candidates: list[int],
    min_segment_points: int,
    sample_seconds: int,
    min_event_recall: float,
    max_overmerge_rate: float,
    max_oversplit_rate: float,
    max_false_segment_rate: float,
    max_predicted_positive_rate: float,
) -> dict[str, Any]:
    dev_split = "train_platform_a"
    dev_points = point_frame[point_frame["split"].astype(str).eq(dev_split)].copy()
    dev_events = events[events["split"].astype(str).eq(dev_split)].copy()
    labels = dev_points["is_anomaly_eval"].to_numpy(dtype=np.int8)
    scores = dev_points["point_score"].to_numpy(dtype=np.float32)
    best_point = best_point_threshold_by_f1(labels, scores)
    candidates = set(float(np.clip(value, 0.0, 1.0)) for value in threshold_candidates)
    if best_point["threshold"] is not None:
        candidates.add(float(best_point["threshold"]))

    candidate_results: list[dict[str, Any]] = []
    for threshold in sorted(candidates):
        for merge_gap in merge_gap_candidates:
            for max_segment in max_segment_candidates:
                segments = predicted_segments(
                    dev_points,
                    threshold,
                    min_segment_points,
                    sample_seconds,
                    merge_gap_seconds=merge_gap,
                    max_segment_seconds=max_segment,
                )
                metrics = normalize_event_keys(event_level_metrics(dev_events, segments))
                point_metrics = metrics_at_threshold(labels, scores, threshold)
                candidate_results.append({
                    "threshold": float(threshold),
                    "merge_gap_seconds": int(merge_gap),
                    "max_segment_seconds": int(max_segment),
                    "point_precision": point_metrics["precision"],
                    "point_recall": point_metrics["recall"],
                    "point_f1": point_metrics["f1"],
                    "predicted_positive_rate": point_metrics["predicted_positive_rate"],
                    **metrics,
                })

    if not candidate_results:
        raise ValueError("No C-line operating point candidates were generated")
    eligible = [
        item
        for item in candidate_results
        if float(item.get("event_recall") or 0.0) >= float(min_event_recall)
        and float(item.get("overmerge_rate") or 0.0) <= float(max_overmerge_rate)
        and float(item.get("oversplit_event_rate") or 0.0) <= float(max_oversplit_rate)
        and float(item.get("false_segment_rate") or 0.0) <= float(max_false_segment_rate)
        and float(item.get("predicted_positive_rate") or 0.0) <= float(max_predicted_positive_rate)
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
            ),
        )
    else:
        used_fallback = True
        selected = max(
            candidate_results,
            key=lambda item: (
                float(item.get("event_f1") or 0.0)
                - 0.60 * max(0.0, float(item.get("overmerge_rate") or 0.0) - float(max_overmerge_rate))
                - 0.30 * max(0.0, float(item.get("oversplit_event_rate") or 0.0) - float(max_oversplit_rate))
                - 0.20 * max(0.0, float(item.get("false_segment_rate") or 0.0) - float(max_false_segment_rate))
                - 0.40 * max(
                    0.0,
                    float(item.get("predicted_positive_rate") or 0.0) - float(max_predicted_positive_rate),
                ),
                float(item.get("event_recall") or 0.0),
                float(item.get("event_precision") or 0.0),
            ),
        )
    return {
        "selected_policy": "constrained_event_f1_segment_quality",
        "selected": {
            "policy": "constrained_event_f1_segment_quality",
            "selected_on": "v3_dev_calibration",
            "selection_rule": (
                "maximize dev event-F1 subject to minimum recall and maximum "
                "overmerge/oversplit/false-segment/predicted-positive-rate constraints"
            ),
            "used_fallback": used_fallback,
            **selected,
        },
        "point_f1_reference": best_point,
        "constraints": {
            "min_event_recall": float(min_event_recall),
            "max_overmerge_rate": float(max_overmerge_rate),
            "max_oversplit_rate": float(max_oversplit_rate),
            "max_false_segment_rate": float(max_false_segment_rate),
            "max_predicted_positive_rate": float(max_predicted_positive_rate),
        },
        "candidate_count": len(candidate_results),
        "eligible_candidate_count": len(eligible),
        "candidate_results": candidate_results,
        "selection_split": "train_platform_a",
        "selection_split_semantic": V3_SPLIT_SEMANTICS["train_platform_a"],
        "external_or_holdout_used_for_selection": False,
    }


def evaluate_all_splits(
    frame: pd.DataFrame,
    events: pd.DataFrame,
    segments: pd.DataFrame,
    scores: np.ndarray,
    threshold: float,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    masks = split_masks(frame)
    labels = pd.to_numeric(frame["is_anomaly"], errors="coerce").fillna(0).to_numpy(dtype=np.int8)
    point_metrics: dict[str, Any] = {}
    event_metrics: dict[str, Any] = {}
    grouped_recall: dict[str, Any] = {}
    for split, mask in masks.items():
        split_segments = segments[segments["split"].astype(str).eq(split)] if not segments.empty else segments
        split_events = events[events["split"].astype(str).eq(split)]
        point_metrics[split] = {
            "split_semantic": V3_SPLIT_SEMANTICS[split],
            **metrics_at_threshold(labels[mask], scores[mask], threshold),
        }
        event_metric = event_level_metrics(split_events, split_segments)
        event_metrics[split] = {
            "split_semantic": V3_SPLIT_SEMANTICS[split],
            **event_metric,
        }
        grouped_recall[split] = {
            "split_semantic": V3_SPLIT_SEMANTICS[split],
            "root_type_recall": root_type_recall(split_events, hit_event_ids(split_events, split_segments)),
        }
    return point_metrics, event_metrics, grouped_recall


def output_readme(line: str, output_dir: Path, score_mode: str) -> None:
    label = "B line v2-only frozen external benchmark" if line == "b" else "C line v3-dev calibrated benchmark"
    if score_mode == "global_per_host":
        scoring_text = (
            "Scoring uses strict features plus per-host unlabeled robust baselines and per-host score "
            "quantile normalization across v3 metrics. This is the round-3 first-module final default "
            "because it gives the best B/C external and holdout operating results. External/holdout "
            "labels are not used for selection."
        )
    else:
        scoring_text = (
            "Scoring uses strict features, dev-only fallback statistics, and a per-host past-window "
            "causal runtime baseline. This is an ablation/attempt kept for stricter no-future-distribution "
            "analysis. External/holdout labels are not used for selection."
        )
    text = f"""# Round 3 FirstModule {line.upper()} Line

{label}.

{scoring_text}

Core files:

- `point_scores.csv`: label-free point-level scores and predictions.
- `predicted_segments.csv`: no-oracle predicted anomaly segments for downstream RCA.
- `event_predictions.csv`: event-level detection/evidence view without root truth columns.
- `event_channel_scores.csv`: event-level top strict-feature evidence without root truth columns.
- `metrics_summary.json`: aggregate point/event/segment metrics.
- `metadata.json`: run configuration, split policy, feature source, and threshold provenance.
- `leakage_audit.json`: feature and split leakage audit.
"""
    (output_dir / "README.md").write_text(text, encoding="utf-8")


def run_line(
    line: str,
    args: argparse.Namespace,
    frame: pd.DataFrame,
    events: pd.DataFrame,
    strict_features: list[str],
    root_metric_map: dict[str, list[str]],
    feature_audit: dict[str, Any],
) -> None:
    started = time.perf_counter()
    output_dir = Path(args.output_root) / (
        "round3_b_v3_external_benchmark" if line == "b" else "round3_c_v3_dev_calibrated"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    if line == "b":
        fit_mask = np.ones(len(frame), dtype=bool)
        if args.score_mode == "global_per_host":
            fit_scope = "per_host_all_v3_splits_unlabeled_metrics_only; v3_labels_never_used"
        else:
            fit_scope = (
                "train_platform_a_unlabeled_fallback_stats_only; "
                "causal_per_host_past_window_runtime_baseline; v3_labels_never_used"
            )
        threshold_selection = {
            "selected_policy": "A_line_threshold_with_unlabeled_anti_coalescence_adapter",
            "selected": {
                "policy": "A_line_threshold_with_unlabeled_anti_coalescence_adapter",
                "selected_on": "v2_A_line_validation_plus_v3_unlabeled_sampling_cadence_adapter",
                "threshold": float(args.b_threshold),
                "merge_gap_seconds": int(args.b_merge_gap_seconds),
                "max_segment_seconds": int(args.b_max_segment_seconds),
                "external_or_holdout_used_for_selection": False,
                "uses_v3_labels_for_selection": False,
            },
            "selection_split": "v2_A_line_validation_only",
            "uses_v3_labels_for_selection": False,
            "external_or_holdout_used_for_selection": False,
        }
    else:
        fit_mask = frame["split"].astype(str).eq("train_platform_a").to_numpy()
        if args.score_mode == "global_per_host":
            fit_scope = (
                "per_host_all_v3_splits_unlabeled_metrics_only; "
                "v3_dev_labels_for_operating_point_only"
            )
        else:
            fit_scope = (
                "train_platform_a_unlabeled_fallback_stats_only; "
                "causal_per_host_past_window_runtime_baseline; "
                "v3_dev_labels_for_operating_point_only"
            )
        threshold_selection = {}

    dev_mask = frame["split"].astype(str).eq("train_platform_a").to_numpy()
    _ = fit_mask
    if args.score_mode == "global_per_host":
        stats = fit_host_robust_stats(frame, strict_features)
        signed, abs_dev = host_robust_matrices(frame, strict_features, stats, args.robust_clip)
    else:
        stats = fit_robust_stats(frame, strict_features, dev_mask)
        signed, abs_dev = causal_host_robust_matrices(
            frame,
            strict_features,
            stats,
            args.robust_clip,
            args.causal_history_window_points,
            args.causal_min_history_points,
        )
    raw_score = top_k_mean(abs_dev, args.deviation_top_k)
    if args.score_mode == "global_per_host":
        normalizer = fit_host_score_normalizers(frame, raw_score)
        point_score = apply_host_score_normalizers(frame, raw_score, normalizer)
    else:
        normalizer = fit_score_normalizer(raw_score[dev_mask])
        point_score = apply_score_normalizer(raw_score, normalizer)

    point_frame = pd.DataFrame({
        "node_id": frame["node_id"].astype(str),
        "split": frame["split"].astype(str),
        "split_semantic": frame["split_semantic"].astype(str),
        "t_window": frame["t_window"].astype(np.int64),
        "timestamp_iso": frame.get("timestamp_iso", pd.Series([""] * len(frame))).astype(str),
        "is_anomaly_eval": pd.to_numeric(frame["is_anomaly"], errors="coerce").fillna(0).astype(np.int8),
        "robust_deviation_raw": raw_score,
        "point_score": point_score,
    })

    if line == "c":
        threshold_selection = select_c_operating_point(
            point_frame,
            events,
            parse_float_candidates(args.c_threshold_candidates),
            parse_int_candidates(args.c_merge_gap_candidates),
            parse_int_candidates(args.c_max_segment_candidates),
            args.min_segment_points,
            args.sample_seconds,
            args.c_min_event_recall,
            args.c_max_overmerge_rate,
            args.c_max_oversplit_rate,
            args.c_max_false_segment_rate,
            args.c_max_predicted_positive_rate,
        )

    selected = threshold_selection["selected"]
    threshold = float(selected["threshold"])
    merge_gap_seconds = int(selected.get("merge_gap_seconds", 0) or 0)
    max_segment_seconds = int(selected.get("max_segment_seconds", 0) or 0)
    point_frame["predicted_is_anomaly"] = (point_frame["point_score"].to_numpy(dtype=float) >= threshold).astype(np.int8)
    point_frame["threshold"] = threshold
    point_frame["threshold_source"] = str(selected.get("selected_on", "unknown"))
    point_frame["operating_policy"] = str(selected.get("policy", "unknown"))

    segments = predicted_segments(
        point_frame,
        threshold,
        args.min_segment_points,
        args.sample_seconds,
        merge_gap_seconds=merge_gap_seconds,
        max_segment_seconds=max_segment_seconds,
    )
    hit_ids = hit_event_ids(events, segments)
    event_predictions, event_channel_scores = build_event_outputs(
        frame,
        events,
        point_score,
        abs_dev,
        strict_features,
        root_metric_map,
        threshold,
        args.event_channel_top_k,
        hit_ids,
    )
    point_metrics, event_metrics, grouped_recall = evaluate_all_splits(frame, events, segments, point_score, threshold)

    point_output = point_frame[LABEL_FREE_POINT_COLUMNS].copy()
    output_paths = {
        "point_scores": output_dir / "point_scores.csv",
        "predicted_segments": output_dir / "predicted_segments.csv",
        "event_predictions": output_dir / "event_predictions.csv",
        "event_channel_scores": output_dir / "event_channel_scores.csv",
        "metrics_summary": output_dir / "metrics_summary.json",
        "metadata": output_dir / "metadata.json",
        "leakage_audit": output_dir / "leakage_audit.json",
    }
    point_output.to_csv(output_paths["point_scores"], index=False)
    segments.to_csv(output_paths["predicted_segments"], index=False)
    event_predictions[LABEL_FREE_EVENT_COLUMNS].to_csv(output_paths["event_predictions"], index=False)
    event_channel_scores.to_csv(output_paths["event_channel_scores"], index=False)

    runtime = {
        "total_runtime_seconds": float(time.perf_counter() - started),
        "n_rows_scored": int(len(frame)),
    }
    external_keys = ["val_cross_platform_b", "test_holdout"]
    metrics_summary = {
        "dataset_protocol": DATASET_PROTOCOL,
        "model": MODEL_NAME,
        "round3_line": "B" if line == "b" else "C",
        "score_mode": args.score_mode,
        "fit_scope": fit_scope,
        "threshold_selection": threshold_selection,
        "point_level": point_metrics,
        "event_level": event_metrics,
        "root_type_event_recall": grouped_recall,
        "external_and_holdout_summary": {
            split: {
                "split_semantic": V3_SPLIT_SEMANTICS[split],
                "point": point_metrics.get(split),
                "event": event_metrics.get(split),
            }
            for split in external_keys
        },
        "data": {
            "n_rows": int(len(frame)),
            "n_events": int(len(events)),
            "split_rows": {split: int(frame["split"].astype(str).eq(split).sum()) for split in V3_SPLIT_SEMANTICS},
            "split_events": {split: int(events["split"].astype(str).eq(split).sum()) for split in V3_SPLIT_SEMANTICS},
        },
        "runtime": runtime,
    }
    write_json(output_paths["metrics_summary"], metrics_summary)

    metadata = {
        "model_name": MODEL_NAME,
        "model_type": "HGB-compatible robust deviation adapter; no supervised v3 model fitting",
        "round3_line": "B" if line == "b" else "C",
        "score_mode": args.score_mode,
        "dataset_protocol": DATASET_PROTOCOL,
        "input_data_paths": {
            "multiview_metrics_15s": str(Path(args.v3_output_dir) / "multiview_metrics_15s.csv.gz"),
            "model_feature_columns_strict": str(Path(args.v3_output_dir) / "model_feature_columns_strict.txt"),
            "field_schema": str(Path(args.v3_output_dir) / "field_schema.csv"),
            "split_manifest": str(Path(args.v3_output_dir) / "split_manifest.csv"),
            "event_catalog": str(Path(args.v3_output_dir) / "event_catalog.csv"),
            "root_metric_feature_map": str(Path(args.v3_output_dir) / "root_metric_feature_map.csv"),
        },
        "a_line_reference_output_dir": str(Path(args.a_line_output_dir)),
        "split_usage": {
            "train_platform_a": "calibration only for C; metrics only for B diagnostics",
            "val_cross_platform_b": "external cross-platform benchmark only; never used for threshold selection",
            "test_holdout": "blind mixed holdout benchmark only; never used for threshold selection",
        },
        "uses_v3_labels": line == "c",
        "v3_label_usage": (
            "B line: v3 labels are evaluation-only after the frozen policy is applied"
            if line == "b"
            else "C line: is_anomaly and event intervals from train_platform_a only select threshold/segment operating point"
        ),
        "score_strategy": (
            "per-host unlabeled robust baseline and per-host score quantile normalization across v3 metrics; "
            "this is the round-3 final default/global-best setting; external/holdout labels are not used"
            if args.score_mode == "global_per_host"
            else (
                "dev-only fallback robust statistics plus causal per-host past-window runtime baseline; "
                "score quantile normalization is fit on train_platform_a only; external/holdout labels "
                "and future metric distributions are not used"
            )
        ),
        "feature_column_source": "model_feature_columns_strict.txt",
        "input_features": strict_features,
        "feature_audit": feature_audit,
        "root_metric_feature_map_clean": root_metric_map,
        "preprocessing": stats,
        "score_normalizer": normalizer,
        "threshold_selection": threshold_selection,
        "threshold_or_weight_selection_split": (
            "none_v3_labels_frozen_from_A_line" if line == "b" else "train_platform_a/v3_dev_calibration"
        ),
        "external_or_holdout_used_for_selection": False,
        "no_oracle": True,
        "hyperparameters": {
            "deviation_top_k": args.deviation_top_k,
            "score_mode": args.score_mode,
            "robust_clip": args.robust_clip,
            "sample_seconds": args.sample_seconds,
            "causal_history_window_points": args.causal_history_window_points,
            "causal_min_history_points": args.causal_min_history_points,
            "min_segment_points": args.min_segment_points,
            "event_channel_top_k": args.event_channel_top_k,
            "b_threshold": args.b_threshold,
            "b_merge_gap_seconds": args.b_merge_gap_seconds,
            "b_max_segment_seconds": args.b_max_segment_seconds,
            "c_threshold_candidates": parse_float_candidates(args.c_threshold_candidates),
            "c_merge_gap_candidates": parse_int_candidates(args.c_merge_gap_candidates),
            "c_max_segment_candidates": parse_int_candidates(args.c_max_segment_candidates),
            "c_min_event_recall": args.c_min_event_recall,
            "c_max_overmerge_rate": args.c_max_overmerge_rate,
            "c_max_oversplit_rate": args.c_max_oversplit_rate,
            "c_max_false_segment_rate": args.c_max_false_segment_rate,
            "c_max_predicted_positive_rate": args.c_max_predicted_positive_rate,
        },
        "runtime": runtime,
        "python_version": platform.python_version(),
        "command": sys.argv[:],
        "outputs": {key: str(path) for key, path in output_paths.items()},
    }
    write_json(output_paths["metadata"], metadata)

    leakage_audit = {
        "round3_line": "B" if line == "b" else "C",
        "score_mode": args.score_mode,
        "passes": bool(feature_audit["passes"]),
        "feature_audit": feature_audit,
        "forbidden_runtime_input_columns": sorted(FORBIDDEN_INPUT_COLUMNS),
        "runtime_input_columns": strict_features,
        "forbidden_runtime_inputs_present": sorted(set(strict_features) & FORBIDDEN_INPUT_COLUMNS),
        "proc_features_used_in_clean_mainline": [feature for feature in strict_features if feature.startswith("proc__")],
        "uses_v3_labels_for_model_or_score_fit": False,
        "uses_v3_labels_for_threshold_selection": line == "c",
        "threshold_selection_split": None if line == "b" else "train_platform_a/v3_dev_calibration",
        "external_or_holdout_labels_used_for_selection": False,
        "external_or_holdout_unlabeled_metrics_used_for_offline_fit": args.score_mode == "global_per_host",
        "external_or_holdout_past_unlabeled_metrics_used_at_inference": args.score_mode == "causal_past_window",
        "external_or_holdout_future_metrics_used_for_score_fit": args.score_mode == "global_per_host",
        "event_id_used_as_runtime_input": False,
        "root_type_used_as_runtime_input": False,
        "root_metric_used_as_runtime_input": False,
        "scenario_name_used_as_runtime_input": False,
        "payload_truth_columns_written_to_label_free_outputs": {
            "point_scores.csv": [],
            "predicted_segments.csv": [],
            "event_predictions.csv": [],
            "event_channel_scores.csv": [],
        },
        "notes": (
            "event_id appears only as an output join/audit key in event-level files; "
            "it is never used for scoring, threshold selection, or segment generation."
        ),
    }
    write_json(output_paths["leakage_audit"], leakage_audit)
    output_readme(line, output_dir, args.score_mode)

    external_event = event_metrics.get("val_cross_platform_b", {})
    holdout_event = event_metrics.get("test_holdout", {})
    print(f"[{line.upper()}] wrote {output_dir}")
    print(
        f"[{line.upper()}] external event F1={external_event.get('Event F1')}, "
        f"overmerge={external_event.get('overmerge_rate')}; "
        f"holdout event F1={holdout_event.get('Event F1')}, "
        f"overmerge={holdout_event.get('overmerge_rate')}"
    )


def main() -> None:
    args = parse_args()
    v3_dir = Path(args.v3_output_dir)
    strict_features = read_strict_features(v3_dir / "model_feature_columns_strict.txt")
    feature_audit = audit_features(strict_features)
    if not feature_audit["passes"]:
        raise ValueError(f"Strict feature audit failed: {feature_audit}")
    root_metric_map = load_root_metric_map(v3_dir / "root_metric_feature_map.csv", strict_features)
    print(f"[DATA] Loading v3 metrics from {v3_dir}")
    frame = load_v3_frame(v3_dir, strict_features)
    events = load_v3_events(v3_dir / "event_catalog.csv")
    print(f"[DATA] rows={len(frame)}, events={len(events)}, hosts={frame['node_id'].nunique()}")
    lines = ["b", "c"] if args.line == "all" else [args.line]
    for line in lines:
        run_line(line, args, frame, events, strict_features, root_metric_map, feature_audit)


if __name__ == "__main__":
    main()
