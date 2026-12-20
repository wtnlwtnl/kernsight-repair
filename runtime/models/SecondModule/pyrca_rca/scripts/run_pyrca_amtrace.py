# -*- coding: utf-8 -*-
import argparse
from collections import Counter
import gzip
import io
import json
import math
import platform
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
MODELS_ROOT = REPO_ROOT / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.dataset_registry import get_dataset_spec  # noqa: E402

from kernsight_rca.windows import finite_frames, finite_matrix, ordered_times, select_windows  # noqa: E402

PYRCA_SRC = REPO_ROOT / "models" / "PyRCA-repro" / "official" / "PyRCA"
if PYRCA_SRC.exists():
    sys.path.insert(0, str(PYRCA_SRC))

if not hasattr(np, "product"):
    np.product = np.prod

import pyrca  # noqa: E402
from pyrca.analyzers.ht import HT, HTConfig  # noqa: E402


AMTRACE_OUTPUT = get_dataset_spec("amtrace-v2-complex").data_output_dir
METRICS_PARTS = sorted(AMTRACE_OUTPUT.glob("amtrace_kernel_metrics_1min_audited.csv.gz.part-*"))
GRAPH_EDGES_PATH = AMTRACE_OUTPUT / "amtrace_metric_graph_edges_audited.csv"

RCA_INPUTS_DIR = PIPELINE_ROOT / "outputs" / "rca_inputs"
DEFAULT_INPUT = RCA_INPUTS_DIR / "unified_event_inputs.csv"
OUTPUT_DIR = PIPELINE_ROOT / "outputs" / "pyrca"

IDENTITY_COLUMNS = {"node_id", "t_window"}
ROOT_CAUSE_METRICS = [
    "cpi",
    "ipc",
    "mpki",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "socket_latency_skew",
    "socket_bw_skew",
    "freq_ratio",
]
ROOT_CAUSE_METRIC_SET = set(ROOT_CAUSE_METRICS)
ROOT_DIRECTIONS = {
    "cpi": 1.0,
    "ipc": -1.0,
    "mpki": 1.0,
    "mem_bw_total_mibs": 1.0,
    "mem_latency_avg_ns": 1.0,
    "socket_latency_skew": 1.0,
    "socket_bw_skew": 1.0,
    "freq_ratio": -1.0,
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
LABEL_OR_AUDIT_COLUMNS = {
    "dataset_version",
    "t_window_end",
    "machine_model",
    "cpu_model",
    "is_anomaly",
    "root_type",
    "root_metric",
    "event_id",
    "label_confidence_v2",
    "label_quality",
    "audit_reason",
    "train_weight",
    "event_core_weight",
    "boundary_weight",
    "suggested_root_metric_top1",
    "suggested_root_metric_top3",
    "suggested_root_type_top1",
    "root_symptom_margin",
    "root_metric_rank",
    "is_boundary_window",
    "is_event_core_window",
    "near_event_window",
    "correction_candidate",
    "split",
}


class ConcatFile(io.RawIOBase):
    def __init__(self, paths):
        self.paths = list(paths)
        self.index = 0
        self.current = None

    def readable(self):
        return True

    def _open_next(self):
        if self.current is not None:
            self.current.close()
            self.current = None
        if self.index >= len(self.paths):
            return False
        self.current = open(self.paths[self.index], "rb")
        self.index += 1
        return True

    def readinto(self, b):
        view = memoryview(b)
        total = 0
        while total < len(b):
            if self.current is None and not self._open_next():
                break
            n = self.current.readinto(view[total:])
            if n is None:
                n = 0
            if n == 0:
                self.current.close()
                self.current = None
                continue
            total += n
            break
        return total

    def close(self):
        if self.current is not None:
            self.current.close()
            self.current = None
        super().close()


def _split_metrics(value):
    if value is None or pd.isna(value):
        return []
    seen = set()
    out = []
    for item in str(value).split("|"):
        metric = item.strip()
        if not metric or metric in seen:
            continue
        seen.add(metric)
        out.append(metric)
    return out


def _canonical_metric(metric):
    metric = str(metric).strip()
    return METRIC_ALIASES.get(metric, metric)


def _unique_in_order(values):
    seen = set()
    out = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def _parse_score_json(value):
    if value is None or pd.isna(value) or str(value).strip() == "":
        return {}
    try:
        raw = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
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


def _upstream_candidates(value, available_features):
    candidates = []
    for metric in _split_metrics(value):
        canonical = _canonical_metric(metric)
        if canonical in available_features:
            candidates.append(canonical)
        elif metric in available_features:
            candidates.append(metric)
    return _unique_in_order(candidates)


def _metrics_header():
    if not METRICS_PARTS:
        raise FileNotFoundError("No AMTrace metrics parts found.")
    with gzip.open(METRICS_PARTS[0], "rt", encoding="utf-8") as f:
        return f.readline().strip().split(",")


def _available_feature_columns(header):
    return [c for c in header if c not in IDENTITY_COLUMNS and c not in LABEL_OR_AUDIT_COLUMNS]


def _resolve_amtrace_output(args) -> Path:
    data_root = Path(args.data_root) if args.data_root is not None else get_dataset_spec(args.dataset).dataset_dir
    return data_root / "output"


def _set_amtrace_paths(args) -> None:
    global AMTRACE_OUTPUT, METRICS_PARTS, GRAPH_EDGES_PATH
    AMTRACE_OUTPUT = _resolve_amtrace_output(args)
    single_metrics = AMTRACE_OUTPUT / "amtrace_kernel_metrics_1min_audited.csv.gz"
    METRICS_PARTS = [single_metrics] if single_metrics.exists() else sorted(
        AMTRACE_OUTPUT.glob("amtrace_kernel_metrics_1min_audited.csv.gz.part-*")
    )
    GRAPH_EDGES_PATH = AMTRACE_OUTPUT / "amtrace_metric_graph_edges_audited.csv"


def _select_events(args):
    data = pd.read_csv(DEFAULT_INPUT if args.input_file is None else args.input_file, dtype={"event_id": "string", "node_id": "string"})
    if args.model:
        data = data[data["model_name"].astype(str) == args.model].copy()
    if args.split:
        data = data[data["split"].astype(str) == args.split].copy()
    data["event_score"] = pd.to_numeric(data["event_score"], errors="coerce")
    data["start_time"] = pd.to_numeric(data["start_time"], errors="coerce")
    data["end_time"] = pd.to_numeric(data["end_time"], errors="coerce")
    data = data.dropna(subset=["event_id", "node_id", "start_time", "end_time"])
    data = data.sort_values(["event_score", "event_id"], ascending=[False, True]).reset_index(drop=True)
    if args.event_limit is not None and args.event_limit > 0:
        data = data.head(args.event_limit).copy()
    return data


def _read_graph_edges(event_ids):
    if not GRAPH_EDGES_PATH.exists() or not event_ids:
        return pd.DataFrame(columns=["event_id", "src_metric", "dst_metric", "edge_confidence_v2"])
    usecols = ["event_id", "src_metric", "dst_metric", "edge_confidence_v2"]
    edges = pd.read_csv(GRAPH_EDGES_PATH, usecols=usecols, dtype={"event_id": "string"})
    return edges[edges["event_id"].isin(set(event_ids))].copy()


def _read_metrics_subset(events, feature_columns, normal_before_seconds, chunksize):
    if events.empty or not feature_columns:
        return pd.DataFrame(columns=["node_id", "t_window", *feature_columns])
    node_ids = set(events["node_id"].astype(str))
    min_t = int(events["start_time"].min() - normal_before_seconds)
    max_t = int(events["end_time"].max())
    usecols = ["node_id", "t_window", *feature_columns]

    frames = []
    raw = ConcatFile(METRICS_PARTS)
    with gzip.GzipFile(fileobj=io.BufferedReader(raw), mode="rb") as gz:
        for chunk in pd.read_csv(gz, usecols=usecols, chunksize=chunksize):
            chunk["node_id"] = chunk["node_id"].astype(str)
            chunk["t_window"] = pd.to_numeric(chunk["t_window"], errors="coerce")
            chunk = chunk[chunk["node_id"].isin(node_ids) & chunk["t_window"].between(min_t, max_t)].copy()
            if not chunk.empty:
                frames.append(chunk)
    if not frames:
        return pd.DataFrame(columns=usecols)
    return pd.concat(frames, axis=0, ignore_index=True)


def _robust_deviation_scores(normal, abnormal, metrics, directional=False):
    scores = {}
    for metric in metrics:
        if metric not in normal.columns or metric not in abnormal.columns:
            continue
        normal_series = pd.to_numeric(normal[metric], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        abnormal_series = pd.to_numeric(abnormal[metric], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        if len(normal_series) < 2 or len(abnormal_series) < 1:
            continue
        normal_median = float(normal_series.median())
        abnormal_median = float(abnormal_series.median())
        mad = float((normal_series - normal_median).abs().median())
        scale = 1.4826 * mad
        if not np.isfinite(scale) or scale < 1e-9:
            scale = float(normal_series.std(ddof=0))
        if not np.isfinite(scale) or scale < 1e-9:
            scale = max(abs(normal_median), 1.0)
        delta = float((abnormal_median - normal_median) / scale)
        if directional:
            direction = ROOT_DIRECTIONS.get(_canonical_metric(metric))
            score = abs(delta) if direction is None else max(0.0, direction * delta)
        else:
            score = abs(delta)
        scores[metric] = float(score)
    return scores


def _onset_scores(normal, abnormal, metrics, z_threshold):
    scores = {}
    for metric in metrics:
        if metric not in normal.columns or metric not in abnormal.columns:
            continue
        normal_series = pd.to_numeric(normal[metric], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        abnormal_frame = abnormal[["t_window", metric]].copy() if "t_window" in abnormal.columns else abnormal[[metric]].copy()
        abnormal_frame[metric] = pd.to_numeric(abnormal_frame[metric], errors="coerce").replace([np.inf, -np.inf], np.nan)
        abnormal_frame = abnormal_frame.dropna(subset=[metric])
        if "t_window" in abnormal_frame.columns:
            abnormal_frame = abnormal_frame.sort_values("t_window")
        if len(normal_series) < 2 or len(abnormal_frame) < 1:
            continue
        normal_median = float(normal_series.median())
        mad = float((normal_series - normal_median).abs().median())
        scale = 1.4826 * mad
        if not np.isfinite(scale) or scale < 1e-9:
            scale = float(normal_series.std(ddof=0))
        if not np.isfinite(scale) or scale < 1e-9:
            scale = max(abs(normal_median), 1.0)
        values = abnormal_frame[metric].to_numpy(dtype=float)
        z = (values - normal_median) / scale
        direction = ROOT_DIRECTIONS.get(_canonical_metric(metric))
        support = np.abs(z) if direction is None else direction * z
        active = np.flatnonzero(support >= float(z_threshold))
        if len(active) == 0:
            scores[metric] = 0.0
            continue
        first = int(active[0])
        n = max(len(support), 1)
        early_score = 1.0 - (first / n)
        strength_score = min(float(np.nanmax(support[active])) / max(float(z_threshold), 1e-12), 2.0) / 2.0
        scores[metric] = float(0.7 * early_score + 0.3 * strength_score)
    return scores


def _event_signals(normal, abnormal, metrics, z_threshold, *, reference=False):
    """Compute location and scale once for all three signal families."""
    def original():
        return (
            _robust_deviation_scores(normal, abnormal, metrics),
            _robust_deviation_scores(normal, abnormal, metrics, directional=True),
            _onset_scores(normal, abnormal, metrics, z_threshold),
        )

    if reference or not metrics or len(normal) < 2 or abnormal.empty:
        return original()
    if any(m not in normal or m not in abnormal for m in metrics):
        return original()
    if "t_window" in abnormal:
        times = ordered_times(abnormal)
        if times is None or (times[1:] == times[:-1]).any():
            # pandas sort_values may permute samples with the same timestamp.
            return original()
    x, y = finite_matrix(normal[metrics]), finite_matrix(abnormal[metrics])
    if x is None or y is None:
        return original()

    centre = np.median(x, axis=0)
    shifted = np.median(y, axis=0)
    scales = 1.4826 * np.median(np.abs(x - centre), axis=0)
    plain, directional, onset = {}, {}, {}
    for i, metric in enumerate(metrics):
        med = float(centre[i])
        scale = float(scales[i])
        if not np.isfinite(scale) or scale < 1e-9:
            scale = float(normal[metric].std(ddof=0))
        if not np.isfinite(scale) or scale < 1e-9:
            scale = max(abs(med), 1.0)
        delta = (float(shifted[i]) - med) / scale
        direction = ROOT_DIRECTIONS.get(_canonical_metric(metric))
        plain[metric] = abs(delta)
        directional[metric] = abs(delta) if direction is None else max(0.0, direction * delta)

        z = (y[:, i].astype(float, copy=False) - med) / scale
        support = np.abs(z) if direction is None else direction * z
        active = np.flatnonzero(support >= float(z_threshold))
        if not len(active):
            onset[metric] = 0.0
            continue
        early = 1.0 - int(active[0]) / len(support)
        strength = min(float(np.nanmax(support[active])) / max(float(z_threshold), 1e-12), 2.0) / 2.0
        onset[metric] = float(0.7 * early + 0.3 * strength)
    return plain, directional, onset



def _normalize_score_map(scores, metrics):
    values = {}
    for metric in metrics:
        value = float(scores.get(metric, 0.0))
        values[metric] = value if np.isfinite(value) else 0.0
    if not values:
        return {}
    lo = min(values.values())
    hi = max(values.values())
    if hi - lo < 1e-12:
        return {metric: 0.0 for metric in values}
    return {metric: (value - lo) / (hi - lo) for metric, value in values.items()}


def _sort_metrics_by_score(metrics, scores, fallback_order):
    fallback_rank = {metric: idx for idx, metric in enumerate(fallback_order)}
    return sorted(
        metrics,
        key=lambda metric: (
            -float(scores.get(metric, float("-inf"))),
            fallback_rank.get(metric, len(fallback_rank)),
            metric,
        ),
    )


def _rerank_top_metrics(
    features,
    raw_top_metrics,
    raw_scores,
    deviation_scores,
    directional_deviation_scores,
    onset_scores,
    hgb_candidate_scores,
    args,
):
    features = _unique_in_order(features)
    raw_top_metrics = _unique_in_order(raw_top_metrics)
    if args.rerank_policy == "none" or not features:
        return raw_top_metrics[: args.top_k], {metric: float(raw_scores.get(metric, 0.0)) for metric in raw_top_metrics[: args.top_k]}

    raw_norm = _normalize_score_map(raw_scores, features)
    deviation_norm = _normalize_score_map(deviation_scores, features)
    directional_norm = _normalize_score_map(directional_deviation_scores, features)
    onset_norm = _normalize_score_map(onset_scores, features)
    hgb_norm = _normalize_score_map(hgb_candidate_scores, features)
    if args.rerank_policy == "deviation":
        final_scores = {metric: float(deviation_scores.get(metric, 0.0)) for metric in features}
    elif args.rerank_policy == "directional_deviation":
        final_scores = {metric: float(directional_deviation_scores.get(metric, 0.0)) for metric in features}
    elif args.rerank_policy == "hgb_blend":
        final_scores = {
            metric: args.rerank_alpha * raw_norm.get(metric, 0.0)
            + (1.0 - args.rerank_alpha) * hgb_norm.get(metric, 0.0)
            for metric in features
        }
    elif args.rerank_policy == "multi_signal":
        weight_sum = max(
            1e-12,
            float(args.raw_weight)
            + float(args.deviation_weight)
            + float(args.directional_weight)
            + float(args.onset_weight)
            + float(args.hgb_weight),
        )
        final_scores = {
            metric: (float(args.raw_weight) / weight_sum) * raw_norm.get(metric, 0.0)
            + (float(args.deviation_weight) / weight_sum) * deviation_norm.get(metric, 0.0)
            + (float(args.directional_weight) / weight_sum) * directional_norm.get(metric, 0.0)
            + (float(args.onset_weight) / weight_sum) * onset_norm.get(metric, 0.0)
            + (float(args.hgb_weight) / weight_sum) * hgb_norm.get(metric, 0.0)
            for metric in features
        }
    else:
        final_scores = {
            metric: args.rerank_alpha * raw_norm.get(metric, 0.0)
            + (1.0 - args.rerank_alpha) * deviation_norm.get(metric, 0.0)
            for metric in features
        }
        if args.rerank_policy == "socket_latency_bias" and "socket_latency_skew" in final_scores:
            final_scores["socket_latency_skew"] += args.socket_latency_bias

    fallback_order = raw_top_metrics + [metric for metric in features if metric not in raw_top_metrics]
    top_metrics = _sort_metrics_by_score(features, final_scores, fallback_order)[: args.top_k]
    return top_metrics, {metric: float(final_scores.get(metric, 0.0)) for metric in top_metrics}


def _clean_feature_frames(normal_df, abnormal_df, *, reference=False):
    if not reference:
        frames = finite_frames(normal_df, abnormal_df)
        if frames is not None:
            return frames
    normal_df = normal_df.replace([np.inf, -np.inf], np.nan).apply(pd.to_numeric, errors="coerce")
    abnormal_df = abnormal_df.replace([np.inf, -np.inf], np.nan).apply(pd.to_numeric, errors="coerce")
    keep = []
    for col in normal_df.columns:
        if normal_df[col].notna().sum() < 2 or abnormal_df[col].notna().sum() < 1:
            continue
        if normal_df[col].nunique(dropna=True) <= 1 and abnormal_df[col].nunique(dropna=True) <= 1:
            continue
        keep.append(col)
    normal_df = normal_df[keep].copy()
    abnormal_df = abnormal_df[keep].copy()
    if keep:
        med = normal_df.median(numeric_only=True).fillna(0.0)
        normal_df = normal_df.fillna(med).fillna(0.0)
        abnormal_df = abnormal_df.fillna(med).fillna(0.0)
    return normal_df, abnormal_df


def _build_graph(features, event_edges, use_domain_graph):
    graph = pd.DataFrame(0, index=features, columns=features, dtype=int)
    if not use_domain_graph or event_edges.empty:
        return graph
    feature_set = set(features)
    for row in event_edges.itertuples(index=False):
        src = str(row.src_metric)
        dst = str(row.dst_metric)
        if src in feature_set and dst in feature_set and src != dst:
            graph.loc[src, dst] = 1
    return graph


def _rank_metrics_for_event(row, metrics_df, event_edges, available_features, args, *, times=None, reference=False):
    event_id = str(row.event_id)
    node_id = str(row.node_id)
    start_time = float(row.start_time)
    end_time = float(row.end_time)

    upstream_candidates = _upstream_candidates(row.predicted_top_metrics, available_features)
    hgb_candidate_scores = _parse_score_json(getattr(row, "root_candidate_scores_json", ""))
    if args.candidate_policy == "upstream":
        candidates = upstream_candidates[: args.candidate_limit]
    else:
        candidates = [m for m in upstream_candidates if m in ROOT_CAUSE_METRIC_SET]
        candidates = candidates[: args.candidate_limit]

    node_metrics = metrics_df
    if reference or times is None:
        node_metrics = metrics_df[metrics_df["node_id"].astype(str) == node_id].copy()
    normal, abnormal = select_windows(
        node_metrics, start_time, end_time, args.normal_before_seconds,
        args.min_normal_points, None if reference else times,
    )

    initial_true_root_in_candidates = _canonical_metric(row.root_metric) in candidates
    if len(normal) < args.min_normal_points:
        return {"status": "skipped", "skip_reason": "insufficient_normal_window", "top_metrics": [], "scores": {}, "features": candidates, "upstream_candidates": upstream_candidates, "candidate_metrics": candidates, "true_root_in_candidates": initial_true_root_in_candidates}
    if len(abnormal) < args.min_abnormal_points:
        return {"status": "skipped", "skip_reason": "insufficient_abnormal_window", "top_metrics": [], "scores": {}, "features": candidates, "upstream_candidates": upstream_candidates, "candidate_metrics": candidates, "true_root_in_candidates": initial_true_root_in_candidates}

    deviation_scores = {}
    directional_deviation_scores = {}
    onset_scores = {}
    if args.candidate_policy == "root_plus_deviation" or args.rerank_policy != "none":
        root_features = [m for m in ROOT_CAUSE_METRICS if m in available_features and m in metrics_df.columns]
        deviation_features = root_features if args.candidate_policy == "root_plus_deviation" else candidates
        deviation_scores, directional_deviation_scores, onset_scores = _event_signals(
            normal, abnormal, deviation_features, args.onset_z_threshold, reference=reference
        )

    if args.candidate_policy == "root_plus_deviation":
        for metric in sorted(root_features, key=lambda item: deviation_scores.get(item, -1.0), reverse=True):
            if metric not in candidates:
                candidates.append(metric)
            if len(candidates) >= args.candidate_limit:
                break

    candidates = [m for m in _unique_in_order(candidates) if m in metrics_df.columns][: args.candidate_limit]
    true_root_in_candidates = _canonical_metric(row.root_metric) in candidates
    if not candidates:
        return {
            "status": "skipped",
            "skip_reason": "no_candidate_metrics_available_in_amtrace_metrics",
            "top_metrics": [],
            "scores": {},
            "features": [],
            "upstream_candidates": upstream_candidates,
            "candidate_metrics": candidates,
            "true_root_in_candidates": true_root_in_candidates,
            "deviation_scores": deviation_scores,
            "directional_deviation_scores": directional_deviation_scores,
            "onset_scores": onset_scores,
            "hgb_candidate_scores": hgb_candidate_scores,
        }

    normal_df, abnormal_df = _clean_feature_frames(normal[candidates], abnormal[candidates], reference=reference)
    features = list(normal_df.columns)
    if len(features) < 1:
        return {
            "status": "skipped",
            "skip_reason": "no_valid_numeric_features_after_cleaning",
            "top_metrics": [],
            "scores": {},
            "features": candidates,
            "upstream_candidates": upstream_candidates,
            "candidate_metrics": candidates,
            "true_root_in_candidates": true_root_in_candidates,
            "deviation_scores": deviation_scores,
            "directional_deviation_scores": directional_deviation_scores,
            "onset_scores": onset_scores,
            "hgb_candidate_scores": hgb_candidate_scores,
        }

    graph = _build_graph(features, event_edges[event_edges["event_id"].astype(str) == event_id], args.use_domain_graph)
    try:
        raw_result_top_k = max(args.top_k, len(features))
        model = HT(HTConfig(graph=graph, root_cause_top_k=raw_result_top_k))
        model.train(normal_df)
        results = model.find_root_causes(abnormal_df, anomalous_metrics=None, adjustment=args.adjustment).to_list()
        raw_top_metrics = [str(item["root_cause"]) for item in results[:raw_result_top_k]]
        raw_scores = {str(item["root_cause"]): float(item["score"]) for item in results[:raw_result_top_k]}
        top_metrics, scores = _rerank_top_metrics(
            features,
            raw_top_metrics,
            raw_scores,
            deviation_scores,
            directional_deviation_scores,
            onset_scores,
            hgb_candidate_scores,
            args,
        )
        return {
            "status": "ok",
            "skip_reason": "",
            "top_metrics": top_metrics,
            "scores": scores,
            "raw_top_metrics": raw_top_metrics,
            "raw_scores": raw_scores,
            "features": features,
            "upstream_candidates": upstream_candidates,
            "candidate_metrics": candidates,
            "true_root_in_candidates": true_root_in_candidates,
            "deviation_scores": deviation_scores,
            "directional_deviation_scores": directional_deviation_scores,
            "onset_scores": onset_scores,
            "hgb_candidate_scores": hgb_candidate_scores,
            "normal_points": int(len(normal_df)),
            "abnormal_points": int(len(abnormal_df)),
            "domain_edges_used": int(graph.values.sum()),
        }
    except Exception as exc:
        return {
            "status": "failed",
            "skip_reason": str(exc),
            "traceback": traceback.format_exc(limit=5),
            "top_metrics": [],
            "scores": {},
            "raw_top_metrics": [],
            "raw_scores": {},
            "features": features,
            "upstream_candidates": upstream_candidates,
            "candidate_metrics": candidates,
            "true_root_in_candidates": true_root_in_candidates,
            "deviation_scores": deviation_scores,
            "directional_deviation_scores": directional_deviation_scores,
            "onset_scores": onset_scores,
            "hgb_candidate_scores": hgb_candidate_scores,
        }


def _rank_of_true(root_metric, top_metrics):
    root = _canonical_metric(root_metric)
    for idx, metric in enumerate(top_metrics, start=1):
        if _canonical_metric(metric) == root:
            return idx
    return None


def _rank_metrics_summary(rows):
    ranks = [_rank_of_true(r["root_metric"], _split_metrics(r["pyrca_top_metrics"])) for r in rows]
    out = {}
    for k in (1, 3, 5):
        vals = [1.0 if rank is not None and rank <= k else 0.0 for rank in ranks]
        out[f"RootMetric Hit@{k}"] = float(np.mean(vals)) if vals else None
    rr = [1.0 / rank if rank is not None else 0.0 for rank in ranks]
    ndcg5 = [1.0 / math.log2(rank + 1) if rank is not None and rank <= 5 else 0.0 for rank in ranks]
    out["MRR"] = float(np.mean(rr)) if rr else None
    out["NDCG@5"] = float(np.mean(ndcg5)) if ndcg5 else None
    return out


def _metrics(rows):
    ok_rows = [r for r in rows if r["status"] == "ok"]
    out = {
        "events_total": len(rows),
        "events_ok": len(ok_rows),
        "events_skipped_or_failed": len(rows) - len(ok_rows),
    }
    out.update(_rank_metrics_summary(ok_rows))
    coverage_values = [bool(r.get("true_root_in_candidates")) for r in rows]
    out["true_root_in_candidate_rate"] = float(np.mean(coverage_values)) if coverage_values else None
    out["avg_candidate_count"] = float(np.mean([r.get("candidate_count", 0) for r in rows])) if rows else None
    out["avg_feature_count"] = float(np.mean([r.get("feature_count", 0) for r in rows])) if rows else None
    out["skip_reason_counts"] = dict(Counter(r.get("skip_reason", "") for r in rows if r["status"] != "ok"))

    per_root_type = {}
    for root_type in sorted({str(r["root_type"]) for r in ok_rows}):
        group = [r for r in ok_rows if str(r["root_type"]) == root_type]
        stats = {"events_ok": len(group)}
        stats.update(_rank_metrics_summary(group))
        per_root_type[root_type] = stats
    out["per_root_type"] = per_root_type
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="amtrace-v2-complex")
    parser.add_argument("--data-root", type=Path, default=None)
    parser.add_argument("--input-file", type=Path, default=None)
    parser.add_argument("--model", choices=["hgb", "tspulse", "moment"], default="hgb")
    parser.add_argument("--split", default="test")
    parser.add_argument("--event-limit", type=int, default=20, help="0 means all selected events.")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-limit", type=int, default=5)
    parser.add_argument("--candidate-policy", choices=["upstream", "root_only", "root_plus_deviation"], default="root_plus_deviation")
    parser.add_argument(
        "--rerank-policy",
        choices=["none", "deviation", "directional_deviation", "blend", "hgb_blend", "multi_signal", "socket_latency_bias"],
        default="blend",
    )
    parser.add_argument("--rerank-alpha", type=float, default=0.25, help="PyRCA raw-score weight for blend-style reranking")
    parser.add_argument("--raw-weight", type=float, default=0.25, help="multi_signal weight for PyRCA raw score")
    parser.add_argument("--deviation-weight", type=float, default=0.35, help="multi_signal weight for absolute robust deviation")
    parser.add_argument("--directional-weight", type=float, default=0.20, help="multi_signal weight for direction-aware robust deviation")
    parser.add_argument("--onset-weight", type=float, default=0.0, help="multi_signal weight for early directional onset score")
    parser.add_argument("--hgb-weight", type=float, default=0.20, help="multi_signal weight for FirstModule root-candidate score")
    parser.add_argument("--onset-z-threshold", type=float, default=2.5, help="Directional z threshold used to score metric onset timing")
    parser.add_argument("--socket-latency-bias", type=float, default=0.0, help="Optional additive bias for socket_latency_skew in socket_latency_bias reranking")
    parser.add_argument("--normal-before-seconds", type=int, default=3600)
    parser.add_argument("--min-normal-points", type=int, default=10)
    parser.add_argument("--min-abnormal-points", type=int, default=1)
    parser.add_argument("--chunksize", type=int, default=200_000)
    parser.add_argument("--use-domain-graph", action="store_true")
    parser.add_argument("--adjustment", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    _set_amtrace_paths(args)

    started = time.perf_counter()
    output_dir = OUTPUT_DIR if args.output_dir is None else args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    selected = _select_events(args)
    header = _metrics_header()
    available_features = set(_available_feature_columns(header))
    upstream_selected_candidates = {
        candidate
        for value in selected["predicted_top_metrics"]
        for candidate in _upstream_candidates(value, available_features)
    }
    if args.candidate_policy == "upstream":
        selected_candidates = sorted(upstream_selected_candidates)
    elif args.candidate_policy == "root_only":
        selected_candidates = sorted(upstream_selected_candidates & ROOT_CAUSE_METRIC_SET)
    else:
        selected_candidates = sorted((upstream_selected_candidates & ROOT_CAUSE_METRIC_SET) | (ROOT_CAUSE_METRIC_SET & available_features))
    metrics_df = _read_metrics_subset(selected, selected_candidates, args.normal_before_seconds, args.chunksize)
    graph_edges = _read_graph_edges(selected["event_id"].astype(str).tolist()) if args.use_domain_graph else pd.DataFrame(columns=["event_id", "src_metric", "dst_metric", "edge_confidence_v2"])

    # Keep row order and the same per-event filters, but avoid scanning the full split
    # once per candidate. The no-data case is handled by the existing skip logic.
    by_node = {str(node): group for node, group in metrics_df.groupby("node_id", sort=False)}
    time_index = {node: ordered_times(group) for node, group in by_node.items()}
    empty = metrics_df.iloc[:0]
    rows = []
    for event in selected.itertuples(index=False):
        subset = by_node.get(str(event.node_id), empty)
        result = _rank_metrics_for_event(
            event, subset, graph_edges, available_features, args, times=time_index.get(str(event.node_id))
        )
        top_metrics = result["top_metrics"]
        rank = _rank_of_true(event.root_metric, top_metrics)
        rows.append(
            {
                "event_id": event.event_id,
                "node_id": event.node_id,
                "split": event.split,
                "model_name": event.model_name,
                "start_time": event.start_time,
                "end_time": event.end_time,
                "root_type": event.root_type,
                "root_metric": event.root_metric,
                "event_score": event.event_score,
                "predicted_top_metrics": event.predicted_top_metrics,
                "predicted_symptom_top_metrics": getattr(event, "predicted_symptom_top_metrics", ""),
                "root_candidate_scores_json": getattr(event, "root_candidate_scores_json", ""),
                "suggested_root_metric_top3": event.suggested_root_metric_top3,
                "matched_event_id": getattr(event, "matched_event_id", ""),
                "match_overlap_seconds": getattr(event, "match_overlap_seconds", ""),
                "match_iou": getattr(event, "match_iou", ""),
                "match_overlap_over_event": getattr(event, "match_overlap_over_event", ""),
                "match_overlap_over_segment": getattr(event, "match_overlap_over_segment", ""),
                "no_oracle_window": getattr(event, "no_oracle_window", ""),
                "pyrca_top_metrics": "|".join(top_metrics),
                "pyrca_scores_json": json.dumps(result["scores"], ensure_ascii=False),
                "pyrca_raw_top_metrics": "|".join(result.get("raw_top_metrics", [])),
                "pyrca_raw_scores_json": json.dumps(result.get("raw_scores", {}), ensure_ascii=False),
                "candidate_policy": args.candidate_policy,
                "rerank_policy": args.rerank_policy,
                "upstream_candidate_metrics": "|".join(result.get("upstream_candidates", [])),
                "candidate_metrics": "|".join(result.get("candidate_metrics", [])),
                "candidate_count": len(result.get("candidate_metrics", [])),
                "true_root_in_candidates": bool(result.get("true_root_in_candidates", False)),
                "deviation_scores_json": json.dumps(result.get("deviation_scores", {}), ensure_ascii=False),
                "directional_deviation_scores_json": json.dumps(result.get("directional_deviation_scores", {}), ensure_ascii=False),
                "onset_scores_json": json.dumps(result.get("onset_scores", {}), ensure_ascii=False),
                "hgb_root_candidate_scores_json": json.dumps(result.get("hgb_candidate_scores", {}), ensure_ascii=False),
                "rank_of_root_metric": rank if rank is not None else "",
                "hit_at_1": 1 if rank == 1 else 0,
                "hit_at_3": 1 if rank is not None and rank <= 3 else 0,
                "hit_at_5": 1 if rank is not None and rank <= 5 else 0,
                "mrr": (1.0 / rank) if rank is not None else 0.0,
                "ndcg_at_5": (1.0 / math.log2(rank + 1)) if rank is not None and rank <= 5 else 0.0,
                "status": result["status"],
                "skip_reason": result.get("skip_reason", ""),
                "normal_points": result.get("normal_points", ""),
                "abnormal_points": result.get("abnormal_points", ""),
                "feature_count": len(result.get("features", [])),
                "features_used": "|".join(result.get("features", [])),
                "domain_edges_used": result.get("domain_edges_used", 0),
            }
        )

    output_df = pd.DataFrame(rows)
    output_df.to_csv(output_dir / "pyrca_root_metric_topk.csv", index=False)
    summary = _metrics(rows)
    summary.update(
        {
            "model": args.model,
            "split": args.split,
            "event_limit": args.event_limit,
            "top_k": args.top_k,
            "candidate_limit": args.candidate_limit,
            "candidate_policy": args.candidate_policy,
            "rerank_policy": args.rerank_policy,
            "rerank_alpha": args.rerank_alpha,
            "multi_signal_weights": {
                "raw": args.raw_weight,
                "deviation": args.deviation_weight,
                "directional": args.directional_weight,
                "onset": args.onset_weight,
                "hgb": args.hgb_weight,
            },
            "onset_z_threshold": args.onset_z_threshold,
            "socket_latency_bias": args.socket_latency_bias,
            "use_domain_graph": args.use_domain_graph,
            "adjustment": args.adjustment,
            "runtime_seconds": time.perf_counter() - started,
        }
    )
    with (output_dir / "pyrca_metrics_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    args_for_metadata = vars(args).copy()
    args_for_metadata["input_file"] = str(DEFAULT_INPUT if args.input_file is None else args.input_file)
    args_for_metadata["output_dir"] = str(output_dir)
    metadata = {
        "task": "PyRCA first-pass root metric ranking on AMTrace v2 events",
        "args": args_for_metadata,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "pyrca_source": str(PYRCA_SRC) if PYRCA_SRC.exists() else str(Path(pyrca.__file__).resolve()),
        },
        "inputs": {
            "rca_inputs": str(DEFAULT_INPUT if args.input_file is None else args.input_file),
            "metrics_parts": [str(p) for p in METRICS_PARTS],
            "graph_edges": str(GRAPH_EDGES_PATH),
        },
        "outputs": {
            "topk": str(output_dir / "pyrca_root_metric_topk.csv"),
            "summary": str(output_dir / "pyrca_metrics_summary.json"),
            "metadata": str(output_dir / "metadata.json"),
        },
        "selected_events": int(len(selected)),
        "metrics_subset_rows": int(len(metrics_df)),
        "candidate_metric_columns": selected_candidates,
        "root_cause_metric_columns": [m for m in ROOT_CAUSE_METRICS if m in available_features],
        "label_leakage_guard": {
            "excluded_columns": sorted(LABEL_OR_AUDIT_COLUMNS),
            "note": "Only candidate metric columns are loaded as numeric features. Labels/audit columns are retained only in event-level output for evaluation.",
            "onset_note": "onset_scores_json is computed from predicted/evaluated event windows and train-normalized robust deviations; labels are not used.",
        },
    }
    with (output_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
