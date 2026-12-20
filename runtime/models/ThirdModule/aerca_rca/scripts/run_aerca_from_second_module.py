# -*- coding: utf-8 -*-
import argparse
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


MODULE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
MODELS_ROOT = REPO_ROOT / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.windows import finite_frames, ordered_times, select_windows  # noqa: E402

SECOND_MODULE_ROOT = REPO_ROOT / "models" / "SecondModule" / "pyrca_rca"

RCA_INPUTS_DIR = SECOND_MODULE_ROOT / "outputs" / "inputs" / "event_oracle_round2"
PYRCA_OUTPUT_DIR = SECOND_MODULE_ROOT / "outputs" / "final_event_oracle_round2"
DEFAULT_OUTPUT_DIR = MODULE_ROOT / "outputs" / "final_round2_val_selected"

DEFAULT_UNIFIED_INPUT = RCA_INPUTS_DIR / "unified_event_inputs.csv"
DEFAULT_PYRCA_TOPK = PYRCA_OUTPUT_DIR / "pyrca_root_metric_topk.csv"
DEFAULT_PYRCA_SUMMARY = PYRCA_OUTPUT_DIR / "pyrca_metrics_summary.json"
DEFAULT_EVAL_SPLITS = MODULE_ROOT / "outputs" / "eval_splits" / "aerca_eval_splits.csv"
DEFAULT_POLICY_SELECTION = MODULE_ROOT / "outputs" / "final_round2_val_selected" / "selected_config.json"

IDENTITY_COLUMNS = {"node_id", "t_window"}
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


def _amtrace_output_dir():
    dataset_root = REPO_ROOT / "OS-dataset"
    preferred = dataset_root / "AMTrace-v2 Complex" / "output"
    if preferred.exists():
        return preferred
    legacy = dataset_root / "AMTrace-v2 Complex" / "output"
    if legacy.exists():
        return legacy
    candidates = sorted(p / "output" for p in dataset_root.iterdir() if p.is_dir() and p.name.startswith("v_2"))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Cannot locate AMTrace v2 output directory under {dataset_root}")


AMTRACE_OUTPUT = _amtrace_output_dir()
EVENTS_PATH = AMTRACE_OUTPUT / "amtrace_kernel_events_audited.csv"
METRICS_FILE = AMTRACE_OUTPUT / "amtrace_kernel_metrics_1min_audited.csv.gz"
METRICS_PARTS = [METRICS_FILE] if METRICS_FILE.exists() else sorted(
    AMTRACE_OUTPUT.glob("amtrace_kernel_metrics_1min_audited.csv.gz.part-*")
)


def _split_metrics(value):
    if value is None or pd.isna(value):
        return []
    seen = set()
    metrics = []
    for item in str(value).split("|"):
        metric = item.strip()
        if not metric or metric in seen:
            continue
        seen.add(metric)
        metrics.append(metric)
    return metrics


def _parse_scores_json(value):
    if value is None or pd.isna(value) or str(value).strip() == "":
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return {str(k): float(v) for k, v in data.items() if _is_number(v)}


def _pyrca_top1_margin(row):
    top_metrics = _split_metrics(getattr(row, "pyrca_top_metrics", ""))
    if not top_metrics:
        return "", 0.0
    scores = _parse_scores_json(getattr(row, "pyrca_scores_json", ""))
    top1 = top_metrics[0]
    first = scores.get(top1, 0.0)
    second = scores.get(top_metrics[1], 0.0) if len(top_metrics) > 1 else 0.0
    return top1, float(first - second)


def _is_number(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _metrics_header():
    if not METRICS_PARTS:
        raise FileNotFoundError(f"No AMTrace metrics parts found in {AMTRACE_OUTPUT}")
    with gzip.open(METRICS_PARTS[0], "rt", encoding="utf-8") as f:
        return f.readline().strip().split(",")


def _available_feature_columns(header):
    return [c for c in header if c not in IDENTITY_COLUMNS and c not in LABEL_OR_AUDIT_COLUMNS]


def _load_selected_events(args):
    pyrca = pd.read_csv(
        args.pyrca_topk,
        dtype={"event_id": "string", "node_id": "string", "split": "string", "model_name": "string"},
    )
    unified = pd.read_csv(
        args.unified_input,
        dtype={"event_id": "string", "node_id": "string", "split": "string", "model_name": "string"},
    )

    for frame in (pyrca, unified):
        frame["event_id"] = frame["event_id"].astype("string")
        frame["model_name"] = frame["model_name"].astype("string").str.lower()
        frame["split"] = frame["split"].astype("string")

    pyrca = pyrca[pyrca["model_name"] == args.model_name.lower()].copy()
    unified = unified[unified["model_name"] == args.model_name.lower()].copy()
    if args.split:
        pyrca = pyrca[pyrca["split"].astype(str) == args.split].copy()
        unified = unified[unified["split"].astype(str) == args.split].copy()

    keep_unified = [
        "event_id",
        "predicted_top_metrics",
        "suggested_root_metric_top3",
        "label_confidence_v2",
        "label_quality",
    ]
    keep_unified = [c for c in keep_unified if c in unified.columns]
    selected = pyrca.merge(unified[keep_unified], on="event_id", how="left", suffixes=("", "_unified"))
    if args.eval_split_filter:
        if args.eval_splits is None or not args.eval_splits.exists():
            raise FileNotFoundError(f"Eval split file not found: {args.eval_splits}")
        splits = pd.read_csv(args.eval_splits, dtype={"event_id": "string", "eval_split": "string"})
        selected = selected.merge(splits[["event_id", "eval_split"]], on="event_id", how="left")
        selected = selected[selected["eval_split"].astype(str) == args.eval_split_filter].copy()
    else:
        selected["eval_split"] = ""

    selected["event_score"] = pd.to_numeric(selected.get("event_score"), errors="coerce")
    selected["start_time"] = pd.to_numeric(selected.get("start_time"), errors="coerce")
    selected["end_time"] = pd.to_numeric(selected.get("end_time"), errors="coerce")
    selected = selected.dropna(subset=["event_id", "node_id", "start_time", "end_time"])
    selected = selected.sort_values(["event_score", "event_id"], ascending=[False, True]).reset_index(drop=True)
    if args.event_limit is not None and args.event_limit > 0:
        selected = selected.head(args.event_limit).copy()
    return selected


def _read_events_for_selected(event_ids):
    if not EVENTS_PATH.exists() or not event_ids:
        return pd.DataFrame()
    usecols = [
        "event_id",
        "node_id",
        "split",
        "start_t_window",
        "end_t_window",
        "root_type",
        "root_metric",
        "label_confidence_v2",
        "label_quality",
    ]
    events = pd.read_csv(EVENTS_PATH, usecols=usecols, dtype={"event_id": "string", "node_id": "string"})
    return events[events["event_id"].astype(str).isin(set(event_ids))].copy()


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


def _build_node_metric_index(metrics_df):
    if metrics_df.empty:
        return {}
    indexed = {}
    node_series = metrics_df["node_id"].astype(str)
    for node_id, group in metrics_df.groupby(node_series, sort=False):
        indexed[str(node_id)] = group.sort_values("t_window").reset_index(drop=True)
    return indexed


def _candidate_metrics(row, available_features, args):
    if args.candidate_source == "pyrca":
        sources = [getattr(row, "pyrca_top_metrics", "")]
    elif args.candidate_source == "pyrca_candidate":
        sources = [getattr(row, "pyrca_top_metrics", ""), getattr(row, "candidate_metrics", "")]
    elif args.candidate_source == "pyrca_predicted":
        sources = [getattr(row, "pyrca_top_metrics", ""), getattr(row, "predicted_top_metrics", "")]
    elif args.candidate_source == "pyrca_upstream":
        sources = [getattr(row, "pyrca_top_metrics", ""), getattr(row, "upstream_candidate_metrics", "")]
    elif args.candidate_source == "expanded":
        sources = [
            getattr(row, "pyrca_top_metrics", ""),
            getattr(row, "candidate_metrics", ""),
            getattr(row, "predicted_top_metrics", ""),
            getattr(row, "upstream_candidate_metrics", ""),
        ]
    elif args.candidate_source == "expanded_with_suggested":
        sources = [
            getattr(row, "pyrca_top_metrics", ""),
            getattr(row, "candidate_metrics", ""),
            getattr(row, "predicted_top_metrics", ""),
            getattr(row, "upstream_candidate_metrics", ""),
            getattr(row, "suggested_root_metric_top3", ""),
        ]
    else:
        sources = [
            getattr(row, "pyrca_top_metrics", ""),
            getattr(row, "candidate_metrics", ""),
            getattr(row, "predicted_top_metrics", ""),
        ]

    seen = set()
    metrics = []
    for source in sources:
        for metric in _split_metrics(source):
            if metric not in available_features or metric in seen:
                continue
            seen.add(metric)
            metrics.append(metric)
            if len(metrics) >= args.candidate_limit:
                return metrics
    return metrics


def _clean_numeric(df):
    return df.replace([np.inf, -np.inf], np.nan).apply(pd.to_numeric, errors="coerce")


def _normal_scale(normal_df):
    median = normal_df.median(numeric_only=True).fillna(0.0)
    mad = (normal_df - median).abs().median(numeric_only=True) * 1.4826
    std = normal_df.std(numeric_only=True)
    scale = mad.where(mad > 1e-9, std).fillna(0.0)
    scale = scale.where(scale > 1e-9, 1.0)
    return median, scale


def _fill_with_normal_stats(normal_df, abnormal_df, *, reference=False):
    if not reference:
        frames = finite_frames(normal_df, abnormal_df)
        if frames is not None:
            return frames
    normal_df = _clean_numeric(normal_df)
    abnormal_df = _clean_numeric(abnormal_df)
    keep = []
    for col in normal_df.columns:
        if normal_df[col].notna().sum() < 2 or abnormal_df[col].notna().sum() < 1:
            continue
        if normal_df[col].nunique(dropna=True) <= 1 and abnormal_df[col].nunique(dropna=True) <= 1:
            continue
        keep.append(col)
    normal_df = normal_df[keep].copy()
    abnormal_df = abnormal_df[keep].copy()
    if not keep:
        return normal_df, abnormal_df
    med = normal_df.median(numeric_only=True).fillna(0.0)
    return normal_df.fillna(med).fillna(0.0), abnormal_df.fillna(med).fillna(0.0)


def _ridge_fit(x, y, alpha):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.ndim != 2 or y.ndim != 1 or len(y) == 0:
        return None
    design = np.column_stack([np.ones(len(x)), x])
    penalty = np.eye(design.shape[1]) * alpha
    penalty[0, 0] = 0.0
    try:
        return np.linalg.solve(design.T @ design + penalty, design.T @ y)
    except np.linalg.LinAlgError:
        return np.linalg.pinv(design.T @ design + penalty) @ design.T @ y


def _fit_lagged_models(normal_df, alpha):
    features = list(normal_df.columns)
    values = normal_df.to_numpy(dtype=float)
    p = len(features)
    intercepts = np.zeros(p, dtype=float)
    coefs = np.zeros((p, p), dtype=float)
    residual_mean = np.zeros(p, dtype=float)
    residual_std = np.ones(p, dtype=float)

    if values.shape[0] < 3:
        return intercepts, coefs, residual_mean, residual_std

    x_lag = values[:-1, :]
    for target_idx in range(p):
        y = values[1:, target_idx]
        beta = _ridge_fit(x_lag, y, alpha)
        if beta is None:
            continue
        intercepts[target_idx] = beta[0]
        coefs[target_idx, :] = beta[1:]
        pred = np.column_stack([np.ones(len(x_lag)), x_lag]) @ beta
        residual = y - pred
        residual_mean[target_idx] = float(np.median(residual))
        std = float(np.std(residual))
        residual_std[target_idx] = std if std > 1e-9 else 1.0
    return intercepts, coefs, residual_mean, residual_std


def _predict_residual_z(normal_tail, abnormal_df, intercepts, coefs, residual_mean, residual_std):
    if abnormal_df.empty:
        return np.zeros((0, len(abnormal_df.columns)))
    event_values = abnormal_df.to_numpy(dtype=float)
    prev = normal_tail.to_numpy(dtype=float).reshape(1, -1)
    sequence = np.vstack([prev, event_values])
    residuals = []
    for t in range(1, sequence.shape[0]):
        pred = intercepts + coefs @ sequence[t - 1]
        residuals.append(sequence[t] - pred)
    residuals = np.asarray(residuals, dtype=float)
    return np.abs((residuals - residual_mean) / residual_std)


def _normalize(values):
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return values
    vmin = np.nanmin(values)
    vmax = np.nanmax(values)
    if not math.isfinite(vmin) or not math.isfinite(vmax) or abs(vmax - vmin) < 1e-12:
        return np.ones_like(values) if vmax > 0 else np.zeros_like(values)
    return (values - vmin) / (vmax - vmin)


def _protected_top1_metrics(args):
    return set(_split_metrics(args.protect_pyrca_top1_metrics))


def _parse_top1_blend_overrides(value):
    overrides = {}
    for item in _split_metrics(value):
        if ":" not in item:
            continue
        metric, raw_blend = item.split(":", 1)
        metric = metric.strip()
        if not metric:
            continue
        try:
            blend = float(raw_blend)
        except ValueError:
            continue
        overrides[metric] = min(max(blend, 0.0), 1.0)
    return overrides


def _event_aerca_blend(row, args):
    top1, margin = _pyrca_top1_margin(row)
    overrides = _parse_top1_blend_overrides(args.top1_blend_overrides)
    return float(overrides.get(top1, args.aerca_blend)), top1, margin


def _guarded_rank_metrics(row, scores, ranked, pyrca_scores, args):
    by_metric = {item["metric_name"]: item for item in scores}
    pyrca_order = [metric for metric in _split_metrics(row.pyrca_top_metrics) if metric in by_metric]
    if args.preserve_pyrca_topn <= 0 or not pyrca_order:
        ranked_metrics = [item["metric_name"] for item in ranked[: args.top_k]]
        return ranked_metrics, {item["metric_name"]: item["final_root_score"] for item in ranked[: args.top_k]}, "aerca"

    protected_count = min(max(int(args.preserve_pyrca_topn), 1), args.top_k)
    protected = pyrca_order[:protected_count]
    protected_ranked = sorted(
        protected,
        key=lambda metric: (-float(by_metric[metric]["final_root_score"]), pyrca_order.index(metric)),
    )

    pyrca_top1 = pyrca_order[0]
    challenger = protected_ranked[0] if protected_ranked else pyrca_top1
    if challenger != pyrca_top1:
        advantage = float(by_metric[challenger]["final_root_score"]) - float(by_metric[pyrca_top1]["final_root_score"])
        if advantage < float(args.min_rerank_score_advantage):
            protected_ranked = [pyrca_top1] + [metric for metric in protected_ranked if metric != pyrca_top1]

    ordered = list(protected_ranked)
    ordered.extend(metric for metric in pyrca_order if metric not in ordered)
    ordered.extend(item["metric_name"] for item in ranked if item["metric_name"] not in ordered)
    ranked_metrics = ordered[: args.top_k]
    ranked_scores = {
        metric: float(by_metric[metric]["final_root_score"])
        if metric in by_metric
        else float(pyrca_scores.get(metric, 0.0))
        for metric in ranked_metrics
    }
    return ranked_metrics, ranked_scores, f"aerca_guarded_top{protected_count}"


def _rank_event(row, metrics_by_node, available_features, args, *, times=None, reference=False):
    event_id = str(row.event_id)
    node_id = str(row.node_id)
    start_time = float(row.start_time)
    end_time = float(row.end_time)
    candidates = _candidate_metrics(row, available_features, args)
    if not candidates:
        return {
            "status": "skipped",
            "reason": "no_pyrca_candidate_metrics_available_in_amtrace_metrics",
            "scores": [],
            "time_steps": [],
        }

    node_metrics = metrics_by_node.get(node_id)
    if node_metrics is None or node_metrics.empty:
        return {"status": "skipped", "reason": "no_metric_rows_for_node", "scores": [], "time_steps": []}
    normal, abnormal = select_windows(
        node_metrics, start_time, end_time, args.normal_before_seconds,
        args.min_normal_points, None if reference else times,
    )

    if len(normal) < args.min_normal_points:
        return {"status": "skipped", "reason": "insufficient_normal_window", "scores": [], "time_steps": []}
    if len(abnormal) < args.min_abnormal_points:
        return {"status": "skipped", "reason": "insufficient_abnormal_window", "scores": [], "time_steps": []}

    normal_df, abnormal_df = _fill_with_normal_stats(normal[candidates], abnormal[candidates], reference=reference)
    features = list(normal_df.columns)
    if not features:
        return {"status": "skipped", "reason": "no_valid_numeric_features_after_cleaning", "scores": [], "time_steps": []}

    median, scale = _normal_scale(normal_df)
    deviation_z = ((abnormal_df - median) / scale).abs().to_numpy(dtype=float)
    deviation_strength = np.nanmax(deviation_z, axis=0)

    intercepts, coefs, residual_mean, residual_std = _fit_lagged_models(normal_df, args.ridge_alpha)
    residual_z = _predict_residual_z(normal_df.iloc[-1], abnormal_df, intercepts, coefs, residual_mean, residual_std)
    residual_strength = np.nanmax(residual_z, axis=0) if residual_z.size else deviation_strength

    severity = np.maximum(deviation_strength, residual_strength)
    abs_coefs = np.abs(coefs)
    np.fill_diagonal(abs_coefs, 0.0)
    outgoing = abs_coefs.T @ _normalize(severity)
    incoming = abs_coefs @ _normalize(severity)
    upstream = outgoing / (outgoing + incoming + 1e-9)

    root_times = []
    early_scores = []
    timestamps = abnormal["t_window"].to_numpy(dtype=float)
    threshold = args.trigger_z
    for idx in range(len(features)):
        series_z = residual_z[:, idx] if residual_z.size else deviation_z[:, idx]
        triggered = np.where(series_z >= threshold)[0]
        if len(triggered) == 0:
            first = int(np.nanargmax(series_z)) if len(series_z) else 0
        else:
            first = int(triggered[0])
        root_time = float(timestamps[first]) if len(timestamps) else start_time
        root_times.append(root_time)
        denom = max(len(timestamps) - 1, 1)
        early_scores.append(1.0 - min(first, denom) / denom)

    pyrca_scores = _parse_scores_json(getattr(row, "pyrca_scores_json", ""))
    pyrca_prior = np.array([pyrca_scores.get(metric, 0.0) for metric in features], dtype=float)
    event_blend, pyrca_top1, pyrca_top1_margin = _event_aerca_blend(row, args)

    residual_norm = _normalize(residual_strength)
    deviation_norm = _normalize(deviation_strength)
    upstream_norm = _normalize(upstream)
    early_norm = np.asarray(early_scores, dtype=float)
    pyrca_norm = _normalize(pyrca_prior)

    aerca_score = (
        args.residual_weight * residual_norm
        + args.deviation_weight * deviation_norm
        + args.upstream_weight * upstream_norm
        + args.early_weight * early_norm
    )
    final_score = event_blend * _normalize(aerca_score) + (1.0 - event_blend) * pyrca_norm

    scores = []
    time_steps = []
    for rank_seed, metric in enumerate(features, start=1):
        pyrca_rank = _split_metrics(row.pyrca_top_metrics).index(metric) + 1 if metric in _split_metrics(row.pyrca_top_metrics) else None
        scores.append(
            {
                "event_id": event_id,
                "node_id": node_id,
                "metric_name": metric,
                "aerca_root_score": float(aerca_score[rank_seed - 1]),
                "final_root_score": float(final_score[rank_seed - 1]),
                "residual_score": float(residual_strength[rank_seed - 1]),
                "deviation_score": float(deviation_strength[rank_seed - 1]),
                "upstream_score": float(upstream[rank_seed - 1]),
                "early_score": float(early_norm[rank_seed - 1]),
                "pyrca_score": float(pyrca_prior[rank_seed - 1]),
                "aerca_blend_used": float(event_blend),
                "pyrca_rank": pyrca_rank if pyrca_rank is not None else "",
            }
        )
        time_steps.append(
            {
                "event_id": event_id,
                "node_id": node_id,
                "metric_name": metric,
                "root_time_step": root_times[rank_seed - 1],
                "relative_root_offset": float(root_times[rank_seed - 1] - start_time),
                "start_time": start_time,
                "end_time": end_time,
            }
        )

    ranked = sorted(scores, key=lambda item: (-item["final_root_score"], item["metric_name"]))
    protected_metrics = _protected_top1_metrics(args)
    selection_policy = "aerca"
    if protected_metrics and pyrca_top1 in protected_metrics and pyrca_top1_margin >= args.protect_pyrca_margin:
        by_metric = {item["metric_name"]: item for item in scores}
        protected_ranked = []
        for metric in _split_metrics(row.pyrca_top_metrics):
            if metric in by_metric and metric not in protected_ranked:
                protected_ranked.append(metric)
            if len(protected_ranked) >= args.top_k:
                break
        for item in ranked:
            if item["metric_name"] not in protected_ranked:
                protected_ranked.append(item["metric_name"])
            if len(protected_ranked) >= args.top_k:
                break
        ranked_metrics = protected_ranked[: args.top_k]
        ranked_scores = {metric: float(pyrca_scores.get(metric, by_metric[metric]["final_root_score"])) for metric in ranked_metrics}
        selection_policy = "pyrca_top1_protected"
    else:
        ranked_metrics, ranked_scores, selection_policy = _guarded_rank_metrics(row, scores, ranked, pyrca_scores, args)
    return {
        "status": "ok",
        "reason": "",
        "scores": scores,
        "time_steps": time_steps,
        "ranked_metrics": ranked_metrics,
        "ranked_scores": ranked_scores,
        "selection_policy": selection_policy,
        "pyrca_top1": pyrca_top1,
        "pyrca_top1_margin": pyrca_top1_margin,
        "aerca_blend_used": float(event_blend),
        "normal_points": int(len(normal_df)),
        "abnormal_points": int(len(abnormal_df)),
        "feature_count": int(len(features)),
        "features_used": features,
    }


def _rank_of_true(root_metric, top_metrics):
    root = str(root_metric)
    for idx, metric in enumerate(top_metrics, start=1):
        if str(metric) == root:
            return idx
    return None


def _ranking_metrics(rows, top_col):
    ok_rows = [r for r in rows if r["status"] == "ok"]
    ranks = [_rank_of_true(r["root_metric"], _split_metrics(r[top_col])) for r in ok_rows]
    out = {}
    for k in (1, 3, 5):
        vals = [1.0 if rank is not None and rank <= k else 0.0 for rank in ranks]
        out[f"hit_at_{k}"] = float(np.mean(vals)) if vals else None
    rr = [1.0 / rank if rank is not None else 0.0 for rank in ranks]
    ndcg5 = [1.0 / math.log2(rank + 1) if rank is not None and rank <= 5 else 0.0 for rank in ranks]
    out["mrr"] = float(np.mean(rr)) if rr else None
    out["ndcg_at_5"] = float(np.mean(ndcg5)) if ndcg5 else None
    return out


def _delta(before, after):
    return {
        key: (None if before.get(key) is None or after.get(key) is None else float(after[key] - before[key]))
        for key in ["hit_at_1", "hit_at_3", "hit_at_5", "mrr", "ndcg_at_5"]
    }


def _rank_value(value):
    if value is None or value == "" or pd.isna(value):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _rank_transition(before_rank, after_rank):
    before = _rank_value(before_rank)
    after = _rank_value(after_rank)
    before_eff = before if before is not None else 10**9
    after_eff = after if after is not None else 10**9
    if after_eff < before_eff:
        return "improved"
    if after_eff > before_eff:
        return "degraded"
    return "unchanged"


def _transition_summary(rows):
    ok_rows = [r for r in rows if r["status"] == "ok"]
    rank_counts = {"improved": 0, "degraded": 0, "unchanged": 0}
    hit1_counts = {"gained": 0, "lost": 0, "kept": 0, "missed": 0}
    hit3_counts = {"gained": 0, "lost": 0, "kept": 0, "missed": 0}
    hit5_counts = {"gained": 0, "lost": 0, "kept": 0, "missed": 0}

    for row in ok_rows:
        transition = _rank_transition(row.get("before_rank_of_root_metric"), row.get("after_rank_of_root_metric"))
        rank_counts[transition] += 1
        for k, counts in ((1, hit1_counts), (3, hit3_counts), (5, hit5_counts)):
            before_rank = _rank_value(row.get("before_rank_of_root_metric"))
            after_rank = _rank_value(row.get("after_rank_of_root_metric"))
            before_hit = before_rank is not None and before_rank <= k
            after_hit = after_rank is not None and after_rank <= k
            if after_hit and not before_hit:
                counts["gained"] += 1
            elif before_hit and not after_hit:
                counts["lost"] += 1
            elif before_hit and after_hit:
                counts["kept"] += 1
            else:
                counts["missed"] += 1

    return {
        "rank": rank_counts,
        "hit_at_1": hit1_counts,
        "hit_at_3": hit3_counts,
        "hit_at_5": hit5_counts,
    }


def _per_root_type(rows):
    out = {}
    root_types = sorted({str(r["root_type"]) for r in rows if r["status"] == "ok"})
    for root_type in root_types:
        sub = [r for r in rows if r["status"] == "ok" and str(r["root_type"]) == root_type]
        before = _ranking_metrics(sub, "pyrca_top_metrics")
        after = _ranking_metrics(sub, "final_top_metrics")
        out[root_type] = {
            "events_ok": len(sub),
            "before_pyrca": before,
            "after_aerca": after,
            "delta": _delta(before, after),
            "transitions": _transition_summary(sub),
        }
    return out


def _load_json(path):
    try:
        with Path(path).open("r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def _jsonable_args(args):
    out = {}
    for key, value in vars(args).items():
        out[key] = str(value) if isinstance(value, Path) else value
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--unified-input", type=Path, default=DEFAULT_UNIFIED_INPUT)
    parser.add_argument("--pyrca-topk", type=Path, default=DEFAULT_PYRCA_TOPK)
    parser.add_argument("--pyrca-summary", type=Path, default=DEFAULT_PYRCA_SUMMARY)
    parser.add_argument("--eval-splits", type=Path, default=DEFAULT_EVAL_SPLITS)
    parser.add_argument("--eval-split-filter", choices=["tune", "holdout"], default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--model-name", default="hgb")
    parser.add_argument("--split", default="test")
    parser.add_argument("--event-limit", type=int, default=None)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-limit", type=int, default=5)
    parser.add_argument(
        "--candidate-source",
        choices=[
            "pyrca",
            "pyrca_candidate",
            "pyrca_predicted",
            "pyrca_upstream",
            "expanded",
            "expanded_with_suggested",
            "all",
        ],
        default="pyrca",
    )
    parser.add_argument("--normal-before-seconds", type=int, default=3600)
    parser.add_argument("--min-normal-points", type=int, default=10)
    parser.add_argument("--min-abnormal-points", type=int, default=1)
    parser.add_argument("--chunksize", type=int, default=200_000)
    parser.add_argument("--progress-every", type=int, default=1000)
    parser.add_argument("--ridge-alpha", type=float, default=1.0)
    parser.add_argument("--trigger-z", type=float, default=2.5)
    parser.add_argument("--residual-weight", type=float, default=0.45)
    parser.add_argument("--deviation-weight", type=float, default=0.25)
    parser.add_argument("--upstream-weight", type=float, default=0.20)
    parser.add_argument("--early-weight", type=float, default=0.10)
    parser.add_argument("--aerca-blend", type=float, default=0.50)
    parser.add_argument("--protect-pyrca-top1-metrics", default="freq_ratio|socket_latency_skew")
    parser.add_argument("--protect-pyrca-margin", type=float, default=0.0)
    parser.add_argument(
        "--preserve-pyrca-topn",
        type=int,
        default=2,
        help="Only allow AERCA to reorder this many leading PyRCA candidates; keeps wider Top-K stable.",
    )
    parser.add_argument(
        "--min-rerank-score-advantage",
        type=float,
        default=0.03,
        help="Minimum AERCA final-score advantage required to move a protected Top-N challenger above PyRCA Top-1.",
    )
    parser.add_argument(
        "--top1-blend-overrides",
        default="mem_latency_avg_ns:0.40|mpki:0.75|cpi:0.70|socket_bw_skew:1.00|ipc:0.95|mem_bw_total_mibs:0.95",
    )
    parser.add_argument("--policy-selection-json", type=Path, default=DEFAULT_POLICY_SELECTION)
    args = parser.parse_args()

    started = time.perf_counter()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    selected = _load_selected_events(args)
    selected_event_ids = selected["event_id"].astype(str).tolist()
    events_audit = _read_events_for_selected(selected_event_ids)

    header = _metrics_header()
    available_features = set(_available_feature_columns(header))
    candidate_columns = sorted(
        {
            metric
            for row in selected.itertuples(index=False)
            for metric in _candidate_metrics(row, available_features, args)
        }
    )
    metrics_df = _read_metrics_subset(selected, candidate_columns, args.normal_before_seconds, args.chunksize)
    metrics_by_node = _build_node_metric_index(metrics_df)
    time_index = {node: ordered_times(group) for node, group in metrics_by_node.items()}

    score_rows = []
    time_step_rows = []
    final_rows = []
    failure_reasons = {}
    for idx, row in enumerate(selected.itertuples(index=False), start=1):
        if args.progress_every and (idx == 1 or idx % args.progress_every == 0 or idx == len(selected)):
            print(f"[AERCA] ranking {idx}/{len(selected)} events", flush=True)
        result = _rank_event(
            row, metrics_by_node, available_features, args, times=time_index.get(str(row.node_id))
        )
        if result["status"] == "ok":
            final_top = result["ranked_metrics"]
            final_scores = result["ranked_scores"]
            score_rows.extend(result["scores"])
            time_step_rows.extend(result["time_steps"])
        else:
            final_top = []
            final_scores = {}
            failure_reasons[result["reason"]] = failure_reasons.get(result["reason"], 0) + 1

        before_top = _split_metrics(row.pyrca_top_metrics)[: args.top_k]
        before_rank = _rank_of_true(row.root_metric, before_top)
        after_rank = _rank_of_true(row.root_metric, final_top)
        rank_transition = _rank_transition(before_rank, after_rank)
        final_rows.append(
            {
                "event_id": row.event_id,
                "node_id": row.node_id,
                "split": row.split,
                "eval_split": getattr(row, "eval_split", ""),
                "model_name": row.model_name,
                "start_time": row.start_time,
                "end_time": row.end_time,
                "root_type": row.root_type,
                "root_metric": row.root_metric,
                "event_score": row.event_score,
                "pyrca_top_metrics": "|".join(before_top),
                "final_top_metrics": "|".join(final_top),
                "final_scores_json": json.dumps(final_scores, ensure_ascii=False),
                "selection_policy": result.get("selection_policy", ""),
                "pyrca_top1": result.get("pyrca_top1", ""),
                "pyrca_top1_margin": result.get("pyrca_top1_margin", ""),
                "aerca_blend_used": result.get("aerca_blend_used", ""),
                "before_rank_of_root_metric": before_rank if before_rank is not None else "",
                "after_rank_of_root_metric": after_rank if after_rank is not None else "",
                "rank_transition": rank_transition,
                "before_hit_at_1": 1 if before_rank == 1 else 0,
                "after_hit_at_1": 1 if after_rank == 1 else 0,
                "before_hit_at_3": 1 if before_rank is not None and before_rank <= 3 else 0,
                "after_hit_at_3": 1 if after_rank is not None and after_rank <= 3 else 0,
                "before_hit_at_5": 1 if before_rank is not None and before_rank <= 5 else 0,
                "after_hit_at_5": 1 if after_rank is not None and after_rank <= 5 else 0,
                "before_mrr": (1.0 / before_rank) if before_rank is not None else 0.0,
                "after_mrr": (1.0 / after_rank) if after_rank is not None else 0.0,
                "before_ndcg_at_5": (1.0 / math.log2(before_rank + 1)) if before_rank is not None and before_rank <= 5 else 0.0,
                "after_ndcg_at_5": (1.0 / math.log2(after_rank + 1)) if after_rank is not None and after_rank <= 5 else 0.0,
                "status": result["status"],
                "failure_reason": result["reason"],
                "normal_points": result.get("normal_points", ""),
                "abnormal_points": result.get("abnormal_points", ""),
                "feature_count": result.get("feature_count", ""),
                "features_used": "|".join(result.get("features_used", [])),
            }
        )

    root_scores = pd.DataFrame(score_rows)
    root_time_steps = pd.DataFrame(time_step_rows)
    final_topk = pd.DataFrame(final_rows)
    root_scores.to_csv(args.output_dir / "aerca_root_scores.csv", index=False)
    root_time_steps.to_csv(args.output_dir / "aerca_root_time_steps.csv", index=False)
    final_topk.to_csv(args.output_dir / "root_metric_topk_final.csv", index=False)

    before = _ranking_metrics(final_rows, "pyrca_top_metrics")
    after = _ranking_metrics(final_rows, "final_top_metrics")
    status_counts = final_topk["status"].value_counts().to_dict() if not final_topk.empty else {}
    selection_counts = final_topk["selection_policy"].value_counts().to_dict() if "selection_policy" in final_topk else {}
    blend_counts = (
        final_topk["aerca_blend_used"].astype(str).value_counts(dropna=False).sort_index().to_dict()
        if "aerca_blend_used" in final_topk
        else {}
    )
    pyrca_input_summary = _load_json(args.pyrca_summary)
    summary = {
        "stage": "Stage 3: AERCA causal review",
        "method": "AERCA-inspired AMTrace adaptation",
        "model_name": args.model_name,
        "split": args.split,
        "eval_split_filter": args.eval_split_filter,
        "event_limit": args.event_limit,
        "candidate_source": args.candidate_source,
        "aerca_blend": args.aerca_blend,
        "top1_blend_overrides": _parse_top1_blend_overrides(args.top1_blend_overrides),
        "weights": {
            "residual": args.residual_weight,
            "deviation": args.deviation_weight,
            "upstream": args.upstream_weight,
            "early": args.early_weight,
        },
        "pyrca_top1_protection": {
            "metrics": sorted(_protected_top1_metrics(args)),
            "min_margin": args.protect_pyrca_margin,
        },
        "guarded_rerank": {
            "preserve_pyrca_topn": args.preserve_pyrca_topn,
            "min_rerank_score_advantage": args.min_rerank_score_advantage,
            "note": "AERCA can only reorder the leading PyRCA candidates and cannot push original PyRCA Top3/Top5 evidence out of those sets.",
        },
        "selected_events": int(len(selected)),
        "evaluated_events": int((final_topk["status"] == "ok").sum()) if not final_topk.empty else 0,
        "failed_events": int((final_topk["status"] != "ok").sum()) if not final_topk.empty else 0,
        "status_counts": status_counts,
        "selection_counts": selection_counts,
        "blend_counts": {str(k): int(v) for k, v in blend_counts.items()},
        "failure_reasons": failure_reasons,
        "input_pyrca_summary": pyrca_input_summary,
        "policy_selection": _load_json(args.policy_selection_json) if args.policy_selection_json and args.policy_selection_json.exists() else None,
        "before_pyrca": before,
        "after_aerca": after,
        "delta": _delta(before, after),
        "transitions": _transition_summary(final_rows),
        "per_root_type": _per_root_type(final_rows),
        "runtime_seconds": time.perf_counter() - started,
    }
    with (args.output_dir / "aerca_metrics_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    metadata = {
        "task": "AERCA-inspired causal review and root-metric reranking for AMTrace HGB events",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "args": _jsonable_args(args),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "inputs": {
            "unified_event_inputs": str(args.unified_input),
            "pyrca_root_metric_topk": str(args.pyrca_topk),
            "pyrca_metrics_summary": str(args.pyrca_summary),
            "policy_selection_json": str(args.policy_selection_json),
            "eval_splits": str(args.eval_splits),
            "events": str(EVENTS_PATH),
            "metrics_parts": [str(p) for p in METRICS_PARTS],
        },
        "outputs": {
            "aerca_root_scores": str(args.output_dir / "aerca_root_scores.csv"),
            "aerca_root_time_steps": str(args.output_dir / "aerca_root_time_steps.csv"),
            "root_metric_topk_final": str(args.output_dir / "root_metric_topk_final.csv"),
            "aerca_metrics_summary": str(args.output_dir / "aerca_metrics_summary.json"),
            "metadata": str(args.output_dir / "metadata.json"),
        },
        "selected_events": int(len(selected)),
        "audited_events_rows_read": int(len(events_audit)),
        "metrics_subset_rows": int(len(metrics_df)),
        "metrics_index_nodes": int(len(metrics_by_node)),
        "candidate_metric_columns": candidate_columns,
        "label_leakage_guard": {
            "excluded_columns": sorted(LABEL_OR_AUDIT_COLUMNS),
            "note": "Only PyRCA candidate metric columns are loaded as numeric AERCA review features. root_metric/root_type/event_id/split/audit fields are retained only for selection, joining, outputs, and evaluation.",
        },
        "method_notes": [
            "This is an AERCA-inspired AMTrace adaptation, not an AERCA paper MSDS/SWaT full-training reproduction.",
            "Normal windows are used to estimate one-step lagged Granger-style linear dependencies among PyRCA candidate metrics.",
            "AERCA root score combines exogenous residual deviation, robust abnormal deviation, upstream lagged influence, and earliest trigger time.",
            "Final rerank blends normalized AERCA root score with the existing PyRCA prior score; root_metric is not used in scoring.",
            "Round2 guarded reranking only swaps among leading PyRCA candidates when AERCA has enough score advantage, preserving the strong SecondModule Top-K set.",
            "Default final parameters were selected on the ThirdModule validation cache; test rows are used only for final evaluation.",
            "The default optimized policy preserves PyRCA order when PyRCA top1 is a high-precision metric configured by protect_pyrca_top1_metrics.",
            "The default v2 policy also applies metric-specific event-level blend values through top1_blend_overrides.",
            "The script does not rerun the dataset, FirstModule, or SecondModule, and does not overwrite their outputs.",
        ],
    }
    with (args.output_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
