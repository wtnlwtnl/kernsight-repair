#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import platform
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
MODELS_ROOT = REPO_ROOT / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.dataset_registry import get_dataset_spec  # noqa: E402

PYRCA_SRC = REPO_ROOT / "models" / "PyRCA-repro" / "official" / "PyRCA"
if PYRCA_SRC.exists():
    sys.path.insert(0, str(PYRCA_SRC))

if not hasattr(np, "product"):
    np.product = np.prod

try:
    import pyrca  # noqa: F401
    from pyrca.analyzers.ht import HT, HTConfig

    PYRCA_AVAILABLE = True
    PYRCA_SOURCE = str(Path(pyrca.__file__).resolve())  # type: ignore[name-defined]
except Exception:
    HT = None
    HTConfig = None
    PYRCA_AVAILABLE = False
    PYRCA_SOURCE = ""


V3_SPLIT_SEMANTICS = {
    "train_platform_a": "v3_dev_calibration",
    "val_cross_platform_b": "v3_external_cross_platform_benchmark",
    "test_holdout": "v3_blind_mixed_holdout",
}

LINE_OUTPUTS = {
    "b": "round3_b_v3_external_benchmark",
    "c": "round3_c_v3_dev_calibrated",
}

FIRST_MODULE_OUTPUTS = {
    "b": REPO_ROOT
    / "models"
    / "FirstModule"
    / "hgb_detector"
    / "outputs"
    / "round3_b_v3_external_benchmark",
    "c": REPO_ROOT
    / "models"
    / "FirstModule"
    / "hgb_detector"
    / "outputs"
    / "round3_c_v3_dev_calibrated",
}

DEFAULT_DATASET = "v3-base-archive"
V3_DATASET_CHOICES = ["kernsight-clean", "kernsight-robust", "v3-base-archive"]
V3_OUTPUT_DIR = get_dataset_spec(DEFAULT_DATASET).data_output_dir

FORBIDDEN_RUNTIME_COLUMNS = {
    "event_id",
    "root_type",
    "root_metric",
    "scenario_name",
    "expected_symptoms",
    "evidence_metrics",
    "success_flag",
    "label_quality",
    "event_quality",
    "hit_at_1",
    "hit_at_3",
    "hit_at_5",
    "hit_at_1_type",
    "hit_at_3_type",
    "hit_at_5_type",
    "rank_of_root_metric",
    "rank_of_root_type",
    "evaluation_truth",
}

LABEL_OR_AUDIT_INPUT_COLUMNS = {
    "timestamp_iso",
    "timestamp",
    "platform",
    "role",
    "expected_role",
    "run_id",
    "selected_run_id",
    "is_control_host",
    "is_holdout_host",
    "host_cpu_count",
    "host_memory_mib",
    "is_anomaly",
    "event_id",
    "root_type",
    "root_metric",
    "scenario_name",
    "event_duration_sec",
    "event_quality",
    "label_quality",
    "label_window_overlap_sec",
    "is_event_boundary_window",
    "strict_train_usable",
    "success_flag",
    "expected_symptoms",
    "evidence_metrics",
    "primary_clean_feature",
    "alternate_clean_features",
    "lab_evidence_features",
}

CONTEXT_COLUMNS = ["host_id", "split", "t_window"]
FIXED_B_WEIGHTS = {
    "raw": 0.1,
    "deviation": 0.2,
    "directional": 0.0,
    "onset": 0.5,
    "hgb": 0.2,
}
SIGNALS = ("raw", "deviation", "directional", "onset", "hgb")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Round-3 v3 PyRCA no-oracle RCA runner.")
    parser.add_argument("--line", choices=["b", "c", "all"], default="all")
    parser.add_argument(
        "--dataset",
        choices=V3_DATASET_CHOICES,
        default=DEFAULT_DATASET,
        help="Dataset preset. Explicit path arguments override preset paths.",
    )
    parser.add_argument("--v3-output-dir", type=Path, default=None)
    parser.add_argument("--event-catalog", type=Path, default=None)
    parser.add_argument("--first-module-output", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None, help="Output directory for a single --line run.")
    parser.add_argument("--output-root", type=Path, default=PIPELINE_ROOT / "outputs")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-limit", type=int, default=9)
    parser.add_argument("--normal-before-seconds", type=int, default=3600)
    parser.add_argument("--min-normal-points", type=int, default=12)
    parser.add_argument("--min-abnormal-points", type=int, default=1)
    parser.add_argument("--onset-z-threshold", type=float, default=2.5)
    parser.add_argument("--grid-step", type=float, default=0.2)
    parser.add_argument("--event-limit", type=int, default=0, help="0 means all predicted segments.")
    parser.add_argument(
        "--event-oracle-upper-bound",
        action="store_true",
        help="Also run true event-window diagnostic upper bound. Not part of clean mainline.",
    )
    parser.add_argument(
        "--upper-bound-only",
        action="store_true",
        help="Reuse selected weights from existing B/C summaries and compute only event-window upper bounds.",
    )
    args = parser.parse_args()
    spec = get_dataset_spec(args.dataset)
    if args.v3_output_dir is None:
        args.v3_output_dir = spec.data_output_dir
    if args.event_catalog is None:
        args.event_catalog = args.v3_output_dir / "event_catalog.csv"
    if args.first_module_output is None and spec.family == "v3_native":
        args.first_module_output = spec.first_output_dir
    if args.output_dir is None and spec.family == "v3_native" and args.line != "all":
        args.output_dir = spec.second_output_dir
    if args.output_dir is not None and args.line == "all":
        raise ValueError("--output-dir can only be used with --line b or --line c")
    return args


def safe_rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(path)


def json_default(value: Any) -> Any:
    if isinstance(value, (np.integer, np.floating, np.bool_)):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return safe_rel(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=json_default) + "\n", encoding="utf-8")


def read_strict_features(path: Path) -> list[str]:
    features = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not features:
        raise ValueError(f"No strict feature columns found: {path}")
    return features


def split_pipe(value: Any) -> list[str]:
    if value is None or pd.isna(value):
        return []
    out = []
    seen = set()
    for item in str(value).split("|"):
        item = item.strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def load_root_metric_map(path: Path, strict_features: list[str]) -> tuple[dict[str, list[str]], dict[str, str]]:
    strict = set(strict_features)
    frame = pd.read_csv(path)
    mapping: dict[str, list[str]] = {}
    primary: dict[str, str] = {}
    for row in frame.itertuples(index=False):
        root_metric = str(row.root_metric)
        ordered = [str(row.primary_clean_feature).strip()]
        ordered.extend(split_pipe(getattr(row, "alternate_clean_features", "")))
        clean = [feature for feature in ordered if feature in strict]
        if not clean:
            continue
        mapping[root_metric] = clean
        primary[root_metric] = clean[0]
    if not mapping:
        raise ValueError(f"No v3 root_metric clean mapping could be built from {path}")
    return mapping, primary


def load_root_type_map(events: pd.DataFrame) -> dict[str, list[str]]:
    pairs = (
        events[["root_metric", "root_type"]]
        .dropna()
        .astype(str)
        .drop_duplicates()
        .sort_values(["root_metric", "root_type"])
    )
    out: dict[str, list[str]] = defaultdict(list)
    for row in pairs.itertuples(index=False):
        out[row.root_metric].append(row.root_type)
    return dict(out)


def load_metrics(v3_dir: Path, strict_features: list[str]) -> pd.DataFrame:
    metrics_path = v3_dir / "multiview_metrics_15s.csv.gz"
    header = pd.read_csv(metrics_path, nrows=0).columns.tolist()
    missing = sorted(set(strict_features) - set(header))
    if missing:
        raise ValueError(f"Strict feature columns missing from v3 metrics: {missing}")
    usecols = [column for column in CONTEXT_COLUMNS + strict_features if column in header]
    frame = pd.read_csv(metrics_path, usecols=usecols, low_memory=False)
    frame["node_id"] = frame["host_id"].astype(str)
    frame["split"] = frame["split"].astype(str)
    frame["split_semantic"] = frame["split"].map(V3_SPLIT_SEMANTICS).fillna(frame["split"])
    frame["t_window"] = pd.to_numeric(frame["t_window"], errors="coerce")
    frame = frame.dropna(subset=["node_id", "split", "t_window"]).copy()
    frame["t_window"] = frame["t_window"].astype(np.int64)
    for feature in strict_features:
        frame[feature] = pd.to_numeric(frame[feature], errors="coerce")
    return frame.sort_values(["node_id", "t_window"]).reset_index(drop=True)


def load_events(path: Path) -> pd.DataFrame:
    events = pd.read_csv(path)
    if "strict_event_usable" in events.columns:
        events = events[pd.to_numeric(events["strict_event_usable"], errors="coerce").fillna(0).astype(int).eq(1)].copy()
    events["node_id"] = events["host_id"].astype(str)
    events["split"] = events["split"].astype(str)
    events["split_semantic"] = events["split"].map(V3_SPLIT_SEMANTICS).fillna(events["split"])
    events["start_time"] = pd.to_numeric(events["start_time"], errors="coerce")
    events["end_time"] = pd.to_numeric(events["end_time"], errors="coerce")
    events = events.dropna(subset=["event_id", "node_id", "split", "start_time", "end_time", "root_metric", "root_type"]).copy()
    events["start_time"] = events["start_time"].astype(float)
    events["end_time"] = events["end_time"].astype(float)
    return events.sort_values(["node_id", "start_time", "event_id"]).reset_index(drop=True)


def load_segments(first_module_output: Path, event_limit: int) -> pd.DataFrame:
    path = first_module_output / "predicted_segments.csv"
    segments = pd.read_csv(path)
    segments["node_id"] = segments["node_id"].astype(str)
    segments["split"] = segments["split"].astype(str)
    segments["split_semantic"] = segments.get("split_semantic", segments["split"].map(V3_SPLIT_SEMANTICS)).astype(str)
    segments["start_time"] = pd.to_numeric(segments["start_t_window"], errors="coerce")
    segments["end_time"] = pd.to_numeric(segments["end_t_window"], errors="coerce")
    segments["segment_score"] = pd.to_numeric(segments.get("score", 0.0), errors="coerce").fillna(0.0)
    segments = segments.dropna(subset=["node_id", "split", "start_time", "end_time"]).copy()
    segments = segments.sort_values(["split", "node_id", "start_time", "end_time"]).reset_index(drop=True)
    segments["segment_id"] = [f"SEG_{idx:06d}" for idx in range(1, len(segments) + 1)]
    if event_limit and event_limit > 0:
        segments = segments.head(event_limit).copy()
    keep = [
        "segment_id",
        "node_id",
        "split",
        "split_semantic",
        "start_time",
        "end_time",
        "segment_score",
        "n_points",
        "duration_seconds",
        "merge_gap_seconds",
        "max_segment_seconds",
    ]
    return segments[[column for column in keep if column in segments.columns]].reset_index(drop=True)


def event_groups(events: pd.DataFrame) -> dict[tuple[str, str], dict[str, Any]]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for (node_id, split), group in events.groupby(["node_id", "split"], dropna=False):
        group = group.reset_index(drop=True)
        groups[(str(node_id), str(split))] = {
            "records": group.to_dict("records"),
            "starts": group["start_time"].to_numpy(dtype=float),
            "ends": group["end_time"].to_numpy(dtype=float),
            "event_ids": group["event_id"].astype(str).to_numpy(),
        }
    return groups


def overlap_duration(start: float, end: float, other_start: np.ndarray, other_end: np.ndarray) -> np.ndarray:
    overlap_start = np.maximum(start, other_start)
    overlap_end = np.minimum(end, other_end)
    return np.maximum(0.0, overlap_end - overlap_start + 15.0)


def best_event_match(segment: pd.Series, groups: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    group = groups.get((str(segment["node_id"]), str(segment["split"])))
    if not group:
        return {"matched": False, "overlap_event_count": 0}
    start = float(segment["start_time"])
    end = float(segment["end_time"])
    starts = group["starts"]
    ends = group["ends"]
    match_indices = np.flatnonzero((starts <= end) & (ends >= start))
    if len(match_indices) == 0:
        return {"matched": False, "overlap_event_count": 0}
    overlaps = overlap_duration(start, end, starts[match_indices], ends[match_indices])
    event_duration = np.maximum(15.0, ends[match_indices] - starts[match_indices] + 15.0)
    segment_duration = max(15.0, end - start + 15.0)
    iou = overlaps / np.maximum(1e-12, segment_duration + event_duration - overlaps)
    event_ids = group["event_ids"][match_indices]
    best_pos = sorted(range(len(match_indices)), key=lambda pos: (-overlaps[pos], -iou[pos], event_ids[pos]))[0]
    record = dict(group["records"][int(match_indices[best_pos])])
    record.update(
        {
            "matched": True,
            "matched_event_id": str(record["event_id"]),
            "evaluation_root_metric": str(record["root_metric"]),
            "evaluation_root_type": str(record["root_type"]),
            "match_overlap_seconds": float(overlaps[best_pos]),
            "match_iou": float(iou[best_pos]),
            "match_overlap_over_event": float(overlaps[best_pos] / max(event_duration[best_pos], 1e-12)),
            "match_overlap_over_segment": float(overlaps[best_pos] / max(segment_duration, 1e-12)),
            "overlap_event_count": int(len(match_indices)),
            "multi_event_segment": bool(len(match_indices) > 1),
        }
    )
    return record


def build_eval_sidecar(segments: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    groups = event_groups(events)
    rows = []
    for _, segment in segments.iterrows():
        match = best_event_match(segment, groups)
        rows.append(
            {
                "segment_id": segment["segment_id"],
                "node_id": segment["node_id"],
                "split": segment["split"],
                "split_semantic": segment["split_semantic"],
                "matched": bool(match.get("matched", False)),
                "matched_event_id": match.get("matched_event_id", ""),
                "evaluation_root_metric": match.get("evaluation_root_metric", ""),
                "evaluation_root_type": match.get("evaluation_root_type", ""),
                "match_overlap_seconds": match.get("match_overlap_seconds", ""),
                "match_iou": match.get("match_iou", ""),
                "match_overlap_over_event": match.get("match_overlap_over_event", ""),
                "match_overlap_over_segment": match.get("match_overlap_over_segment", ""),
                "overlap_event_count": int(match.get("overlap_event_count", 0)),
                "multi_event_segment": bool(match.get("multi_event_segment", False)),
            }
        )
    return pd.DataFrame(rows)


def build_event_oracle_segments(events: pd.DataFrame, event_limit: int) -> pd.DataFrame:
    frame = events.sort_values(["split", "node_id", "start_time", "end_time", "event_id"]).reset_index(drop=True)
    if event_limit and event_limit > 0:
        frame = frame.head(event_limit).copy()
    return pd.DataFrame(
        {
            "segment_id": [f"EVTWIN_{idx:06d}" for idx in range(1, len(frame) + 1)],
            "node_id": frame["node_id"].astype(str),
            "split": frame["split"].astype(str),
            "split_semantic": frame["split_semantic"].astype(str),
            "start_time": frame["start_time"].astype(float),
            "end_time": frame["end_time"].astype(float),
            "segment_score": 1.0,
            "n_points": "",
            "duration_seconds": frame["end_time"].astype(float) - frame["start_time"].astype(float) + 15.0,
        }
    )


def feature_direction(feature: str) -> float:
    lowered = feature.lower()
    if "idle" in lowered or "available" in lowered or lowered.endswith("_free_bytes"):
        return -1.0
    return 1.0


def robust_stats(values: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    values = values.apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    median = values.median(axis=0).fillna(0.0)
    mad = (values - median).abs().median(axis=0)
    std = values.std(axis=0)
    scale = (1.4826 * mad).where(mad > 1e-9, std)
    scale = scale.where(scale > 1e-9, 1.0).fillna(1.0)
    return median, scale


def normalize_score_map(scores: dict[str, float], candidates: list[str]) -> dict[str, float]:
    vals = {candidate: float(scores.get(candidate, 0.0)) for candidate in candidates}
    if not vals:
        return {}
    lo = min(vals.values())
    hi = max(vals.values())
    if hi - lo < 1e-12:
        return {key: 0.0 for key in vals}
    return {key: float((value - lo) / (hi - lo)) for key, value in vals.items()}


def rank_of(target: str, ranked: list[str]) -> int | None:
    target = str(target)
    for idx, value in enumerate(ranked, start=1):
        if str(value) == target:
            return idx
    return None


def score_metrics(rank: int | None) -> dict[str, float | int]:
    return {
        "hit_at_1": 1 if rank == 1 else 0,
        "hit_at_3": 1 if rank is not None and rank <= 3 else 0,
        "hit_at_5": 1 if rank is not None and rank <= 5 else 0,
        "mrr": float(1.0 / rank) if rank is not None else 0.0,
        "ndcg_at_5": float(1.0 / math.log2(rank + 1)) if rank is not None and rank <= 5 else 0.0,
    }


def host_global_stats(metrics: pd.DataFrame, strict_features: list[str]) -> dict[str, tuple[pd.Series, pd.Series]]:
    out = {}
    for node_id, group in metrics.groupby("node_id", dropna=False):
        out[str(node_id)] = robust_stats(group[strict_features])
    return out


def root_scores_from_feature_z(
    z_by_feature: dict[str, float],
    root_metric_map: dict[str, list[str]],
    directional: bool,
) -> dict[str, float]:
    scores = {}
    for root_metric, features in root_metric_map.items():
        vals = []
        for feature in features:
            z = float(z_by_feature.get(feature, 0.0))
            if directional:
                vals.append(max(0.0, feature_direction(feature) * z))
            else:
                vals.append(abs(z))
        scores[root_metric] = float(max(vals) if vals else 0.0)
    return scores


def primary_scores_from_feature_z(
    z_by_feature: dict[str, float],
    root_metric_map: dict[str, list[str]],
    directional: bool = False,
) -> dict[str, float]:
    scores = {}
    for root_metric, features in root_metric_map.items():
        if not features:
            scores[root_metric] = 0.0
            continue
        feature = features[0]
        z = float(z_by_feature.get(feature, 0.0))
        score = max(0.0, feature_direction(feature) * z) if directional else abs(z)
        scores[root_metric] = float(score)
    return scores


def peak_scores_from_frame(
    z_frame: pd.DataFrame,
    root_metric_map: dict[str, list[str]],
    primary_only: bool,
    directional: bool,
) -> dict[str, float]:
    scores = {}
    for root_metric, features in root_metric_map.items():
        selected = features[:1] if primary_only else features
        vals = []
        for feature in selected:
            if feature not in z_frame.columns:
                continue
            values = pd.to_numeric(z_frame[feature], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
            if values.empty:
                continue
            arr = values.to_numpy(dtype=float)
            if directional:
                vals.append(float(np.nanmax(arr * feature_direction(feature))))
            else:
                vals.append(float(np.nanmax(np.abs(arr))))
        scores[root_metric] = float(max(vals) if vals else 0.0)
    return scores


def compute_onset_scores(
    normal: pd.DataFrame,
    abnormal: pd.DataFrame,
    root_metric_map: dict[str, list[str]],
    threshold: float,
) -> dict[str, float]:
    scores = {}
    if abnormal.empty or normal.empty:
        return {root: 0.0 for root in root_metric_map}
    all_features = sorted({feature for features in root_metric_map.values() for feature in features})
    median, scale = robust_stats(normal[all_features])
    ordered = abnormal.sort_values("t_window")
    for root_metric, features in root_metric_map.items():
        best = 0.0
        for feature in features:
            values = pd.to_numeric(ordered[feature], errors="coerce").replace([np.inf, -np.inf], np.nan)
            z = (values - float(median.get(feature, 0.0))) / max(float(scale.get(feature, 1.0)), 1e-9)
            support = z.to_numpy(dtype=float) * feature_direction(feature)
            active = np.flatnonzero(np.isfinite(support) & (support >= threshold))
            if len(active) == 0:
                continue
            first = int(active[0])
            n = max(len(support), 1)
            early = 1.0 - (first / n)
            strength = min(float(np.nanmax(support[active])) / max(threshold, 1e-12), 2.0) / 2.0
            best = max(best, float(0.7 * early + 0.3 * strength))
        scores[root_metric] = best
    return scores


def clean_for_pyrca(normal: pd.DataFrame, abnormal: pd.DataFrame, columns: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    normal_df = normal[columns].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    abnormal_df = abnormal[columns].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    keep = []
    for column in columns:
        if normal_df[column].notna().sum() < 2 or abnormal_df[column].notna().sum() < 1:
            continue
        if normal_df[column].nunique(dropna=True) <= 1 and abnormal_df[column].nunique(dropna=True) <= 1:
            continue
        keep.append(column)
    if not keep:
        return pd.DataFrame(), pd.DataFrame(), []
    med = normal_df[keep].median(numeric_only=True).fillna(0.0)
    return normal_df[keep].fillna(med).fillna(0.0), abnormal_df[keep].fillna(med).fillna(0.0), keep


def compute_pyrca_raw_scores(
    normal: pd.DataFrame,
    abnormal: pd.DataFrame,
    primary_features: dict[str, str],
    root_metrics: list[str],
) -> tuple[dict[str, float], str]:
    if not PYRCA_AVAILABLE or HT is None or HTConfig is None:
        return {root: 0.0 for root in root_metrics}, "pyrca_unavailable"
    root_normal = pd.DataFrame({root: normal[primary_features[root]].to_numpy() for root in root_metrics})
    root_abnormal = pd.DataFrame({root: abnormal[primary_features[root]].to_numpy() for root in root_metrics})
    normal_df, abnormal_df, keep = clean_for_pyrca(root_normal, root_abnormal, root_metrics)
    if not keep:
        return {root: 0.0 for root in root_metrics}, "no_valid_pyrca_features"
    try:
        graph = pd.DataFrame(0, index=keep, columns=keep, dtype=int)
        model = HT(HTConfig(graph=graph, root_cause_top_k=len(keep)))
        model.train(normal_df)
        results = model.find_root_causes(abnormal_df, anomalous_metrics=None).to_list()
        raw = {str(item["root_cause"]): float(item["score"]) for item in results}
        return {root: float(raw.get(root, 0.0)) for root in root_metrics}, ""
    except Exception as exc:
        return {root: 0.0 for root in root_metrics}, f"pyrca_failed:{type(exc).__name__}"


def rank_with_weights(signal_scores: dict[str, dict[str, float]], root_metrics: list[str], weights: dict[str, float]) -> tuple[list[str], dict[str, float]]:
    normalized = {name: normalize_score_map(signal_scores.get(name, {}), root_metrics) for name in SIGNALS}
    weight_sum = max(1e-12, sum(float(weights.get(name, 0.0)) for name in SIGNALS))
    final_scores = {}
    for root in root_metrics:
        score = 0.0
        for name in SIGNALS:
            score += (float(weights.get(name, 0.0)) / weight_sum) * normalized[name].get(root, 0.0)
        final_scores[root] = float(score)
    ranked = sorted(root_metrics, key=lambda root: (-final_scores.get(root, 0.0), root))
    return ranked, final_scores


def root_type_scores(metric_scores: dict[str, float], root_type_map: dict[str, list[str]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for metric, score in metric_scores.items():
        for root_type in root_type_map.get(metric, []):
            out[root_type] = max(out.get(root_type, 0.0), float(score))
    return out


def rank_event(
    segment: pd.Series,
    node_metrics: pd.DataFrame,
    root_metric_map: dict[str, list[str]],
    primary_features: dict[str, str],
    root_metrics: list[str],
    host_stats: dict[str, tuple[pd.Series, pd.Series]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    start = float(segment["start_time"])
    end = float(segment["end_time"])
    before = node_metrics[(node_metrics["t_window"] < start) & (node_metrics["t_window"] >= start - args.normal_before_seconds)]
    if len(before) < args.min_normal_points:
        before = node_metrics[node_metrics["t_window"] < start].tail(args.min_normal_points * 4)
    abnormal = node_metrics[(node_metrics["t_window"] >= start) & (node_metrics["t_window"] <= end)]
    if len(before) < args.min_normal_points:
        return {"status": "skipped", "skip_reason": "insufficient_normal_window"}
    if len(abnormal) < args.min_abnormal_points:
        return {"status": "skipped", "skip_reason": "insufficient_abnormal_window"}

    all_mapped_features = sorted({feature for features in root_metric_map.values() for feature in features})
    normal_median, normal_scale = robust_stats(before[all_mapped_features])
    abnormal_median = abnormal[all_mapped_features].median(axis=0).fillna(normal_median)
    local_z = {
        feature: float((float(abnormal_median.get(feature, 0.0)) - float(normal_median.get(feature, 0.0))) / max(float(normal_scale.get(feature, 1.0)), 1e-9))
        for feature in all_mapped_features
    }
    deviation = root_scores_from_feature_z(local_z, root_metric_map, directional=False)
    directional = root_scores_from_feature_z(local_z, root_metric_map, directional=True)
    onset = compute_onset_scores(before, abnormal, root_metric_map, args.onset_z_threshold)

    global_median, global_scale = host_stats[str(segment["node_id"])]
    abnormal_global_median = abnormal[all_mapped_features].median(axis=0).fillna(global_median)
    global_z = {
        feature: float((float(abnormal_global_median.get(feature, 0.0)) - float(global_median.get(feature, 0.0))) / max(float(global_scale.get(feature, 1.0)), 1e-9))
        for feature in all_mapped_features
    }
    hgb = root_scores_from_feature_z(global_z, root_metric_map, directional=False)
    raw, raw_status = compute_pyrca_raw_scores(before, abnormal, primary_features, root_metrics)

    status = "ok" if not raw_status.startswith("pyrca_failed") else "ok"
    return {
        "status": status,
        "skip_reason": raw_status,
        "signal_scores": {
            "raw": raw,
            "deviation": deviation,
            "directional": directional,
            "onset": onset,
            "hgb": hgb,
        },
        "normal_points": int(len(before)),
        "abnormal_points": int(len(abnormal)),
        "features_used": all_mapped_features,
    }


def generate_base_scores(
    segments: pd.DataFrame,
    metrics: pd.DataFrame,
    root_metric_map: dict[str, list[str]],
    primary_features: dict[str, str],
    strict_features: list[str],
    args: argparse.Namespace,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    root_metrics = sorted(root_metric_map)
    host_stats_map = host_global_stats(metrics, strict_features)
    by_node = {node_id: group.reset_index(drop=True) for node_id, group in metrics.groupby("node_id", dropna=False)}
    rows = []
    records = []
    for idx, segment in segments.iterrows():
        node_metrics = by_node.get(str(segment["node_id"]))
        if node_metrics is None or node_metrics.empty:
            result = {"status": "skipped", "skip_reason": "missing_node_metrics"}
        else:
            result = rank_event(segment, node_metrics, root_metric_map, primary_features, root_metrics, host_stats_map, args)
        signal_scores = result.get("signal_scores", {name: {root: 0.0 for root in root_metrics} for name in SIGNALS})
        base = {
            "segment_id": segment["segment_id"],
            "node_id": segment["node_id"],
            "split": segment["split"],
            "split_semantic": segment["split_semantic"],
            "start_time": float(segment["start_time"]),
            "end_time": float(segment["end_time"]),
            "segment_score": float(segment.get("segment_score", 0.0)),
            "status": result.get("status", "skipped"),
            "skip_reason": result.get("skip_reason", ""),
            "normal_points": result.get("normal_points", ""),
            "abnormal_points": result.get("abnormal_points", ""),
            "candidate_root_metrics": "|".join(root_metrics),
            "features_used": "|".join(result.get("features_used", [])),
        }
        for name in SIGNALS:
            base[f"{name}_scores_json"] = json.dumps(signal_scores.get(name, {}), ensure_ascii=False)
        rows.append(base)
        records.append({"row": base, "signal_scores": signal_scores})
        if (idx + 1) % 1000 == 0:
            print(json.dumps({"processed_segments": idx + 1, "total_segments": len(segments)}, ensure_ascii=False))
    return pd.DataFrame(rows), records


def evaluate_ranked(
    topk: pd.DataFrame,
    root_type_topk: pd.DataFrame,
    eval_sidecar: pd.DataFrame,
    root_type_map: dict[str, list[str]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    type_by_segment = root_type_topk.set_index("segment_id")["pyrca_root_type_topk"].to_dict()
    merged = topk.merge(eval_sidecar, on=["segment_id", "node_id", "split", "split_semantic"], how="left")
    rows = []
    for row in merged.itertuples(index=False):
        top_metrics = split_pipe(getattr(row, "pyrca_root_metric_topk", ""))
        top_types = split_pipe(type_by_segment.get(row.segment_id, ""))
        matched = bool(getattr(row, "matched", False))
        root_metric = str(getattr(row, "evaluation_root_metric", ""))
        root_type = str(getattr(row, "evaluation_root_type", ""))
        metric_rank = rank_of(root_metric, top_metrics) if matched and root_metric else None
        type_rank = rank_of(root_type, top_types) if matched and root_type else None
        metric_scores = score_metrics(metric_rank)
        type_scores = score_metrics(type_rank)
        rows.append(
            {
                "segment_id": row.segment_id,
                "node_id": row.node_id,
                "split": row.split,
                "split_semantic": row.split_semantic,
                "status": row.status,
                "skip_reason": row.skip_reason,
                "matched": matched,
                "matched_event_id": getattr(row, "matched_event_id", ""),
                "evaluation_root_metric": root_metric,
                "evaluation_root_type": root_type,
                "rank_of_root_metric": metric_rank if metric_rank is not None else "",
                "rank_of_root_type": type_rank if type_rank is not None else "",
                "hit_at_1": metric_scores["hit_at_1"],
                "hit_at_3": metric_scores["hit_at_3"],
                "hit_at_5": metric_scores["hit_at_5"],
                "mrr": metric_scores["mrr"],
                "ndcg_at_5": metric_scores["ndcg_at_5"],
                "root_type_hit_at_1": type_scores["hit_at_1"],
                "root_type_hit_at_3": type_scores["hit_at_3"],
                "root_type_hit_at_5": type_scores["hit_at_5"],
                "match_overlap_seconds": getattr(row, "match_overlap_seconds", ""),
                "match_iou": getattr(row, "match_iou", ""),
                "match_overlap_over_event": getattr(row, "match_overlap_over_event", ""),
                "match_overlap_over_segment": getattr(row, "match_overlap_over_segment", ""),
                "overlap_event_count": getattr(row, "overlap_event_count", 0),
                "multi_event_segment": getattr(row, "multi_event_segment", False),
                "true_root_in_candidates": bool(root_metric in split_pipe(row.candidate_root_metrics)) if matched else False,
            }
        )
    eval_rows = pd.DataFrame(rows)
    return eval_rows, summarize_eval(eval_rows)


def metric_summary_for_group(frame: pd.DataFrame) -> dict[str, Any]:
    valid = frame[frame["matched"].astype(bool) & frame["status"].astype(str).eq("ok")].copy()
    if valid.empty:
        return {
            "events_ok": 0,
            "RootMetric Hit@1": None,
            "RootMetric Hit@3": None,
            "RootMetric Hit@5": None,
            "MRR": None,
            "NDCG@5": None,
            "RootType Hit@1": None,
            "RootType Hit@3": None,
            "RootType Hit@5": None,
        }
    return {
        "events_ok": int(len(valid)),
        "RootMetric Hit@1": float(valid["hit_at_1"].mean()),
        "RootMetric Hit@3": float(valid["hit_at_3"].mean()),
        "RootMetric Hit@5": float(valid["hit_at_5"].mean()),
        "MRR": float(valid["mrr"].mean()),
        "NDCG@5": float(valid["ndcg_at_5"].mean()),
        "RootType Hit@1": float(valid["root_type_hit_at_1"].mean()),
        "RootType Hit@3": float(valid["root_type_hit_at_3"].mean()),
        "RootType Hit@5": float(valid["root_type_hit_at_5"].mean()),
        "true_root_in_candidate_rate": float(valid["true_root_in_candidates"].mean()),
        "multi_event_segment_rate": float(valid["multi_event_segment"].mean()) if "multi_event_segment" in valid else None,
    }


def summarize_eval(eval_rows: pd.DataFrame) -> dict[str, Any]:
    matched = eval_rows[eval_rows["matched"].astype(bool)]
    ok = matched[matched["status"].astype(str).eq("ok")]
    summary = {
        "segments_total": int(len(eval_rows)),
        "matched_segments": int(len(matched)),
        "unmatched_segments": int(len(eval_rows) - len(matched)),
        "events_ok": int(len(ok)),
        "events_skipped_or_failed": int(len(matched) - len(ok)),
        "skip_reason_counts": dict(Counter(eval_rows.loc[eval_rows["status"].astype(str).ne("ok"), "skip_reason"].astype(str))),
    }
    summary.update(metric_summary_for_group(eval_rows))
    by_split = {}
    for split in ["train_platform_a", "val_cross_platform_b", "test_holdout"]:
        split_frame = eval_rows[eval_rows["split"].astype(str).eq(split)]
        if not split_frame.empty and "split_semantic" in split_frame.columns:
            split_semantic = str(split_frame["split_semantic"].dropna().astype(str).mode().iloc[0])
        else:
            split_semantic = V3_SPLIT_SEMANTICS.get(split, split)
        by_split[split] = {
            "split_semantic": split_semantic,
            "segments_total": int(len(split_frame)),
            "matched_segments": int(split_frame["matched"].astype(bool).sum()) if not split_frame.empty else 0,
            **metric_summary_for_group(split_frame),
        }
    summary["by_split"] = by_split
    by_root_type = {}
    for root_type in sorted(ok["evaluation_root_type"].dropna().astype(str).unique()):
        group = ok[ok["evaluation_root_type"].astype(str).eq(root_type)]
        by_root_type[root_type] = metric_summary_for_group(group)
    summary["per_root_type"] = by_root_type
    special = {}
    for root_metric in ["forks_rate", "memory_usage_bytes", "nodeexp_disk_write_mibs"]:
        group = ok[ok["evaluation_root_metric"].astype(str).eq(root_metric)]
        special[root_metric] = metric_summary_for_group(group)
    summary["special_root_metric_slices"] = special
    return summary


def generate_weight_grid(step: float) -> list[dict[str, float]]:
    if not (0.0 < step <= 1.0):
        raise ValueError("--grid-step must be in (0, 1].")
    units = int(round(1.0 / step))
    if abs((1.0 / units) - step) > 1e-9:
        raise ValueError("--grid-step must divide 1.0 exactly, e.g. 0.2 or 0.25.")
    weights: list[dict[str, float]] = []

    def add(prefix: list[int], remaining: int, signal_index: int) -> None:
        if signal_index == len(SIGNALS) - 1:
            vals = [*prefix, remaining]
            weights.append({name: value / units for name, value in zip(SIGNALS, vals)})
            return
        for value in range(remaining + 1):
            add([*prefix, value], remaining - value, signal_index + 1)

    add([], units, 0)
    return weights


def annotate_rankings(
    base_df: pd.DataFrame,
    records: list[dict[str, Any]],
    weights: dict[str, float],
    root_type_map: dict[str, list[str]],
    top_k: int,
    policy_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    root_metrics = split_pipe(base_df.iloc[0]["candidate_root_metrics"]) if not base_df.empty else []
    topk_rows = []
    score_rows = []
    type_rows = []
    for record in records:
        row = dict(record["row"])
        signal_scores = record["signal_scores"]
        ranked, final_scores = rank_with_weights(signal_scores, root_metrics, weights)
        metric_topk = ranked[:top_k]
        type_score_map = root_type_scores(final_scores, root_type_map)
        type_ranked = sorted(type_score_map, key=lambda root_type: (-type_score_map[root_type], root_type))
        topk_rows.append(
            {
                "segment_id": row["segment_id"],
                "node_id": row["node_id"],
                "split": row["split"],
                "split_semantic": row["split_semantic"],
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "segment_score": row["segment_score"],
                "status": row["status"],
                "skip_reason": row["skip_reason"],
                "normal_points": row["normal_points"],
                "abnormal_points": row["abnormal_points"],
                "candidate_root_metrics": row["candidate_root_metrics"],
                "pyrca_root_metric_topk": "|".join(metric_topk),
                "pyrca_scores_json": json.dumps({metric: final_scores[metric] for metric in metric_topk}, ensure_ascii=False),
                "selected_weights_json": json.dumps(weights, ensure_ascii=False),
                "rerank_policy": policy_name,
            }
        )
        type_rows.append(
            {
                "segment_id": row["segment_id"],
                "node_id": row["node_id"],
                "split": row["split"],
                "split_semantic": row["split_semantic"],
                "pyrca_root_type_topk": "|".join(type_ranked[:top_k]),
                "root_type_scores_json": json.dumps({name: type_score_map[name] for name in type_ranked[:top_k]}, ensure_ascii=False),
                "root_type_mapping_source": "v3_label_space_public_mapping",
            }
        )
        for rank, root_metric in enumerate(ranked, start=1):
            score_rows.append(
                {
                    "segment_id": row["segment_id"],
                    "node_id": row["node_id"],
                    "split": row["split"],
                    "split_semantic": row["split_semantic"],
                    "candidate_root_metric": root_metric,
                    "rank": rank,
                    "final_score": final_scores.get(root_metric, 0.0),
                    "raw_score": signal_scores["raw"].get(root_metric, 0.0),
                    "deviation_score": signal_scores["deviation"].get(root_metric, 0.0),
                    "directional_score": signal_scores["directional"].get(root_metric, 0.0),
                    "onset_score": signal_scores["onset"].get(root_metric, 0.0),
                    "hgb_score": signal_scores["hgb"].get(root_metric, 0.0),
                }
            )
    return pd.DataFrame(topk_rows), pd.DataFrame(type_rows), pd.DataFrame(score_rows)


def objective_tuple(summary: dict[str, Any]) -> tuple[float, float, float, float, float]:
    def val(name: str) -> float:
        value = summary.get(name)
        return 0.0 if value is None else float(value)

    return (
        val("RootMetric Hit@1"),
        val("MRR"),
        val("NDCG@5"),
        val("RootMetric Hit@3"),
        val("RootMetric Hit@5"),
    )


def tune_weights(
    base_df: pd.DataFrame,
    records: list[dict[str, Any]],
    eval_sidecar: pd.DataFrame,
    root_type_map: dict[str, list[str]],
    args: argparse.Namespace,
) -> tuple[dict[str, float], pd.DataFrame, dict[str, Any]]:
    dev_indices = [idx for idx, record in enumerate(records) if record["row"]["split"] == "train_platform_a"]
    if not dev_indices:
        return dict(FIXED_B_WEIGHTS), pd.DataFrame(), {}
    dev_base = base_df.iloc[dev_indices].reset_index(drop=True)
    dev_records = [records[idx] for idx in dev_indices]
    dev_eval = eval_sidecar[eval_sidecar["segment_id"].isin(set(dev_base["segment_id"].astype(str)))].copy()

    tuning_rows = []
    best_weights = dict(FIXED_B_WEIGHTS)
    best_summary: dict[str, Any] = {}
    best_objective: tuple[float, float, float, float, float] | None = None
    for weights in generate_weight_grid(args.grid_step):
        topk, type_topk, _ = annotate_rankings(dev_base, dev_records, weights, root_type_map, args.top_k, "candidate")
        _, summary = evaluate_ranked(topk, type_topk, dev_eval, root_type_map)
        objective = objective_tuple(summary)
        tuning_rows.append(
            {
                **{f"weight_{name}": weights[name] for name in SIGNALS},
                "RootMetric Hit@1": summary.get("RootMetric Hit@1"),
                "RootMetric Hit@3": summary.get("RootMetric Hit@3"),
                "RootMetric Hit@5": summary.get("RootMetric Hit@5"),
                "MRR": summary.get("MRR"),
                "NDCG@5": summary.get("NDCG@5"),
                "RootType Hit@1": summary.get("RootType Hit@1"),
                "events_ok": summary.get("events_ok"),
                "_objective": objective,
            }
        )
        if best_objective is None or objective > best_objective:
            best_objective = objective
            best_weights = dict(weights)
            best_summary = summary
    tuning_rows = sorted(tuning_rows, key=lambda item: item["_objective"], reverse=True)
    for idx, item in enumerate(tuning_rows, start=1):
        item["objective_rank"] = idx
        del item["_objective"]
    return best_weights, pd.DataFrame(tuning_rows), best_summary


def forbidden_column_audit(files: dict[str, Path], evaluation_only_files: set[str]) -> dict[str, Any]:
    details = {}
    runtime_passes = True
    for name, path in files.items():
        if not path.exists():
            details[name] = {"exists": False, "forbidden_columns": [], "evaluation_only": name in evaluation_only_files}
            continue
        columns = pd.read_csv(path, nrows=0).columns.tolist()
        forbidden = sorted(set(columns) & FORBIDDEN_RUNTIME_COLUMNS)
        evaluation_only = name in evaluation_only_files
        if forbidden and not evaluation_only:
            runtime_passes = False
        details[name] = {
            "exists": True,
            "evaluation_only": evaluation_only,
            "forbidden_columns": forbidden,
            "column_count": len(columns),
        }
    return {"runtime_files_pass": runtime_passes, "files": details}


def write_readme(output_dir: Path, line: str, summary: dict[str, Any]) -> None:
    line_name = "B" if line == "b" else "C"
    calibration = (
        "固定 v2 no-oracle 融合权重迁移；未使用任何 v3 标签调权重。"
        if line == "b"
        else "仅使用 v3_dev_calibration 标签选择融合权重；external/holdout 只用于冻结后评估。"
    )
    external = summary.get("by_split", {}).get("val_cross_platform_b", {})
    holdout = summary.get("by_split", {}).get("test_holdout", {})
    text = f"""# Round 3 SecondModule {line_name} Line

本目录是第三轮第二模块 PyRCA v3 no-oracle 输出。

## 口径

- 输入窗口来自第一模块 {line_name} 线 `predicted_segments.csv`。
- 排序运行文件不包含 per-event 真值字段。
- `pyrca_evaluation_rows.csv` 为 evaluation-only 文件，后续模块默认不得读取。
- {calibration}

## 指标

| split | RootMetric Hit@1 | Hit@3 | Hit@5 | MRR | RootType Hit@1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| external | {external.get('RootMetric Hit@1')} | {external.get('RootMetric Hit@3')} | {external.get('RootMetric Hit@5')} | {external.get('MRR')} | {external.get('RootType Hit@1')} |
| holdout | {holdout.get('RootMetric Hit@1')} | {holdout.get('RootMetric Hit@3')} | {holdout.get('RootMetric Hit@5')} | {holdout.get('MRR')} | {holdout.get('RootType Hit@1')} |

## 文件

- `pyrca_root_metric_topk.csv`: 下游运行 Top-K，clean no-truth。
- `pyrca_root_type_topk.csv`: 由公开 label space 映射得到的 root_type Top-K，clean no-truth。
- `pyrca_event_scores.csv`: 每个预测段的候选根因多信号分数，clean no-truth。
- `pyrca_evaluation_rows.csv`: 离线评估行，包含匹配真值和 hit/rank 字段，evaluation-only。
- `pyrca_metrics_summary.json`: 总体、split、root_type 指标。
- `event_oracle_upper_bound_metrics_summary.json`: 真实事件窗口诊断口径，仅用于窗口误差分析。
- `metadata.json`: 输入、策略、split 使用和标签使用记录。
- `leakage_audit.json`: 运行时文件与 evaluation-only 文件的字段审计。
"""
    output_dir.joinpath("README.md").write_text(text, encoding="utf-8")


def write_upper_bound_summary(
    output_dir: Path,
    summary: dict[str, Any],
    upper_summary: dict[str, Any],
) -> dict[str, Any]:
    compact = {
        "by_split": upper_summary.get("by_split", {}),
        "overall": {
            key: upper_summary.get(key)
            for key in [
                "events_ok",
                "RootMetric Hit@1",
                "RootMetric Hit@3",
                "RootMetric Hit@5",
                "MRR",
                "NDCG@5",
                "RootType Hit@1",
            ]
        },
    }
    gaps = {}
    for split in ["val_cross_platform_b", "test_holdout"]:
        clean_split = summary.get("by_split", {}).get(split, {})
        upper_split = upper_summary.get("by_split", {}).get(split, {})
        gaps[split] = {}
        for metric in ["RootMetric Hit@1", "RootMetric Hit@3", "RootMetric Hit@5", "MRR", "NDCG@5"]:
            clean_value = clean_split.get(metric)
            upper_value = upper_split.get(metric)
            gaps[split][metric] = None if clean_value is None or upper_value is None else float(upper_value) - float(clean_value)
    summary["event_oracle_upper_bound_generated"] = True
    summary["event_oracle_upper_bound"] = compact
    summary["no_oracle_to_event_oracle_upper_bound_gap"] = gaps
    write_json(output_dir / "event_oracle_upper_bound_metrics_summary.json", upper_summary)
    write_json(output_dir / "pyrca_metrics_summary.json", summary)
    metadata_path = output_dir / "metadata.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata.setdefault("outputs", {})["event_oracle_upper_bound_summary"] = safe_rel(
            output_dir / "event_oracle_upper_bound_metrics_summary.json"
        )
        metadata["event_oracle_diagnostic"] = {
            "generated": True,
            "uses_true_event_windows": True,
            "clean_mainline": False,
            "labels_used_for_scoring": False,
            "labels_used_for_metrics_only": True,
        }
        write_json(metadata_path, metadata)
    return summary


def compute_event_oracle_upper_bound(
    output_dir: Path,
    weights: dict[str, float],
    policy_name: str,
    oracle_base: pd.DataFrame,
    oracle_records: list[dict[str, Any]],
    oracle_eval: pd.DataFrame,
    root_type_map: dict[str, list[str]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    oracle_topk, oracle_type_topk, _ = annotate_rankings(
        oracle_base,
        oracle_records,
        weights,
        root_type_map,
        args.top_k,
        f"{policy_name}_event_oracle_upper_bound",
    )
    _, upper_summary = evaluate_ranked(oracle_topk, oracle_type_topk, oracle_eval, root_type_map)
    upper_summary.update(
        {
            "diagnostic_only": True,
            "uses_true_event_windows": True,
            "uses_true_root_for_scoring": False,
            "uses_true_root_for_metrics_only": True,
            "weights": weights,
            "rerank_policy": f"{policy_name}_event_oracle_upper_bound",
        }
    )
    write_json(output_dir / "event_oracle_upper_bound_metrics_summary.json", upper_summary)
    return upper_summary


def run_line(
    line: str,
    metrics: pd.DataFrame,
    events: pd.DataFrame,
    strict_features: list[str],
    root_metric_map: dict[str, list[str]],
    primary_features: dict[str, str],
    root_type_map: dict[str, list[str]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    started = time.perf_counter()
    output_dir = args.output_dir if args.output_dir is not None else args.output_root / LINE_OUTPUTS[line]
    output_dir.mkdir(parents=True, exist_ok=True)

    first_output = args.first_module_output if args.first_module_output is not None else FIRST_MODULE_OUTPUTS[line]
    segments = load_segments(first_output, args.event_limit)
    eval_sidecar = build_eval_sidecar(segments, events)
    base_df, records = generate_base_scores(segments, metrics, root_metric_map, primary_features, strict_features, args)

    if line == "b":
        selected_weights = dict(FIXED_B_WEIGHTS)
        policy_name = "v2_nooracle_fixed_weights_migrated"
        tuning_df = pd.DataFrame()
        selected_dev_summary = {}
        label_usage = {
            "uses_v3_labels_for_weight_selection": False,
            "weight_selection_split": None,
            "external_holdout_labels_used_for_selection": False,
        }
    else:
        selected_weights, tuning_df, selected_dev_summary = tune_weights(base_df, records, eval_sidecar, root_type_map, args)
        policy_name = "v3_dev_calibrated_multi_signal"
        label_usage = {
            "uses_v3_labels_for_weight_selection": True,
            "weight_selection_split": "train_platform_a / v3_dev_calibration",
            "external_holdout_labels_used_for_selection": False,
        }

    topk, type_topk, event_scores = annotate_rankings(base_df, records, selected_weights, root_type_map, args.top_k, policy_name)
    eval_rows, summary = evaluate_ranked(topk, type_topk, eval_sidecar, root_type_map)
    summary.update(
        {
            "line": line,
            "line_output": output_dir.name,
            "top_k": args.top_k,
            "candidate_limit": args.candidate_limit,
            "selected_weights": selected_weights,
            "rerank_policy": policy_name,
            "selection_split": label_usage["weight_selection_split"],
            "runtime_seconds": time.perf_counter() - started,
            "pyrca_available": PYRCA_AVAILABLE,
            "event_oracle_upper_bound_generated": False,
        }
    )

    if args.event_oracle_upper_bound:
        oracle_segments = build_event_oracle_segments(events, args.event_limit)
        oracle_eval = build_eval_sidecar(oracle_segments, events)
        oracle_base, oracle_records = generate_base_scores(
            oracle_segments, metrics, root_metric_map, primary_features, strict_features, args
        )
        upper_summary = compute_event_oracle_upper_bound(
            output_dir,
            selected_weights,
            policy_name,
            oracle_base,
            oracle_records,
            oracle_eval,
            root_type_map,
            args,
        )
        summary = write_upper_bound_summary(output_dir, summary, upper_summary)

    topk_path = output_dir / "pyrca_root_metric_topk.csv"
    type_path = output_dir / "pyrca_root_type_topk.csv"
    scores_path = output_dir / "pyrca_event_scores.csv"
    eval_path = output_dir / "pyrca_evaluation_rows.csv"
    summary_path = output_dir / "pyrca_metrics_summary.json"
    metadata_path = output_dir / "metadata.json"
    audit_path = output_dir / "leakage_audit.json"

    topk.to_csv(topk_path, index=False)
    type_topk.to_csv(type_path, index=False)
    event_scores.to_csv(scores_path, index=False)
    eval_rows.to_csv(eval_path, index=False)
    if not tuning_df.empty:
        tuning_df.to_csv(output_dir / "dev_tuning_results.csv", index=False)
    write_json(summary_path, summary)

    metadata = {
        "task": "Round-3 v3 PyRCA no-oracle root candidate ranking",
        "line": line,
        "dataset_protocol": "v3_24h_strong_label_node_exporter",
        "inputs": {
            "first_module_predicted_segments": safe_rel(first_output / "predicted_segments.csv"),
            "v3_multiview_metrics": safe_rel(args.v3_output_dir / "multiview_metrics_15s.csv.gz"),
            "strict_feature_columns": safe_rel(args.v3_output_dir / "model_feature_columns_strict.txt"),
            "root_metric_feature_map": safe_rel(args.v3_output_dir / "root_metric_feature_map.csv"),
            "event_catalog_for_evaluation_sidecar_only": safe_rel(args.event_catalog),
        },
        "outputs": {
            "root_metric_topk": safe_rel(topk_path),
            "root_type_topk": safe_rel(type_path),
            "event_scores": safe_rel(scores_path),
            "evaluation_rows": safe_rel(eval_path),
            "summary": safe_rel(summary_path),
            "leakage_audit": safe_rel(audit_path),
        },
        "split_protocol": V3_SPLIT_SEMANTICS,
        "no_oracle": True,
        "label_usage": {
            **label_usage,
            "root_metric_root_type_in_runtime_inputs": False,
            "root_metric_root_type_in_runtime_outputs": False,
            "root_metric_root_type_in_evaluation_only_rows": True,
            "external_holdout_labels_used_for_metrics_only": True,
        },
        "feature_policy": {
            "strict_features_source": "model_feature_columns_strict.txt",
            "strict_feature_count": len(strict_features),
            "proc_features_in_clean_mainline": False,
            "root_metric_candidates": sorted(root_metric_map),
            "root_metric_clean_features": root_metric_map,
        },
        "pyrca": {
            "available": PYRCA_AVAILABLE,
            "source": PYRCA_SOURCE,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
    }
    write_json(metadata_path, metadata)

    runtime_files = {
        "pyrca_root_metric_topk": topk_path,
        "pyrca_root_type_topk": type_path,
        "pyrca_event_scores": scores_path,
        "pyrca_evaluation_rows": eval_path,
    }
    leakage_audit = {
        "line": line,
        "passes": True,
        "runtime_truth_fields_absent": True,
        "evaluation_rows_are_evaluation_only": True,
        "forbidden_runtime_columns": sorted(FORBIDDEN_RUNTIME_COLUMNS),
        "file_column_audit": forbidden_column_audit(runtime_files, {"pyrca_evaluation_rows"}),
        "label_usage": metadata["label_usage"],
        "feature_audit": {
            "forbidden_features_in_strict_list": sorted(set(strict_features) & LABEL_OR_AUDIT_INPUT_COLUMNS),
            "proc_features_in_strict_list": sorted(feature for feature in strict_features if feature.startswith("proc__")),
            "passes": not (set(strict_features) & LABEL_OR_AUDIT_INPUT_COLUMNS)
            and not any(feature.startswith("proc__") for feature in strict_features),
        },
        "notes": [
            "Root truth fields are only written to pyrca_evaluation_rows.csv.",
            "External and holdout labels are not used for weight selection.",
        ],
    }
    leakage_audit["passes"] = bool(
        leakage_audit["file_column_audit"]["runtime_files_pass"] and leakage_audit["feature_audit"]["passes"]
    )
    write_json(audit_path, leakage_audit)
    write_readme(output_dir, line, summary)

    print(json.dumps({"line": line, "output_dir": safe_rel(output_dir), "summary": summary}, ensure_ascii=False, default=json_default))
    return summary


def run_upper_bound_only(
    lines: list[str],
    metrics: pd.DataFrame,
    events: pd.DataFrame,
    strict_features: list[str],
    root_metric_map: dict[str, list[str]],
    primary_features: dict[str, str],
    root_type_map: dict[str, list[str]],
    args: argparse.Namespace,
) -> None:
    oracle_segments = build_event_oracle_segments(events, args.event_limit)
    oracle_eval = build_eval_sidecar(oracle_segments, events)
    oracle_base, oracle_records = generate_base_scores(
        oracle_segments, metrics, root_metric_map, primary_features, strict_features, args
    )
    for line in lines:
        output_dir = args.output_dir if args.output_dir is not None else args.output_root / LINE_OUTPUTS[line]
        summary_path = output_dir / "pyrca_metrics_summary.json"
        if not summary_path.exists():
            raise FileNotFoundError(f"Existing summary required for --upper-bound-only: {summary_path}")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        weights = {key: float(value) for key, value in summary["selected_weights"].items()}
        policy_name = str(summary.get("rerank_policy", "round3_policy"))
        upper_summary = compute_event_oracle_upper_bound(
            output_dir,
            weights,
            policy_name,
            oracle_base,
            oracle_records,
            oracle_eval,
            root_type_map,
            args,
        )
        updated = write_upper_bound_summary(output_dir, summary, upper_summary)
        print(
            json.dumps(
                {
                    "line": line,
                    "upper_bound_output": safe_rel(output_dir / "event_oracle_upper_bound_metrics_summary.json"),
                    "external_hit1": updated["event_oracle_upper_bound"]["by_split"]["val_cross_platform_b"][
                        "RootMetric Hit@1"
                    ],
                    "holdout_hit1": updated["event_oracle_upper_bound"]["by_split"]["test_holdout"][
                        "RootMetric Hit@1"
                    ],
                },
                ensure_ascii=False,
                default=json_default,
            )
        )


def main() -> None:
    args = parse_args()
    started = time.perf_counter()
    strict_features = read_strict_features(args.v3_output_dir / "model_feature_columns_strict.txt")
    root_metric_map, primary_features = load_root_metric_map(args.v3_output_dir / "root_metric_feature_map.csv", strict_features)
    if args.candidate_limit < len(root_metric_map):
        print(
            json.dumps(
                {
                    "warning": "candidate_limit is smaller than v3 root metric space; using full v3 candidate space for no-leak coverage.",
                    "requested_candidate_limit": args.candidate_limit,
                    "root_metric_count": len(root_metric_map),
                },
                ensure_ascii=False,
            )
        )
    metrics = load_metrics(args.v3_output_dir, strict_features)
    events = load_events(args.event_catalog)
    root_type_map = load_root_type_map(events)

    lines = ["b", "c"] if args.line == "all" else [args.line]
    if args.upper_bound_only:
        run_upper_bound_only(
            lines,
            metrics,
            events,
            strict_features,
            root_metric_map,
            primary_features,
            root_type_map,
            args,
        )
        print(json.dumps({"completed_upper_bound_only": lines, "runtime_seconds": time.perf_counter() - started}, ensure_ascii=False, default=json_default))
        return

    summaries = {}
    for line in lines:
        summaries[line] = run_line(line, metrics, events, strict_features, root_metric_map, primary_features, root_type_map, args)
    print(json.dumps({"completed_lines": lines, "runtime_seconds": time.perf_counter() - started}, ensure_ascii=False, default=json_default))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
