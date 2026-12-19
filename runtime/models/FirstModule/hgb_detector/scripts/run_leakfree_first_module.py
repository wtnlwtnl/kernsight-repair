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
from sklearn.metrics import (
    average_precision_score,
    precision_recall_curve,
    precision_recall_fscore_support,
    roc_auc_score,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
MODELS_ROOT = PROJECT_ROOT.parents[2] / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.dataset_registry import get_dataset_spec  # noqa: E402


def resolve_source_repo_root() -> Path:
    for parent in [PROJECT_ROOT, *PROJECT_ROOT.parents]:
        if (parent / "OS-dataset" / "AMTrace-v2 Complex").exists():
            return parent
        candidate = parent / "project3136859-388481"
        if (candidate / "OS-dataset" / "AMTrace-v2 Complex").exists():
            return candidate
    return Path("/public/home/ltq_sx/model/project3136859-388481")


SOURCE_REPO_ROOT = resolve_source_repo_root()

from pro46_moment_smd.amtrace import (  # noqa: E402
    DATASET_PROTOCOL,
    assert_safe_feature_columns,
    audit_feature_columns,
    iter_metrics_chunks,
    load_events,
    load_split_manifest,
    read_metrics_header,
    resolve_amtrace_paths,
)


MODEL_NAME = "AMTrace-LeakFree-FirstModule-HGB-Fusion"

SAFE_DYNAMIC_FEATURES = [
    "core_sample_rows",
    "instructions_sum",
    "cycles_sum",
    "ref_cycles_sum",
    "llc_misses_sum",
    "ipc",
    "cpi",
    "mpki",
    "freq_ratio",
    "uncore_sample_rows",
    "mem_read_bw_sum_mibs",
    "mem_write_bw_sum_mibs",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "mem_latency_max_ns",
    "socket_latency_skew",
    "socket_bw_skew",
    "num_container_total",
    "num_container_cpuset",
    "num_container_cpushare",
    "num_container_batch",
    "num_container_batch_set",
    "num_container_batch_share",
    "num_container_biz",
    "num_container_sys",
    "num_container_other",
    "pod_cpu_spec_sum",
    "pod_mem_spec_sum",
    "cpushare_ratio",
    "batch_ratio",
]

CONTEXT_COLUMNS = [
    "node_id",
    "t_window",
    "t_window_end",
    "split",
    "is_anomaly",
    "event_id",
    "root_type",
    "root_metric",
    "label_confidence_v2",
    "label_quality",
    "suggested_root_metric_top3",
]

LABEL_FREE_EVENT_COLUMNS = [
    "event_id",
    "node_id",
    "split",
    "start_time",
    "end_time",
    "event_score",
    "detected_at_val_threshold",
    "predicted_top_metrics",
    "predicted_symptom_top_metrics",
    "root_candidate_scores_json",
]

ROOT_DIRECTION = {
    "ipc": -1.0,
    "freq_ratio": -1.0,
    "cpi": 1.0,
    "mpki": 1.0,
    "mem_bw_total_mibs": 1.0,
    "mem_latency_avg_ns": 1.0,
    "mem_latency_max_ns": 1.0,
    "socket_latency_skew": 1.0,
    "socket_bw_skew": 1.0,
}

ROOT_CAUSE_CANDIDATE_METRICS = [
    "freq_ratio",
    "cpi",
    "mpki",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "socket_latency_skew",
    "socket_bw_skew",
]

BIDIRECTIONAL_ATTRIBUTION_METRICS = {"freq_ratio"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Leak-free AMTrace first-module detector with train/val calibrated threshold."
    )
    parser.add_argument("--dataset", default="amtrace-v2-complex")
    parser.add_argument("--data_root", default=None)
    parser.add_argument("--output_dir", default="outputs/final_round2_eventop")
    parser.add_argument("--node_limit", type=int, help="Optional smoke test: nodes per split")
    parser.add_argument("--chunksize", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=13)
    parser.add_argument("--max_iter", type=int, default=420)
    parser.add_argument("--learning_rate", type=float, default=0.045)
    parser.add_argument("--max_leaf_nodes", type=int, default=63)
    parser.add_argument("--min_samples_leaf", type=int, default=40)
    parser.add_argument("--l2_regularization", type=float, default=0.01)
    parser.add_argument("--max_train_rows", type=int, default=0, help="0 means use all train rows")
    parser.add_argument("--deviation_top_k", type=int, default=3)
    parser.add_argument("--robust_clip", type=float, default=20.0)
    parser.add_argument("--fusion_grid_step", type=float, default=0.1)
    parser.add_argument("--min_segment_points", type=int, default=1)
    parser.add_argument("--event_channel_top_k", type=int, default=10)
    parser.add_argument(
        "--operating_policy",
        choices=["point_f1", "event_f1", "event_recall_floor"],
        default="event_f1",
        help="Val-only deployment operating point used for predicted points and segments.",
    )
    parser.add_argument("--event_recall_floor", type=float, default=0.80)
    parser.add_argument(
        "--event_threshold_candidates",
        default="0.40,0.425,0.45,0.475,0.50,0.525,0.55,0.575,0.60,0.625,0.65",
        help="Comma-separated threshold candidates scanned on validation events.",
    )
    parser.add_argument(
        "--segment_merge_gap_candidates",
        default="0,120,240,300",
        help="Comma-separated false-gap seconds allowed when merging predicted segment positives.",
    )
    parser.add_argument(
        "--segment_max_duration_candidates",
        default="900,1200,1800",
        help="Comma-separated max segment duration seconds for val event operating-point search.",
    )
    args = parser.parse_args()
    if args.data_root is None:
        args.data_root = str(get_dataset_spec(args.dataset).dataset_dir)
    return args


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
    candidates: list[float] = []
    for item in str(value).split(","):
        item = item.strip()
        if not item:
            continue
        candidates.append(float(item))
    return sorted(set(candidates))


def parse_int_candidates(value: str) -> list[int]:
    candidates: list[int] = []
    for item in str(value).split(","):
        item = item.strip()
        if not item:
            continue
        candidates.append(int(float(item)))
    return sorted(set(candidates))


def load_metrics_frame(paths, feature_columns: list[str], chunksize: int, node_limit: int | None) -> pd.DataFrame:
    header = read_metrics_header(paths.metrics_files)
    usecols = [column for column in CONTEXT_COLUMNS + feature_columns if column in header]
    frames: list[pd.DataFrame] = []
    for chunk in iter_metrics_chunks(paths.metrics_files, usecols=usecols, chunksize=chunksize):
        frames.append(chunk)
    if not frames:
        raise ValueError("No AMTrace rows were loaded")
    frame = pd.concat(frames, ignore_index=True)
    frame["node_id"] = frame["node_id"].astype(str)
    frame["split"] = frame["split"].astype(str)
    if node_limit is not None:
        selected_nodes: set[str] = set()
        for split in ("train", "val", "test"):
            split_nodes = sorted(frame.loc[frame["split"].eq(split), "node_id"].unique().tolist())
            selected_nodes.update(split_nodes[: int(node_limit)])
        frame = frame[frame["node_id"].isin(selected_nodes)].copy()
    frame = frame.sort_values(["node_id", "t_window"]).reset_index(drop=True)
    return frame


def fit_train_statistics(frame: pd.DataFrame, feature_columns: list[str]) -> dict[str, Any]:
    train = frame[frame["split"].eq("train")]
    if train.empty:
        raise ValueError("Cannot fit preprocessing: train split is empty")
    train_values = train[feature_columns].apply(pd.to_numeric, errors="coerce")
    median = train_values.median(axis=0).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    q25 = train_values.quantile(0.25, axis=0).replace([np.inf, -np.inf], np.nan)
    q75 = train_values.quantile(0.75, axis=0).replace([np.inf, -np.inf], np.nan)
    iqr_scale = (q75 - q25) / 1.349
    std = train_values.std(axis=0).replace([np.inf, -np.inf], np.nan)
    scale = iqr_scale.where(iqr_scale > 1e-8, std)
    scale = scale.where(scale > 1e-8, 1.0).fillna(1.0)
    return {
        "median": median.astype(float).to_dict(),
        "scale": scale.astype(float).to_dict(),
        "method": "train_split_median_and_iqr_scale_only",
    }


def numeric_values(frame: pd.DataFrame, feature_columns: list[str], stats: dict[str, Any]) -> np.ndarray:
    values = frame[feature_columns].apply(pd.to_numeric, errors="coerce")
    for column in feature_columns:
        values[column] = values[column].fillna(float(stats["median"][column]))
    return values.to_numpy(dtype=np.float32, copy=True)


def build_features(
    raw_values: np.ndarray,
    feature_columns: list[str],
    stats: dict[str, Any],
    robust_clip: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    median = np.array([stats["median"][column] for column in feature_columns], dtype=np.float32)
    scale = np.array([stats["scale"][column] for column in feature_columns], dtype=np.float32)
    signed = (raw_values - median.reshape(1, -1)) / scale.reshape(1, -1)
    signed = np.clip(signed, -robust_clip, robust_clip).astype(np.float32)
    abs_dev = np.abs(signed).astype(np.float32)

    symptom_columns = [column for column in feature_columns if column in ROOT_DIRECTION]
    symptom_values = []
    symptom_names = []
    for column in symptom_columns:
        index = feature_columns.index(column)
        direction = ROOT_DIRECTION[column]
        if column in BIDIRECTIONAL_ATTRIBUTION_METRICS:
            symptom_values.append(abs_dev[:, index])
        else:
            symptom_values.append(np.maximum(signed[:, index] * direction, 0.0))
        symptom_names.append(f"symptom__{column}")
    symptom_matrix = np.stack(symptom_values, axis=1).astype(np.float32) if symptom_values else np.empty((len(raw_values), 0))

    feature_matrix = np.concatenate([raw_values, signed, abs_dev, symptom_matrix], axis=1).astype(np.float32)
    feature_names = (
        [f"raw__{column}" for column in feature_columns]
        + [f"robust_signed__{column}" for column in feature_columns]
        + [f"robust_abs__{column}" for column in feature_columns]
        + symptom_names
    )
    return feature_matrix, signed, abs_dev, symptom_matrix, feature_names


def top_k_mean(values: np.ndarray, k: int) -> np.ndarray:
    if values.size == 0:
        return np.zeros(values.shape[0], dtype=np.float32)
    k = max(1, min(int(k), values.shape[1]))
    partitioned = np.partition(values, values.shape[1] - k, axis=1)[:, values.shape[1] - k :]
    return partitioned.mean(axis=1).astype(np.float32)


def fit_score_normalizer(train_scores: np.ndarray) -> dict[str, float]:
    clean = train_scores[np.isfinite(train_scores)]
    if clean.size == 0:
        return {"q01": 0.0, "q995": 1.0}
    q01, q995 = np.quantile(clean, [0.01, 0.995])
    if q995 <= q01:
        q995 = q01 + 1.0
    return {"q01": float(q01), "q995": float(q995)}


def apply_score_normalizer(scores: np.ndarray, params: dict[str, float]) -> np.ndarray:
    out = (scores - params["q01"]) / max(params["q995"] - params["q01"], 1e-12)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def train_row_indices(y_train: np.ndarray, max_train_rows: int, seed: int) -> np.ndarray:
    indices = np.arange(len(y_train))
    if max_train_rows <= 0 or len(indices) <= max_train_rows:
        return indices
    rng = np.random.default_rng(seed)
    positives = indices[y_train == 1]
    negatives = indices[y_train == 0]
    n_pos = min(len(positives), max_train_rows // 2)
    n_neg = max_train_rows - n_pos
    if n_neg > len(negatives):
        n_neg = len(negatives)
        n_pos = min(len(positives), max_train_rows - n_neg)
    selected = np.concatenate([
        rng.choice(positives, size=n_pos, replace=False) if n_pos else np.array([], dtype=int),
        rng.choice(negatives, size=n_neg, replace=False) if n_neg else np.array([], dtype=int),
    ])
    rng.shuffle(selected)
    return selected


def balanced_sample_weight(y: np.ndarray) -> np.ndarray:
    y = y.astype(int)
    n = len(y)
    pos = int(y.sum())
    neg = n - pos
    weights = np.ones(n, dtype=np.float32)
    if pos > 0:
        weights[y == 1] = n / (2.0 * pos)
    if neg > 0:
        weights[y == 0] = n / (2.0 * neg)
    return weights


def safe_auprc(labels: np.ndarray, scores: np.ndarray) -> float | None:
    if len(labels) == 0 or labels.sum() <= 0:
        return None
    return float(average_precision_score(labels, scores))


def safe_auroc(labels: np.ndarray, scores: np.ndarray) -> float | None:
    if len(labels) == 0 or len(np.unique(labels)) < 2:
        return None
    return float(roc_auc_score(labels, scores))


def best_threshold_by_f1(labels: np.ndarray, scores: np.ndarray) -> dict[str, float | None]:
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


def metrics_at_threshold(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    pred = (scores >= threshold).astype(int)
    precision, recall, f1, _ = precision_recall_fscore_support(labels, pred, average="binary", zero_division=0)
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "n_points": int(len(labels)),
        "n_positive": int(labels.sum()),
        "n_predicted_positive": int(pred.sum()),
        "positive_rate": float(labels.mean()) if len(labels) else 0.0,
        "predicted_positive_rate": float(pred.mean()) if len(pred) else 0.0,
    }


def detection_summary(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    return {
        **metrics_at_threshold(labels, scores, threshold),
        "AUPRC": safe_auprc(labels, scores),
        "AUROC": safe_auroc(labels, scores),
        "oracle_best_f1_reference": best_threshold_by_f1(labels, scores),
    }


def weight_grid(step: float) -> list[tuple[float, float, float]]:
    units = max(1, int(round(1.0 / step)))
    weights: list[tuple[float, float, float]] = []
    for model_units in range(units + 1):
        for deviation_units in range(units - model_units + 1):
            symptom_units = units - model_units - deviation_units
            weights.append((model_units / units, deviation_units / units, symptom_units / units))
    return weights


def select_fusion(
    labels_val: np.ndarray,
    model_scores: np.ndarray,
    deviation_scores: np.ndarray,
    symptom_scores: np.ndarray,
    grid_step: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    best: dict[str, Any] | None = None
    candidates = []
    for w_model, w_dev, w_symptom in weight_grid(grid_step):
        score = w_model * model_scores + w_dev * deviation_scores + w_symptom * symptom_scores
        threshold_info = best_threshold_by_f1(labels_val, score)
        candidate = {
            "weights": {
                "model": float(w_model),
                "raw_deviation": float(w_dev),
                "symptom": float(w_symptom),
            },
            "threshold": threshold_info["threshold"],
            "val_precision": threshold_info["precision"],
            "val_recall": threshold_info["recall"],
            "val_f1": threshold_info["f1"],
            "val_AUPRC": safe_auprc(labels_val, score),
            "val_AUROC": safe_auroc(labels_val, score),
        }
        candidates.append(candidate)
        if candidate["threshold"] is None:
            continue
        if best is None:
            best = candidate
            continue
        current_key = (
            candidate["val_f1"] if candidate["val_f1"] is not None else -1.0,
            candidate["val_AUPRC"] if candidate["val_AUPRC"] is not None else -1.0,
            candidate["val_recall"] if candidate["val_recall"] is not None else -1.0,
        )
        best_key = (
            best["val_f1"] if best["val_f1"] is not None else -1.0,
            best["val_AUPRC"] if best["val_AUPRC"] is not None else -1.0,
            best["val_recall"] if best["val_recall"] is not None else -1.0,
        )
        if current_key > best_key:
            best = candidate
    if best is None:
        raise ValueError("Unable to select a validation threshold")
    selected = (
        best["weights"]["model"] * model_scores
        + best["weights"]["raw_deviation"] * deviation_scores
        + best["weights"]["symptom"] * symptom_scores
    )
    selected_payload = {key: value for key, value in best.items()}
    selected_payload["candidate_count"] = len(candidates)
    selected_payload["candidate_results"] = candidates
    selected_payload["selected_on"] = "val"
    selected_payload["selection_metric"] = "max validation F1, AUPRC tie-break"
    return selected.astype(np.float32), selected_payload


def apply_fusion_scores(
    model_scores: np.ndarray,
    deviation_scores: np.ndarray,
    symptom_scores: np.ndarray,
    selected: dict[str, Any],
) -> np.ndarray:
    weights = selected["weights"]
    return (
        weights["model"] * model_scores
        + weights["raw_deviation"] * deviation_scores
        + weights["symptom"] * symptom_scores
    ).astype(np.float32)


def predicted_segments(
    point_scores: pd.DataFrame,
    threshold: float,
    min_segment_points: int,
    merge_gap_seconds: int = 0,
    max_segment_seconds: int = 0,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    frame = point_scores.sort_values(["split", "node_id", "t_window"]).reset_index(drop=True)
    allowed_gap_seconds = 60 + max(0, int(merge_gap_seconds))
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
                can_merge = int(times[idx]) - int(times[start_idx]) + 60 <= duration_cap
            if can_merge:
                end_idx = idx
                n_points += 1
                continue
            if n_points >= min_segment_points:
                rows.append({
                    "split": split,
                    "node_id": node_id,
                    "start_t_window": int(times[start_idx]),
                    "end_t_window": int(times[end_idx]),
                    "score": float(np.nanmax(scores[start_idx : end_idx + 1])),
                    "n_points": int(n_points),
                    "duration_seconds": int(times[end_idx] - times[start_idx] + 60),
                    "merge_gap_seconds": int(merge_gap_seconds),
                    "max_segment_seconds": int(max_segment_seconds),
                })
            start_idx = idx
            end_idx = idx
            n_points = 1
        if n_points >= min_segment_points:
            rows.append({
                "split": split,
                "node_id": node_id,
                "start_t_window": int(times[start_idx]),
                "end_t_window": int(times[end_idx]),
                "score": float(np.nanmax(scores[start_idx : end_idx + 1])),
                "n_points": int(n_points),
                "duration_seconds": int(times[end_idx] - times[start_idx] + 60),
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
        }
    return indexed


def event_level_metrics(point_scores: pd.DataFrame, events: pd.DataFrame, segments: pd.DataFrame) -> dict[str, Any]:
    splits = set(point_scores["split"].astype(str).unique())
    nodes = set(point_scores["node_id"].astype(str).unique())
    true_events = events[events["split"].astype(str).isin(splits)].copy()
    true_events = true_events[true_events["node_id"].astype(str).isin(nodes)]
    if true_events.empty:
        return {"Event Recall": None, "Event Precision": None, "Event F1": None, "n_true_events": 0,
                "n_predicted_segments": int(len(segments))}
    if segments.empty:
        return {"Event Recall": 0.0, "Event Precision": 0.0, "Event F1": 0.0,
                "n_true_events": int(len(true_events)), "n_predicted_segments": 0}
    events_by_node = event_interval_index(true_events)
    hit_events: set[str] = set()
    hit_segments = 0
    for _, segment in segments.iterrows():
        node_events = events_by_node.get(str(segment["node_id"]))
        if node_events is None:
            continue
        right = int(np.searchsorted(node_events["starts"], int(segment["end_t_window"]), side="right"))
        if right <= 0:
            continue
        overlapping = node_events["ends"][:right] >= int(segment["start_t_window"])
        if bool(overlapping.any()):
            hit_events.update(node_events["event_ids"][:right][overlapping].tolist())
            hit_segments += 1
    recall = len(hit_events) / len(true_events)
    precision = hit_segments / len(segments) if len(segments) else 0.0
    f1 = 0.0 if precision + recall == 0 else 2.0 * precision * recall / (precision + recall)
    return {
        "Event Recall": float(recall),
        "Event Precision": float(precision),
        "Event F1": float(f1),
        "n_true_events": int(len(true_events)),
        "n_predicted_segments": int(len(segments)),
        "n_hit_events": int(len(hit_events)),
        "n_hit_segments": int(hit_segments),
    }


def segment_hit_event_ids(events: pd.DataFrame, segments: pd.DataFrame) -> set[str]:
    if events.empty or segments.empty:
        return set()
    events_by_node = event_interval_index(events)
    hit_events: set[str] = set()
    for _, segment in segments.iterrows():
        node_events = events_by_node.get(str(segment["node_id"]))
        if node_events is None:
            continue
        right = int(np.searchsorted(node_events["starts"], int(segment["end_t_window"]), side="right"))
        if right <= 0:
            continue
        overlapping = node_events["ends"][:right] >= int(segment["start_t_window"])
        if bool(overlapping.any()):
            hit_events.update(node_events["event_ids"][:right][overlapping].tolist())
    return hit_events


def normalize_event_metric_keys(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "event_precision": metrics.get("Event Precision"),
        "event_recall": metrics.get("Event Recall"),
        "event_f1": metrics.get("Event F1"),
        "n_true_events": metrics.get("n_true_events"),
        "n_predicted_segments": metrics.get("n_predicted_segments"),
        "n_hit_events": metrics.get("n_hit_events"),
        "n_hit_segments": metrics.get("n_hit_segments"),
    }


def event_threshold_candidates(args: argparse.Namespace, point_f1_threshold: float) -> list[float]:
    candidates = parse_float_candidates(args.event_threshold_candidates)
    candidates.append(float(point_f1_threshold))
    return sorted(set(float(np.clip(value, 0.0, 1.0)) for value in candidates))


def select_event_operating_points(
    point_frame: pd.DataFrame,
    events: pd.DataFrame,
    point_f1_threshold: float,
    args: argparse.Namespace,
) -> dict[str, Any]:
    val_points = point_frame[point_frame["split"].astype(str).eq("val")].copy()
    val_events = events[events["split"].astype(str).eq("val")].copy()
    if val_points.empty or val_events.empty:
        return {
            "selected_policy": "point_f1",
            "selected": {
                "policy": "point_f1",
                "threshold": float(point_f1_threshold),
                "merge_gap_seconds": 0,
                "max_segment_seconds": 0,
                "selected_on": "val_point_f1",
            },
            "operating_points": {},
            "candidate_results": [],
        }

    point_f1_segments = predicted_segments(
        val_points,
        point_f1_threshold,
        args.min_segment_points,
        merge_gap_seconds=0,
        max_segment_seconds=0,
    )
    point_f1_metrics = event_level_metrics(val_points, val_events, point_f1_segments)
    point_f1_payload = {
        "policy": "point_f1",
        "threshold": float(point_f1_threshold),
        "merge_gap_seconds": 0,
        "max_segment_seconds": 0,
        "selected_on": "val_point_f1",
        **normalize_event_metric_keys(point_f1_metrics),
    }

    candidate_results: list[dict[str, Any]] = []
    thresholds = event_threshold_candidates(args, point_f1_threshold)
    merge_gaps = parse_int_candidates(args.segment_merge_gap_candidates)
    max_durations = parse_int_candidates(args.segment_max_duration_candidates)
    for threshold in thresholds:
        for merge_gap_seconds in merge_gaps:
            for max_segment_seconds in max_durations:
                segments = predicted_segments(
                    val_points,
                    threshold,
                    args.min_segment_points,
                    merge_gap_seconds=merge_gap_seconds,
                    max_segment_seconds=max_segment_seconds,
                )
                metrics = normalize_event_metric_keys(event_level_metrics(val_points, val_events, segments))
                candidate_results.append({
                    "threshold": float(threshold),
                    "merge_gap_seconds": int(merge_gap_seconds),
                    "max_segment_seconds": int(max_segment_seconds),
                    **metrics,
                })

    def event_f1_key(candidate: dict[str, Any]) -> tuple[float, float, float, float]:
        return (
            float(candidate.get("event_f1") or -1.0),
            float(candidate.get("event_recall") or -1.0),
            float(candidate.get("event_precision") or -1.0),
            -float(candidate.get("n_predicted_segments") or 0),
        )

    event_f1_best = max(candidate_results, key=event_f1_key) if candidate_results else point_f1_payload
    event_f1_payload = {
        "policy": "event_f1",
        "selected_on": "val_event_f1",
        **event_f1_best,
    }

    recall_floor_candidates = [
        candidate
        for candidate in candidate_results
        if float(candidate.get("event_recall") or 0.0) >= float(args.event_recall_floor)
    ]
    if recall_floor_candidates:
        recall_best = max(
            recall_floor_candidates,
            key=lambda candidate: (
                float(candidate.get("event_precision") or -1.0),
                float(candidate.get("event_f1") or -1.0),
                float(candidate.get("event_recall") or -1.0),
                -float(candidate.get("n_predicted_segments") or 0),
            ),
        )
        recall_selected_on = f"val_event_precision_with_recall_at_least_{args.event_recall_floor:.3f}"
    else:
        recall_best = max(
            candidate_results,
            key=lambda candidate: (
                float(candidate.get("event_recall") or -1.0),
                float(candidate.get("event_f1") or -1.0),
                float(candidate.get("event_precision") or -1.0),
            ),
        ) if candidate_results else point_f1_payload
        recall_selected_on = "val_event_max_recall_fallback"
    recall_payload = {
        "policy": "event_recall_floor",
        "selected_on": recall_selected_on,
        "event_recall_floor": float(args.event_recall_floor),
        **recall_best,
    }

    operating_points = {
        "point_f1": point_f1_payload,
        "event_f1": event_f1_payload,
        "event_recall_floor": recall_payload,
    }
    selected_policy = args.operating_policy
    selected = operating_points.get(selected_policy, point_f1_payload)
    return {
        "selected_policy": selected_policy,
        "selected": selected,
        "operating_points": operating_points,
        "candidate_count": len(candidate_results),
        "candidate_results": candidate_results,
        "selection_split": "val",
        "test_used_for_tuning": False,
    }


def attribution_channel_matrix(signed: np.ndarray, abs_dev: np.ndarray, feature_columns: list[str]) -> np.ndarray:
    matrix = abs_dev.copy()
    for column, direction in ROOT_DIRECTION.items():
        if column in BIDIRECTIONAL_ATTRIBUTION_METRICS:
            continue
        if column in feature_columns:
            index = feature_columns.index(column)
            matrix[:, index] = np.maximum(signed[:, index] * direction, 0.0)
    return matrix.astype(np.float32)


def root_candidate_scores(clean_scores: np.ndarray, feature_columns: list[str]) -> dict[str, float]:
    scores: dict[str, float] = {}
    for metric in ROOT_CAUSE_CANDIDATE_METRICS:
        if metric not in feature_columns:
            continue
        index = feature_columns.index(metric)
        score = float(clean_scores[index])
        if np.isfinite(score):
            scores[metric] = score
    return scores


def ranked_metric_names(scores: dict[str, float], top_k: int) -> list[str]:
    candidate_order = {metric: rank for rank, metric in enumerate(ROOT_CAUSE_CANDIDATE_METRICS)}
    ordered = sorted(
        scores,
        key=lambda metric: (-scores[metric], candidate_order.get(metric, len(candidate_order)), metric),
    )
    return ordered[: max(0, int(top_k))]


def build_event_outputs(
    frame: pd.DataFrame,
    events: pd.DataFrame,
    point_scores: np.ndarray,
    channel_matrix: np.ndarray,
    feature_columns: list[str],
    threshold: float,
    event_channel_top_k: int,
    segment_hit_events: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    segment_hit_events = segment_hit_events or set()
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
    root_candidate_rows: list[dict[str, Any]] = []
    channel_top_k = max(1, min(int(event_channel_top_k), len(feature_columns)))
    root_candidate_top_k = max(1, min(int(event_channel_top_k), len(ROOT_CAUSE_CANDIDATE_METRICS)))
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
        detected = bool(np.nanmax(event_point_scores) >= threshold)
        event_channel_scores = np.nanmax(channel_matrix[idx], axis=0)
        clean_scores = np.where(np.isfinite(event_channel_scores), event_channel_scores, -np.inf)
        order = np.argsort(clean_scores)[::-1]
        broad_top_metrics = [feature_columns[i] for i in order[:5] if np.isfinite(clean_scores[i])]
        root_scores = root_candidate_scores(clean_scores, feature_columns)
        top_root_metrics = ranked_metric_names(root_scores, 5)
        event_id = event.get("event_id")
        event_rows.append({
            "event_id": event_id,
            "node_id": node_id,
            "split": event.get("split"),
            "start_time": int(event["start_t_window"]),
            "end_time": int(event["end_t_window"]),
            "event_score": event_score,
            "detected_at_val_threshold": detected,
            "detected_by_predicted_segment": str(event_id) in segment_hit_events,
            "root_type": event.get("root_type"),
            "root_metric": event.get("root_metric"),
            "label_confidence_v2": event.get("label_confidence_v2"),
            "label_quality": event.get("label_quality"),
            "predicted_top_metrics": "|".join(top_root_metrics),
            "predicted_symptom_top_metrics": "|".join(broad_top_metrics),
            "root_candidate_scores_json": json.dumps(root_scores, ensure_ascii=False, sort_keys=True),
            "suggested_root_metric_top3": event.get("suggested_root_metric_top3"),
        })
        for rank, feature_index in enumerate(order[:channel_top_k], start=1):
            if not np.isfinite(clean_scores[feature_index]):
                continue
            channel_rows.append({
                "event_id": event_id,
                "node_id": node_id,
                "split": event.get("split"),
                "metric_name": feature_columns[feature_index],
                "channel_score": float(clean_scores[feature_index]),
                "rank": int(rank),
                "root_metric": event.get("root_metric"),
            })
        for rank, metric_name in enumerate(ranked_metric_names(root_scores, root_candidate_top_k), start=1):
            root_candidate_rows.append({
                "event_id": event_id,
                "node_id": node_id,
                "split": event.get("split"),
                "metric_name": metric_name,
                "root_candidate_score": float(root_scores[metric_name]),
                "rank": int(rank),
                "root_metric": event.get("root_metric"),
            })
    return pd.DataFrame(event_rows), pd.DataFrame(channel_rows), pd.DataFrame(root_candidate_rows)


def ranking_score(predicted: list[str], truth: Any) -> dict[str, float | None]:
    if truth is None or (isinstance(truth, float) and np.isnan(truth)) or str(truth) == "":
        return {"hit1": None, "hit3": None, "hit5": None, "mrr": None}
    truth_value = str(truth)
    hit1 = float(truth_value in predicted[:1])
    hit3 = float(truth_value in predicted[:3])
    hit5 = float(truth_value in predicted[:5])
    mrr = 0.0
    for idx, metric in enumerate(predicted, start=1):
        if metric == truth_value:
            mrr = 1.0 / idx
            break
    return {"hit1": hit1, "hit3": hit3, "hit5": hit5, "mrr": float(mrr)}


def mean_optional(values: list[float | None]) -> float | None:
    clean = [float(value) for value in values if value is not None and np.isfinite(value)]
    return float(np.mean(clean)) if clean else None


def attribution_values(group: pd.DataFrame, prediction_column: str) -> dict[str, Any]:
    values = {"hit1": [], "hit3": [], "hit5": [], "mrr": []}
    for _, row in group.iterrows():
        predicted = [item for item in str(row.get(prediction_column, "")).split("|") if item]
        score = ranking_score(predicted, row.get("root_metric"))
        for key, value in score.items():
            values[key].append(value)
    return {
        "RootMetric Hit@1": mean_optional(values["hit1"]),
        "RootMetric Hit@3": mean_optional(values["hit3"]),
        "RootMetric Hit@5": mean_optional(values["hit5"]),
        "MRR": mean_optional(values["mrr"]),
        "n_events": int(len(group)),
    }


def attribution_metrics(event_scores: pd.DataFrame, prediction_column: str = "predicted_top_metrics") -> dict[str, Any]:
    result: dict[str, Any] = {}
    for split, group in event_scores.groupby("split", dropna=False):
        result[str(split)] = attribution_values(group, prediction_column)
    return result


def grouped_attribution_metrics(
    event_scores: pd.DataFrame,
    group_column: str,
    prediction_column: str = "predicted_top_metrics",
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if group_column not in event_scores.columns:
        return result
    for split, split_group in event_scores.groupby("split", dropna=False):
        split_values: dict[str, Any] = {}
        for group_value, group in split_group.groupby(group_column, dropna=False):
            split_values[str(group_value)] = attribution_values(group, prediction_column)
        result[str(split)] = split_values
    return result


def split_masks(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    return {split: frame["split"].eq(split).to_numpy() for split in ("train", "val", "test")}


def main() -> None:
    args = parse_args()
    np.random.seed(args.seed)
    started = time.perf_counter()

    paths = resolve_amtrace_paths(args.data_root)
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = PROJECT_ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    header = read_metrics_header(paths.metrics_files)
    missing = [column for column in SAFE_DYNAMIC_FEATURES if column not in header]
    if missing:
        raise ValueError(f"Missing required AMTrace dynamic features: {missing}")
    feature_columns = list(SAFE_DYNAMIC_FEATURES)
    assert_safe_feature_columns(feature_columns)
    feature_audit = audit_feature_columns(feature_columns)

    print(f"[DATA] Loading AMTrace from {paths.output_dir}")
    print(
        "[DATA] feature audit: "
        f"contains_z_features={feature_audit['contains_z_features']}, "
        f"contains_label_features={feature_audit['contains_label_features']}, "
        f"n_features={len(feature_columns)}"
    )
    frame = load_metrics_frame(paths, feature_columns, chunksize=args.chunksize, node_limit=args.node_limit)
    split_manifest = load_split_manifest(paths.split_manifest_file)
    events = load_events(paths.events_file, split_manifest)
    if args.node_limit is not None:
        events = events[events["node_id"].astype(str).isin(set(frame["node_id"].astype(str).unique()))].copy()
    events["node_id"] = events["node_id"].astype(str)
    masks = split_masks(frame)
    if not masks["train"].any() or not masks["val"].any() or not masks["test"].any():
        raise ValueError("train, val, and test splits are all required for leak-free calibration")

    print(
        "[DATA] rows="
        f"{len(frame)}, train={int(masks['train'].sum())}, val={int(masks['val'].sum())}, "
        f"test={int(masks['test'].sum())}, nodes={frame['node_id'].nunique()}"
    )

    stats = fit_train_statistics(frame, feature_columns)
    raw_values = numeric_values(frame, feature_columns, stats)
    X, signed, abs_dev, symptom_matrix, model_feature_names = build_features(
        raw_values, feature_columns, stats, args.robust_clip
    )
    y = pd.to_numeric(frame["is_anomaly"], errors="coerce").fillna(0).to_numpy(dtype=np.int8)

    deviation_raw = top_k_mean(abs_dev, args.deviation_top_k)
    symptom_raw = symptom_matrix.max(axis=1).astype(np.float32) if symptom_matrix.shape[1] else deviation_raw.copy()
    deviation_norm_params = fit_score_normalizer(deviation_raw[masks["train"]])
    symptom_norm_params = fit_score_normalizer(symptom_raw[masks["train"]])
    deviation_score = apply_score_normalizer(deviation_raw, deviation_norm_params)
    symptom_score = apply_score_normalizer(symptom_raw, symptom_norm_params)

    train_indices_all = np.flatnonzero(masks["train"])
    sampled_local = train_row_indices(y[masks["train"]], args.max_train_rows, args.seed)
    train_indices = train_indices_all[sampled_local]
    y_train = y[train_indices]
    weights = balanced_sample_weight(y_train)

    print(f"[MODEL] Training HGB on {len(train_indices)} train rows, {X.shape[1]} engineered features")
    model_started = time.perf_counter()
    clf = HistGradientBoostingClassifier(
        learning_rate=args.learning_rate,
        max_iter=args.max_iter,
        max_leaf_nodes=args.max_leaf_nodes,
        min_samples_leaf=args.min_samples_leaf,
        l2_regularization=args.l2_regularization,
        early_stopping=True,
        validation_fraction=0.12,
        n_iter_no_change=30,
        random_state=args.seed,
    )
    clf.fit(X[train_indices], y_train, sample_weight=weights)
    train_seconds = time.perf_counter() - model_started
    print(f"[MODEL] Training completed in {train_seconds:.1f}s, iterations={getattr(clf, 'n_iter_', None)}")

    scoring_started = time.perf_counter()
    model_score = clf.predict_proba(X)[:, 1].astype(np.float32)
    scoring_seconds = time.perf_counter() - scoring_started

    fused_val_scores, selection = select_fusion(
        y[masks["val"]],
        model_score[masks["val"]],
        deviation_score[masks["val"]],
        symptom_score[masks["val"]],
        args.fusion_grid_step,
    )
    _ = fused_val_scores
    point_score = apply_fusion_scores(model_score, deviation_score, symptom_score, selection)
    point_f1_threshold = float(selection["threshold"])

    point_frame = frame[CONTEXT_COLUMNS].copy()
    point_frame["model_score"] = model_score
    point_frame["raw_deviation_score"] = deviation_score
    point_frame["symptom_score"] = symptom_score
    point_frame["point_score"] = point_score

    operating_selection = select_event_operating_points(point_frame, events, point_f1_threshold, args)
    operating_point = operating_selection["selected"]
    threshold = float(operating_point["threshold"])
    segment_merge_gap_seconds = int(operating_point.get("merge_gap_seconds", 0) or 0)
    max_segment_seconds = int(operating_point.get("max_segment_seconds", 0) or 0)
    predicted = (point_score >= threshold).astype(np.int8)
    point_frame["predicted_is_anomaly"] = predicted
    point_frame["threshold_source"] = str(operating_point.get("selected_on", "val"))
    point_frame["operating_policy"] = str(operating_point.get("policy", args.operating_policy))

    segments = predicted_segments(
        point_frame,
        threshold,
        args.min_segment_points,
        merge_gap_seconds=segment_merge_gap_seconds,
        max_segment_seconds=max_segment_seconds,
    )
    segment_hit_events = segment_hit_event_ids(events, segments)
    event_channel = attribution_channel_matrix(signed, abs_dev, feature_columns)
    event_scores, event_channel_scores, event_root_candidate_scores = build_event_outputs(
        frame,
        events,
        point_score,
        event_channel,
        feature_columns,
        threshold,
        args.event_channel_top_k,
        segment_hit_events=segment_hit_events,
    )

    detection = {}
    event_level = {}
    for split in ("train", "val", "test"):
        split_mask = masks[split]
        detection[split] = detection_summary(y[split_mask], point_score[split_mask], threshold)
        split_points = point_frame[point_frame["split"].eq(split)]
        split_events = events[events["split"].astype(str).eq(split)]
        split_segments = segments[segments["split"].astype(str).eq(split)] if not segments.empty else segments
        event_level[split] = event_level_metrics(split_points, split_events, split_segments)

    output_paths = {
        "point_scores": output_dir / "point_scores.csv",
        "predicted_segments": output_dir / "predicted_segments.csv",
        "event_predictions": output_dir / "event_predictions.csv",
        "event_scores": output_dir / "event_scores.csv",
        "event_channel_scores": output_dir / "event_channel_scores.csv",
        "event_root_candidate_scores": output_dir / "event_root_candidate_scores.csv",
        "metrics_summary": output_dir / "metrics_summary.json",
        "metadata": output_dir / "metadata.json",
        "model_artifact": output_dir / "model_artifact.pkl",
    }
    point_frame.to_csv(output_paths["point_scores"], index=False)
    segments.to_csv(output_paths["predicted_segments"], index=False)
    event_scores[LABEL_FREE_EVENT_COLUMNS].to_csv(output_paths["event_predictions"], index=False)
    event_scores.to_csv(output_paths["event_scores"], index=False)
    event_channel_scores.to_csv(output_paths["event_channel_scores"], index=False)
    event_root_candidate_scores.to_csv(output_paths["event_root_candidate_scores"], index=False)

    runtime = {
        "train_seconds": float(train_seconds),
        "scoring_seconds": float(scoring_seconds),
        "total_runtime_seconds": float(time.perf_counter() - started),
        "rows_per_scoring_second": float(len(frame) / max(scoring_seconds, 1e-12)),
    }
    summary = {
        "dataset_protocol": DATASET_PROTOCOL,
        "model": MODEL_NAME,
        "redline_compliance": {
            "contains_z_features": feature_audit["contains_z_features"],
            "contains_label_features": feature_audit["contains_label_features"],
            "contains_static_hardware_features": False,
            "input_feature_count": len(feature_columns),
            "input_features": feature_columns,
            "root_candidate_metrics": ROOT_CAUSE_CANDIDATE_METRICS,
            "bidirectional_attribution_metrics": sorted(BIDIRECTIONAL_ATTRIBUTION_METRICS),
            "root_candidate_ranking_uses_labels": False,
            "label_free_event_predictions": True,
            "scaler_fit_split": "train",
            "imputer_fit_split": "train",
            "threshold_fit_split": "val",
            "operating_point_fit_split": "val",
            "fusion_weight_fit_split": "val",
            "test_used_for_tuning": False,
        },
        "threshold_selection": selection,
        "operating_point_selection": operating_selection,
        "detection": detection,
        "event_level": event_level,
        "attribution": attribution_metrics(event_scores) if not event_scores.empty else {},
        "symptom_attribution_reference": (
            attribution_metrics(event_scores, "predicted_symptom_top_metrics") if not event_scores.empty else {}
        ),
        "attribution_by_root_type": (
            grouped_attribution_metrics(event_scores, "root_type") if not event_scores.empty else {}
        ),
        "attribution_by_root_metric": (
            grouped_attribution_metrics(event_scores, "root_metric") if not event_scores.empty else {}
        ),
        "data": {
            "n_rows": int(len(frame)),
            "n_nodes": int(frame["node_id"].nunique()),
            "split_rows": {split: int(masks[split].sum()) for split in ("train", "val", "test")},
            "positive_rows": {split: int(y[masks[split]].sum()) for split in ("train", "val", "test")},
            "node_limit_per_split": args.node_limit,
            "max_train_rows": args.max_train_rows,
        },
        "runtime": runtime,
    }
    write_json(output_paths["metrics_summary"], summary)

    metadata = {
        "model_name": MODEL_NAME,
        "model_type": "HistGradientBoostingClassifier + train-fitted raw deviation branches",
        "dataset_protocol": DATASET_PROTOCOL,
        "data_root": str(paths.data_root),
        "feature_audit": feature_audit,
        "contains_z_features": feature_audit["contains_z_features"],
        "contains_label_features": feature_audit["contains_label_features"],
        "input_features": feature_columns,
        "root_candidate_metrics": ROOT_CAUSE_CANDIDATE_METRICS,
        "bidirectional_attribution_metrics": sorted(BIDIRECTIONAL_ATTRIBUTION_METRICS),
        "root_candidate_ranking": "event-window max over predefined root-cause metrics; direction-aware except configured bidirectional metrics; labels are evaluation-only",
        "label_free_event_predictions": True,
        "model_feature_names": model_feature_names,
        "preprocessing": stats,
        "deviation_score_normalizer": deviation_norm_params,
        "symptom_score_normalizer": symptom_norm_params,
        "threshold_selection": selection,
        "operating_point_selection": operating_selection,
        "hyperparameters": {
            "max_iter": args.max_iter,
            "learning_rate": args.learning_rate,
            "max_leaf_nodes": args.max_leaf_nodes,
            "min_samples_leaf": args.min_samples_leaf,
            "l2_regularization": args.l2_regularization,
            "deviation_top_k": args.deviation_top_k,
            "robust_clip": args.robust_clip,
            "fusion_grid_step": args.fusion_grid_step,
            "min_segment_points": args.min_segment_points,
            "operating_policy": args.operating_policy,
            "event_recall_floor": args.event_recall_floor,
            "event_threshold_candidates": event_threshold_candidates(args, point_f1_threshold),
            "segment_merge_gap_candidates": parse_int_candidates(args.segment_merge_gap_candidates),
            "segment_max_duration_candidates": parse_int_candidates(args.segment_max_duration_candidates),
        },
        "runtime": runtime,
        "python_version": platform.python_version(),
        "sklearn_version": __import__("sklearn").__version__,
        "command": sys.argv[:],
        "outputs": {key: str(path) for key, path in output_paths.items()},
    }
    write_json(output_paths["metadata"], metadata)
    with output_paths["model_artifact"].open("wb") as handle:
        pickle.dump(
            {
                "model": clf,
                "metadata": metadata,
                "feature_columns": feature_columns,
                "root_candidate_metrics": ROOT_CAUSE_CANDIDATE_METRICS,
                "bidirectional_attribution_metrics": sorted(BIDIRECTIONAL_ATTRIBUTION_METRICS),
                "model_feature_names": model_feature_names,
            },
            handle,
        )

    print("\n" + "=" * 72)
    print("[DONE] Leak-free first module completed")
    print(f"  Output: {output_dir}")
    print(
        "  Operating point: "
        f"policy={operating_point.get('policy')}, threshold={threshold:.6f}, "
        f"merge_gap={segment_merge_gap_seconds}s, max_segment={max_segment_seconds}s"
    )
    print(
        "  Test: "
        f"P={detection['test']['precision']:.4f}, "
        f"R={detection['test']['recall']:.4f}, "
        f"F1={detection['test']['f1']:.4f}, "
        f"AUPRC={detection['test']['AUPRC']:.4f}, "
        f"AUROC={detection['test']['AUROC']:.4f}"
    )
    print(
        "  Test events: "
        f"P={event_level['test']['Event Precision']:.4f}, "
        f"R={event_level['test']['Event Recall']:.4f}, "
        f"F1={event_level['test']['Event F1']:.4f}"
    )
    print("=" * 72)


if __name__ == "__main__":
    main()
