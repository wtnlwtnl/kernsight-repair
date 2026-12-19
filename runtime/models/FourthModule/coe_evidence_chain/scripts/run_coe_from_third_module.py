# -*- coding: utf-8 -*-
"""Build AMTrace CoE evidence chains from the frozen HGB -> PyRCA -> AERCA outputs.

This script intentionally treats the dataset and the first three modules as
read-only inputs. It writes only under models/FourthModule/coe_evidence_chain.
"""

import argparse
import json
import math
import platform
import time
from pathlib import Path

import pandas as pd


MODULE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]

DEFAULT_UNIFIED_INPUT = (
    REPO_ROOT
    / "models"
    / "SecondModule"
    / "pyrca_rca"
    / "outputs"
    / "inputs"
    / "event_oracle_round2"
    / "unified_event_inputs.csv"
)
DEFAULT_PYRCA_TOPK = (
    REPO_ROOT
    / "models"
    / "SecondModule"
    / "pyrca_rca"
    / "outputs"
    / "final_event_oracle_round2"
    / "pyrca_root_metric_topk.csv"
)
DEFAULT_AERCA_TOPK = (
    REPO_ROOT
    / "models"
    / "ThirdModule"
    / "aerca_rca"
    / "outputs"
    / "final_round2_val_selected"
    / "root_metric_topk_final.csv"
)
DEFAULT_AERCA_SCORES = (
    REPO_ROOT
    / "models"
    / "ThirdModule"
    / "aerca_rca"
    / "outputs"
    / "final_round2_val_selected"
    / "aerca_root_scores.csv"
)
DEFAULT_AERCA_TIME_STEPS = (
    REPO_ROOT
    / "models"
    / "ThirdModule"
    / "aerca_rca"
    / "outputs"
    / "final_round2_val_selected"
    / "aerca_root_time_steps.csv"
)
DEFAULT_GRAPH_EDGES = (
    REPO_ROOT / "OS-dataset" / "AMTrace-v2 Complex" / "output" / "amtrace_metric_graph_edges_audited.csv"
)
DEFAULT_EVENTS = REPO_ROOT / "OS-dataset" / "AMTrace-v2 Complex" / "output" / "amtrace_kernel_events_audited.csv"
DEFAULT_OUTPUT_DIR = MODULE_ROOT / "outputs" / "final_round2_hybrid_pairwise_v1"
DEFAULT_PAIRWISE_CALIBRATOR = MODULE_ROOT / "configs" / "pairwise_calibrator_round2_hybrid_v1.json"

EDGE_COLUMNS = [
    "event_id",
    "src_metric",
    "dst_metric",
    "lag_window",
    "edge_type",
    "domain_prior",
    "causal_score",
    "evidence",
    "edge_confidence_v2",
    "edge_quality",
    "edge_supported_by_temporal_order",
    "edge_supported_by_corr",
    "edge_train_weight",
]

ROOT_CAUSE_METRICS = [
    "freq_ratio",
    "mpki",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "socket_latency_skew",
    "socket_bw_skew",
    "cpi",
    "ipc",
]
ROOT_CAUSE_SET = set(ROOT_CAUSE_METRICS)

IMPACT_PRIORITY = [
    "cpi",
    "ipc",
    "mem_latency_avg_ns",
    "mem_bw_total_mibs",
    "mpki",
    "freq_ratio",
    "socket_latency_skew",
    "socket_bw_skew",
]
IMPACT_SET = set(IMPACT_PRIORITY)

METRIC_ALIASES = {
    "z_freq_ratio": "freq_ratio",
    "z_freq_ratio_low": "freq_ratio",
    "freq_ratio_low": "freq_ratio",
    "z_mem_latency": "mem_latency_avg_ns",
    "mem_latency": "mem_latency_avg_ns",
    "z_mem_latency_avg_ns": "mem_latency_avg_ns",
    "z_mem_bw_total_mibs": "mem_bw_total_mibs",
    "z_mem_bw": "mem_bw_total_mibs",
    "z_mpki": "mpki",
    "z_cpi": "cpi",
    "z_ipc": "ipc",
    "z_ipc_low": "ipc",
    "ipc_low": "ipc",
    "z_socket_latency_skew": "socket_latency_skew",
    "z_socket_bw_skew": "socket_bw_skew",
}

DOMAIN_TEMPLATES = {
    "freq_ratio": [
        ["freq_ratio", "ipc", "cpi"],
        ["freq_ratio", "cpi"],
        ["freq_ratio", "ipc"],
    ],
    "mpki": [
        ["mpki", "cpi", "ipc"],
        ["mpki", "cpi"],
        ["mpki", "ipc"],
    ],
    "mem_bw_total_mibs": [
        ["mem_bw_total_mibs", "mem_latency_avg_ns", "cpi"],
        ["mem_bw_total_mibs", "mem_latency_avg_ns", "ipc"],
        ["mem_bw_total_mibs", "mem_latency_avg_ns"],
    ],
    "mem_latency_avg_ns": [
        ["mem_latency_avg_ns", "mem_bw_total_mibs", "cpi"],
        ["mem_latency_avg_ns", "mem_bw_total_mibs", "ipc"],
        ["mem_latency_avg_ns", "cpi"],
        ["mem_latency_avg_ns", "ipc"],
        ["mem_latency_avg_ns", "mem_bw_total_mibs"],
    ],
    "socket_latency_skew": [
        ["socket_latency_skew", "mem_latency_avg_ns", "cpi"],
        ["socket_latency_skew", "mem_latency_avg_ns", "ipc"],
        ["socket_latency_skew", "mem_latency_avg_ns"],
        ["socket_latency_skew", "cpi"],
        ["socket_latency_skew", "ipc"],
    ],
    "socket_bw_skew": [
        ["socket_bw_skew", "mem_bw_total_mibs", "cpi"],
        ["socket_bw_skew", "mem_latency_avg_ns", "cpi"],
        ["socket_bw_skew", "mem_bw_total_mibs", "ipc"],
        ["socket_bw_skew", "mem_latency_avg_ns", "ipc"],
        ["socket_bw_skew", "cpi"],
        ["socket_bw_skew", "ipc"],
    ],
    "cpi": [
        ["cpi", "ipc"],
    ],
    "ipc": [
        ["ipc", "cpi"],
    ],
}

SOURCE_BONUS = {
    "graph_two_hop": 0.14,
    "graph_direct": 0.12,
    "graph_plus_domain_template": 0.09,
    "domain_template": 0.04,
    "root_equals_impact": 0.02,
    "fallback_metric_rank_no_graph_path": 0.0,
}

SYMPTOM_METRIC_ALIASES = {
    "llc_misses_sum": "mpki",
    "llc_load_misses_sum": "mpki",
    "mem_latency_max_ns": "mem_latency_avg_ns",
    "mem_read_bw_sum_mibs": "mem_bw_total_mibs",
    "mem_write_bw_sum_mibs": "mem_bw_total_mibs",
    "ref_cycles_sum": "freq_ratio",
    "instructions_sum": "ipc",
}

HIGH_TRUST_TOP1_ROOTS = {"freq_ratio", "socket_latency_skew"}

STRICT_FEATURE_NAMES = [
    "root_score",
    "aerca_root_score",
    "pyrca_score",
    "train_root_prior_score",
    "symptom_alignment_score",
    "domain_explanation_score",
    "deviation_score_norm",
    "relative_root_offset_norm",
    "early_score_norm",
]

PAIRWISE_BASE_FEATURES = [
    "score",
    "aerca_root_score",
    "pyrca_score",
    "train_root_prior_score",
    "symptom_alignment_score",
    "domain_explanation_score",
    "deviation_score_norm",
    "relative_root_offset_norm",
    "early_score_norm",
    "strict_candidate_score",
]

DEFAULT_STRICT_POLICY = {
    "name": "round2_balanced_val_selected_v1",
    "selection_basis": "strict_no_event_graph_rerank",
    "selected_on": "validation_strict_rerank_round2_baseline",
    "leakage_guard": (
        "Weights were selected on the validation split. Per-event scoring uses AERCA/PyRCA scores, "
        "HGB symptoms, root timing features, fixed domain templates, and train-split priors only; "
        "it does not use current-event graph edges or test labels for root selection."
    ),
    "weights": {
        "root_score": 0.1603,
        "aerca_root_score": 0.0078,
        "pyrca_score": 0.1766,
        "train_root_prior_score": 0.4269,
        "symptom_alignment_score": 0.1926,
        "domain_explanation_score": 0.0046,
        "deviation_score_norm": 0.0288,
        "relative_root_offset_norm": 0.0025,
        "early_score_norm": 0.0,
    },
    "rank_penalty": 0.02,
    "switch_guard_delta": 0.01,
    "protected_top1_roots": ["freq_ratio", "socket_latency_skew", "mpki", "mem_bw_total_mibs"],
    "protected_switch_guard_delta": 0.12,
    "mpki_symptom_min": 0.90,
    "mpki_symptom_guard_delta": 0.05,
}


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S %z")


def _is_blank(value) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except TypeError:
        pass
    return str(value).strip() == ""


def _is_number(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _safe_float(value, default=0.0) -> float:
    return float(value) if _is_number(value) else float(default)


def _clip01(value) -> float:
    return min(1.0, max(0.0, _safe_float(value)))


def _split_metrics(value) -> list[str]:
    if _is_blank(value):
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


def _dedupe(values) -> list[str]:
    seen = set()
    out = []
    for value in values:
        if _is_blank(value):
            continue
        value = str(value).strip()
        if value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def _canonical_metric(metric, graph_metrics=None) -> str:
    if _is_blank(metric):
        return ""
    metric = str(metric).strip()
    if metric in METRIC_ALIASES:
        return METRIC_ALIASES[metric]
    if graph_metrics and metric in graph_metrics:
        return metric
    if metric.startswith("z_"):
        no_z = metric[2:]
        if no_z in METRIC_ALIASES:
            return METRIC_ALIASES[no_z]
        if graph_metrics and no_z in graph_metrics:
            return no_z
    if metric.endswith("_low"):
        no_low = metric[: -len("_low")]
        if no_low in METRIC_ALIASES:
            return METRIC_ALIASES[no_low]
        if graph_metrics and no_low in graph_metrics:
            return no_low
    return metric


def _canonical_symptom_metric(metric) -> str:
    if _is_blank(metric):
        return ""
    metric = str(metric).strip()
    if metric in SYMPTOM_METRIC_ALIASES:
        return SYMPTOM_METRIC_ALIASES[metric]
    return _canonical_metric(metric)


def _parse_scores_json(value) -> dict[str, float]:
    if _is_blank(value):
        return {}
    try:
        data = json.loads(str(value))
    except json.JSONDecodeError:
        return {}
    out = {}
    for key, score in data.items():
        if _is_number(score):
            out[str(key)] = float(score)
    return out


def _score_from_map(scores: dict[str, float], metric: str, default=0.0) -> float:
    if metric in scores and _is_number(scores[metric]):
        return float(scores[metric])
    canonical = _canonical_metric(metric)
    for key, value in scores.items():
        if _canonical_metric(key) == canonical and _is_number(value):
            return float(value)
    return float(default)


def _load_train_metric_priors(path: Path, prior_split: str = "train") -> dict[str, float]:
    neutral = {metric: 0.5 for metric in ROOT_CAUSE_METRICS}
    if not path.exists():
        return neutral
    try:
        data = pd.read_csv(path, usecols=["split", "root_metric"], dtype={"split": "string", "root_metric": "string"})
    except (OSError, ValueError):
        return neutral
    data["split"] = data["split"].astype(str)
    data = data[data["split"] == prior_split].copy()
    if data.empty:
        return neutral

    data["canonical_root_metric"] = data["root_metric"].map(_canonical_metric)
    counts = data["canonical_root_metric"].value_counts().to_dict()
    total = sum(counts.get(metric, 0) for metric in ROOT_CAUSE_METRICS)
    if total <= 0:
        return neutral

    smoothed = {metric: (counts.get(metric, 0) + 1.0) / (total + len(ROOT_CAUSE_METRICS)) for metric in ROOT_CAUSE_METRICS}
    logs = {metric: math.log(value) for metric, value in smoothed.items()}
    low = min(logs.values())
    high = max(logs.values())
    if high <= low:
        return neutral
    return {metric: (logs[metric] - low) / (high - low) for metric in ROOT_CAUSE_METRICS}


def _load_strict_policy(path: Path | None, args) -> dict:
    policy = json.loads(json.dumps(DEFAULT_STRICT_POLICY))
    if path is not None:
        if not path.exists():
            raise FileNotFoundError(f"Strict policy JSON not found: {path}")
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        loaded = loaded.get("policy", loaded)
        for key, value in loaded.items():
            if key == "weights":
                policy["weights"].update(value)
            else:
                policy[key] = value

    weights = {}
    for name in STRICT_FEATURE_NAMES:
        weights[name] = _safe_float(policy.get("weights", {}).get(name, 0.0), 0.0)
    policy["weights"] = weights
    policy["rank_penalty"] = _safe_float(policy.get("rank_penalty", 0.025), 0.025)
    policy["switch_guard_delta"] = _safe_float(policy.get("switch_guard_delta", 0.0), 0.0)
    policy["protected_switch_guard_delta"] = _safe_float(
        policy.get("protected_switch_guard_delta", args.strict_switch_guard_delta),
        args.strict_switch_guard_delta,
    )
    policy["mpki_symptom_min"] = _safe_float(policy.get("mpki_symptom_min", 0.90), 0.90)
    policy["mpki_symptom_guard_delta"] = _safe_float(
        policy.get("mpki_symptom_guard_delta", args.strict_mpki_guard_delta),
        args.strict_mpki_guard_delta,
    )
    protected = policy.get("protected_top1_roots", sorted(HIGH_TRUST_TOP1_ROOTS))
    if isinstance(protected, str):
        protected = _split_metrics(protected.replace(",", "|"))
    policy["protected_top1_roots"] = sorted({_canonical_metric(item) for item in protected if not _is_blank(item)})
    return policy


def _load_pairwise_calibrator(path: Path | None, root_selection: str) -> dict:
    if root_selection != "hybrid_pairwise_rerank":
        return {}
    path = path or DEFAULT_PAIRWISE_CALIBRATOR
    if not path.exists():
        raise FileNotFoundError(f"Pairwise calibrator JSON not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        calibrator = json.load(handle)
    calibrator["path"] = str(path)
    calibrator.setdefault("threshold", 0.5)
    calibrator.setdefault("protected_threshold", None)
    calibrator.setdefault("protected_top1_metrics", [])
    calibrator.setdefault("candidate_thresholds", {})
    calibrator.setdefault("pair_thresholds", {})
    calibrator.setdefault("allowed_pairs", [])
    calibrator.setdefault("coefficients", {})
    calibrator.setdefault("intercept", 0.0)
    return calibrator


def _normalize_candidate_feature(candidates: list[dict], key: str, out_key: str, invert: bool = False) -> None:
    values = [_safe_float(candidate.get(key), 0.0) for candidate in candidates]
    if not values:
        return
    low = min(values)
    high = max(values)
    if high <= low:
        normalized = [0.5 for _ in values]
    else:
        normalized = [(value - low) / (high - low) for value in values]
    if invert:
        normalized = [1.0 - value for value in normalized]
    for candidate, value in zip(candidates, normalized):
        candidate[out_key] = value


def _symptom_alignment_score(metric: str, symptom_metrics: list[str]) -> float:
    metric = _canonical_metric(metric)
    best = 0.0
    for rank, symptom in enumerate(symptom_metrics[:5], start=1):
        canonical = _canonical_symptom_metric(symptom)
        if canonical == metric:
            best = max(best, max(0.0, 1.0 - 0.16 * (rank - 1)))

    raw = "|".join(str(item) for item in symptom_metrics).lower()
    domain_score = 0.0
    if metric == "mpki" and any(token in raw for token in ["mpki", "llc", "cache"]):
        domain_score = 0.95
    elif metric == "mem_latency_avg_ns" and any(token in raw for token in ["mem_latency", "latency"]):
        domain_score = 0.90
    elif metric == "mem_bw_total_mibs" and any(
        token in raw for token in ["mem_bw", "mem_read_bw", "mem_write_bw", "bandwidth"]
    ):
        domain_score = 0.85
    elif metric == "socket_latency_skew" and any(token in raw for token in ["socket_latency", "numa"]):
        domain_score = 0.90
    elif metric == "socket_bw_skew" and any(token in raw for token in ["socket_bw", "numa"]):
        domain_score = 0.90
    elif metric == "freq_ratio" and any(token in raw for token in ["freq", "cycles", "ref_cycles", "cpu_freq"]):
        domain_score = 0.80
    elif metric == "cpi" and any(token in raw for token in ["cpi", "cycles"]):
        domain_score = 0.85
    elif metric == "ipc" and any(token in raw for token in ["ipc", "instructions"]):
        domain_score = 0.85
    return max(best, domain_score)


def _domain_explanation_score(metric: str, symptom_metrics: list[str]) -> float:
    """Score whether a candidate root can explain observed symptoms by fixed domain templates."""
    metric = _canonical_metric(metric)
    symptoms = [_canonical_symptom_metric(item) for item in symptom_metrics[:5]]
    best = 0.0
    for chain in DOMAIN_TEMPLATES.get(metric, []):
        for depth, node in enumerate(chain[1:], start=1):
            for rank, symptom in enumerate(symptoms, start=1):
                if node != symptom:
                    continue
                rank_discount = 0.14 * (rank - 1)
                depth_discount = 0.12 * (depth - 1)
                best = max(best, max(0.0, 1.0 - rank_discount - depth_discount))
    return best


def _attach_time_details(candidates: list[dict], event_id: str, time_steps: dict[tuple[str, str], dict]) -> None:
    for candidate in candidates:
        time_info = time_steps.get(
            (event_id, candidate["metric"]),
            time_steps.get((event_id, candidate["canonical_metric"]), {}),
        )
        candidate["root_time_step"] = time_info.get("root_time_step", "")
        candidate["relative_root_offset"] = time_info.get("relative_root_offset", 9999.0)


def _enrich_strict_candidate_scores(
    candidates: list[dict],
    symptom_metrics: list[str],
    train_metric_priors: dict[str, float],
    strict_policy: dict,
) -> None:
    if not candidates:
        return
    _normalize_candidate_feature(candidates, "deviation_score", "deviation_score_norm")
    _normalize_candidate_feature(candidates, "early_score", "early_score_norm")
    _normalize_candidate_feature(candidates, "relative_root_offset", "relative_root_offset_norm", invert=True)

    for candidate in candidates:
        rank = int(candidate.get("rank", 1))
        canonical = candidate["canonical_metric"]
        root_score = _clip01(candidate.get("score", 0.0))
        train_prior = _clip01(train_metric_priors.get(canonical, 0.5))
        symptom_score = _symptom_alignment_score(canonical, symptom_metrics)
        domain_explain = _domain_explanation_score(canonical, symptom_metrics)
        deviation = _clip01(candidate.get("deviation_score_norm", 0.5))
        early = _clip01(candidate.get("early_score_norm", 0.5))
        early_offset = _clip01(candidate.get("relative_root_offset_norm", 0.5))
        pyrca_score = _clip01(candidate.get("pyrca_score", 0.0))
        aerca_root_score = _clip01(candidate.get("aerca_root_score", 0.0))
        feature_values = {
            "root_score": root_score,
            "aerca_root_score": aerca_root_score,
            "pyrca_score": pyrca_score,
            "train_root_prior_score": train_prior,
            "symptom_alignment_score": symptom_score,
            "domain_explanation_score": domain_explain,
            "deviation_score_norm": deviation,
            "relative_root_offset_norm": early_offset,
            "early_score_norm": early,
        }
        rank_penalty = _safe_float(strict_policy.get("rank_penalty"), 0.025) * max(0, rank - 1)
        strict_score = sum(
            _safe_float(strict_policy.get("weights", {}).get(name), 0.0) * feature_values.get(name, 0.0)
            for name in STRICT_FEATURE_NAMES
        ) - rank_penalty
        candidate["train_root_prior_score"] = round(train_prior, 6)
        candidate["symptom_alignment_score"] = round(symptom_score, 6)
        candidate["domain_explanation_score"] = round(domain_explain, 6)
        candidate["strict_policy_name"] = strict_policy.get("name", "unnamed_strict_policy")
        candidate["strict_candidate_score"] = round(strict_score, 6)


def _pairwise_feature_default(name: str) -> float:
    if name in {"deviation_score_norm", "relative_root_offset_norm", "early_score_norm", "train_root_prior_score"}:
        return 0.5
    return 0.0


def _pairwise_feature_values(candidate: dict, top1: dict) -> dict[str, float]:
    values = {}
    for name in PAIRWISE_BASE_FEATURES:
        values[name] = _safe_float(candidate.get(name), _pairwise_feature_default(name))
    values["rank"] = _safe_float(candidate.get("rank"), 1.0)
    values["rank_inv"] = 1.0 / max(1.0, values["rank"])

    prefixes = {
        "score": "score",
        "aerca_root_score": "aerca",
        "pyrca_score": "pyrca",
        "train_root_prior_score": "prior",
        "symptom_alignment_score": "symptom",
        "domain_explanation_score": "domain",
        "deviation_score_norm": "deviation",
        "relative_root_offset_norm": "offset",
        "early_score_norm": "early",
        "strict_candidate_score": "strict",
    }
    for name, prefix in prefixes.items():
        candidate_value = _safe_float(candidate.get(name), _pairwise_feature_default(name))
        top1_value = _safe_float(top1.get(name), _pairwise_feature_default(name))
        values[f"{prefix}_delta"] = candidate_value - top1_value

    values["score_ratio"] = values["score"] / max(1e-6, _safe_float(top1.get("score"), 0.0))
    values["pyrca_ratio"] = values["pyrca_score"] / max(1e-6, _safe_float(top1.get("pyrca_score"), 0.0))
    values["strict_ratio"] = values["strict_candidate_score"] / max(
        1e-6, _safe_float(top1.get("strict_candidate_score"), 0.0)
    )

    candidate_metric = candidate.get("canonical_metric", candidate.get("metric", ""))
    top1_metric = top1.get("canonical_metric", top1.get("metric", ""))
    values[f"candidate_metric={candidate_metric}"] = 1.0
    values[f"top1_metric={top1_metric}"] = 1.0
    values[f"pair={top1_metric}->{candidate_metric}"] = 1.0
    return values


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-value)
        return 1.0 / (1.0 + z)
    z = math.exp(value)
    return z / (1.0 + z)


def _pairwise_probability(features: dict[str, float], calibrator: dict) -> float:
    score = _safe_float(calibrator.get("intercept"), 0.0)
    coefficients = calibrator.get("coefficients", {})
    for name, value in features.items():
        score += _safe_float(coefficients.get(name), 0.0) * _safe_float(value, 0.0)
    return _sigmoid(score)


def _pairwise_threshold(top1_metric: str, candidate_metric: str, calibrator: dict) -> float:
    threshold = _safe_float(calibrator.get("threshold"), 0.5)
    protected_threshold = calibrator.get("protected_threshold")
    protected = {_canonical_metric(item) for item in calibrator.get("protected_top1_metrics", [])}
    if protected_threshold is not None and _canonical_metric(top1_metric) in protected:
        threshold = max(threshold, _safe_float(protected_threshold, threshold))

    candidate_thresholds = calibrator.get("candidate_thresholds", {})
    if candidate_metric in candidate_thresholds:
        threshold = max(threshold, _safe_float(candidate_thresholds[candidate_metric], threshold))

    pair_thresholds = calibrator.get("pair_thresholds", {})
    pair = f"{top1_metric}->{candidate_metric}"
    if pair in pair_thresholds:
        threshold = max(threshold, _safe_float(pair_thresholds[pair], threshold))
    return threshold


def _attach_pairwise_probabilities(root_candidates: list[dict], pairwise_calibrator: dict) -> None:
    if not root_candidates or not pairwise_calibrator:
        return
    top1 = root_candidates[0]
    allowed_pairs = set(pairwise_calibrator.get("allowed_pairs", []))
    for candidate in root_candidates:
        if int(candidate.get("rank", 1)) == 1:
            candidate["pairwise_switch_probability"] = 0.0
            candidate["pairwise_switch_threshold"] = ""
            candidate["pairwise_switch_allowed"] = False
            candidate["pairwise_switch_pair"] = ""
            continue
        top1_metric = top1["canonical_metric"]
        candidate_metric = candidate["canonical_metric"]
        pair = f"{top1_metric}->{candidate_metric}"
        probability = _pairwise_probability(_pairwise_feature_values(candidate, top1), pairwise_calibrator)
        candidate["pairwise_switch_probability"] = round(probability, 6)
        candidate["pairwise_switch_threshold"] = round(
            _pairwise_threshold(top1_metric, candidate_metric, pairwise_calibrator), 6
        )
        candidate["pairwise_switch_allowed"] = not allowed_pairs or pair in allowed_pairs
        candidate["pairwise_switch_pair"] = pair


def _impact_rank(metric: str) -> int:
    metric = _canonical_metric(metric)
    if metric in IMPACT_PRIORITY:
        return IMPACT_PRIORITY.index(metric)
    return len(IMPACT_PRIORITY) + 1


def _load_event_table(path: Path, model_name: str, split: str) -> pd.DataFrame:
    data = pd.read_csv(
        path,
        dtype={"event_id": "string", "node_id": "string", "split": "string", "model_name": "string"},
    )
    data["event_id"] = data["event_id"].astype(str)
    data["node_id"] = data["node_id"].astype(str)
    data["model_name"] = data["model_name"].astype(str).str.lower()
    data["split"] = data["split"].astype(str)
    data = data[data["model_name"] == model_name.lower()].copy()
    if split:
        data = data[data["split"] == split].copy()
    for col in ["start_time", "end_time", "event_score"]:
        if col in data.columns:
            data[col] = pd.to_numeric(data[col], errors="coerce")
    return data.reset_index(drop=True)


def _load_optional_table(path: Path, model_name: str, split: str) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return _load_event_table(path, model_name=model_name, split=split)


def _load_score_details(path: Path) -> dict[tuple[str, str], dict]:
    if not path.exists():
        return {}
    data = pd.read_csv(path, dtype={"event_id": "string", "node_id": "string"})
    if "event_id" not in data.columns or "metric_name" not in data.columns:
        return {}
    numeric_cols = [
        "aerca_root_score",
        "final_root_score",
        "residual_score",
        "deviation_score",
        "upstream_score",
        "early_score",
        "pyrca_score",
        "pyrca_rank",
    ]
    for col in numeric_cols:
        if col in data.columns:
            data[col] = pd.to_numeric(data[col], errors="coerce")

    out = {}
    for row in data.to_dict(orient="records"):
        event_id = str(row.get("event_id"))
        metric = str(row.get("metric_name"))
        details = {}
        for col in numeric_cols:
            if col not in row or _is_blank(row.get(col)) or not _is_number(row.get(col)):
                continue
            value = float(row[col])
            details[col] = int(value) if col == "pyrca_rank" and value.is_integer() else value
        out[(event_id, metric)] = details
        out[(event_id, _canonical_metric(metric))] = details
    return out


def _load_time_steps(path: Path) -> dict[tuple[str, str], dict]:
    if not path.exists():
        return {}
    data = pd.read_csv(path, dtype={"event_id": "string", "node_id": "string"})
    required = {"event_id", "metric_name", "root_time_step"}
    if not required.issubset(set(data.columns)):
        return {}
    out = {}
    for row in data.to_dict(orient="records"):
        event_id = str(row.get("event_id"))
        metric = str(row.get("metric_name"))
        item = {
            "root_time_step": "" if _is_blank(row.get("root_time_step")) else row.get("root_time_step"),
            "relative_root_offset": "" if _is_blank(row.get("relative_root_offset")) else row.get("relative_root_offset"),
        }
        out[(event_id, metric)] = item
        out[(event_id, _canonical_metric(metric))] = item
    return out


def _select_events(unified: pd.DataFrame, aerca: pd.DataFrame, pyrca: pd.DataFrame, event_limit: int) -> pd.DataFrame:
    source = aerca if not aerca.empty else pyrca
    if source.empty:
        selected = unified.copy()
    else:
        selected_ids = source["event_id"].astype(str).tolist()
        selected = unified[unified["event_id"].astype(str).isin(selected_ids)].copy()
        order = {event_id: i for i, event_id in enumerate(selected_ids)}
        selected["_source_order"] = selected["event_id"].map(order).fillna(10**9)
        selected = selected.sort_values(["_source_order", "event_score", "event_id"], ascending=[True, False, True])
        selected = selected.drop(columns=["_source_order"])
    if event_limit and event_limit > 0:
        selected = selected.head(event_limit).copy()
    return selected.reset_index(drop=True)


def _row_map(frame: pd.DataFrame) -> dict[str, dict]:
    if frame.empty:
        return {}
    return {str(row["event_id"]): row for row in frame.to_dict(orient="records")}


def _root_candidates_for_event(event_id: str, aerca_by_event: dict, pyrca_by_event: dict, score_details: dict) -> list[dict]:
    aerca_row = aerca_by_event.get(event_id)
    if aerca_row is not None and str(aerca_row.get("status", "ok")) == "ok":
        metrics = _split_metrics(aerca_row.get("final_top_metrics"))
        scores = _parse_scores_json(aerca_row.get("final_scores_json"))
        if metrics:
            candidates = []
            for rank, metric in enumerate(metrics, start=1):
                item = {
                    "metric": metric,
                    "canonical_metric": _canonical_metric(metric),
                    "rank": rank,
                    "score": _score_from_map(scores, metric, default=1.0 / rank),
                    "source": "aerca",
                }
                item.update(score_details.get((event_id, metric), {}))
                item.update(score_details.get((event_id, item["canonical_metric"]), {}))
                candidates.append(item)
            return candidates

    pyrca_row = pyrca_by_event.get(event_id)
    if pyrca_row is not None and str(pyrca_row.get("status", "ok")) == "ok":
        metrics = _split_metrics(pyrca_row.get("pyrca_top_metrics"))
        scores = _parse_scores_json(pyrca_row.get("pyrca_scores_json"))
        if metrics:
            return [
                {
                    "metric": metric,
                    "canonical_metric": _canonical_metric(metric),
                    "rank": rank,
                    "score": _score_from_map(scores, metric, default=1.0 / rank),
                    "source": "pyrca_fallback",
                }
                for rank, metric in enumerate(metrics, start=1)
            ]
    return []


def _read_graph_edges(path: Path, event_ids: list[str]) -> pd.DataFrame:
    if not path.exists() or not event_ids:
        return pd.DataFrame(columns=EDGE_COLUMNS)
    event_ids = set(str(x) for x in event_ids)
    edges = pd.read_csv(path, usecols=EDGE_COLUMNS, dtype={"event_id": "string"})
    edges["event_id"] = edges["event_id"].astype(str)
    edges = edges[edges["event_id"].isin(event_ids)].copy()
    edges["edge_confidence_v2"] = pd.to_numeric(edges["edge_confidence_v2"], errors="coerce").fillna(0.0)
    edges["edge_quality"] = edges["edge_quality"].fillna("").astype(str)
    edges["src_metric"] = edges["src_metric"].astype(str)
    edges["dst_metric"] = edges["dst_metric"].astype(str)
    return edges.sort_values(["event_id", "edge_confidence_v2"], ascending=[True, False]).reset_index(drop=True)


def _edge_key(edge: dict) -> tuple[str, str]:
    return str(edge["src_metric"]), str(edge["dst_metric"])


def _edge_record(edge: dict, in_selected_chain: bool) -> dict:
    return {
        "src_metric": str(edge.get("src_metric", "")),
        "dst_metric": str(edge.get("dst_metric", "")),
        "edge_confidence_v2": _safe_float(edge.get("edge_confidence_v2", 0.0)),
        "edge_quality": str(edge.get("edge_quality", "")),
        "edge_type": str(edge.get("edge_type", "")),
        "lag_window": "" if _is_blank(edge.get("lag_window")) else edge.get("lag_window"),
        "evidence": str(edge.get("evidence", "")),
        "edge_supported_by_temporal_order": str(edge.get("edge_supported_by_temporal_order", "")),
        "edge_supported_by_corr": str(edge.get("edge_supported_by_corr", "")),
        "edge_is_virtual": bool(edge.get("edge_is_virtual", False)),
        "in_selected_chain": bool(in_selected_chain),
    }


def _virtual_edge(src: str, dst: str, confidence: float = 0.55) -> dict:
    return {
        "src_metric": src,
        "dst_metric": dst,
        "edge_confidence_v2": confidence,
        "edge_quality": "TEMPLATE",
        "edge_type": "domain_template",
        "lag_window": "",
        "evidence": f"{src} -> {dst}; template=coe_domain_prior",
        "edge_supported_by_temporal_order": "",
        "edge_supported_by_corr": "",
        "edge_is_virtual": True,
    }


def _build_edge_indexes(edges: pd.DataFrame) -> tuple[dict[str, list[dict]], dict[tuple[str, str], dict], set[str]]:
    if edges.empty:
        return {}, {}, set()
    good = edges[edges["edge_quality"].isin(["A", "B"])].copy()
    if good.empty:
        good = edges.copy()

    canonical_rows = []
    graph_metrics = set(good["src_metric"].astype(str)) | set(good["dst_metric"].astype(str))
    for row in good.to_dict(orient="records"):
        row = dict(row)
        row["src_metric"] = _canonical_metric(row["src_metric"], graph_metrics)
        row["dst_metric"] = _canonical_metric(row["dst_metric"], graph_metrics)
        canonical_rows.append(row)
    graph_metrics = set()
    by_src = {}
    by_pair = {}
    for row in canonical_rows:
        src, dst = _edge_key(row)
        graph_metrics.update([src, dst])
        by_src.setdefault(src, []).append(row)
        old = by_pair.get((src, dst))
        if old is None or _safe_float(row.get("edge_confidence_v2")) > _safe_float(old.get("edge_confidence_v2")):
            by_pair[(src, dst)] = row
    for src in by_src:
        by_src[src] = sorted(by_src[src], key=lambda item: _safe_float(item.get("edge_confidence_v2")), reverse=True)
    return by_src, by_pair, graph_metrics


def _template_candidates(root: str, symptoms: list[str], by_pair: dict) -> list[dict]:
    candidates = []
    for chain in DOMAIN_TEMPLATES.get(root, []):
        if len(set(chain)) != len(chain):
            continue
        edges = []
        graph_edge_count = 0
        for src, dst in zip(chain[:-1], chain[1:]):
            edge = by_pair.get((src, dst))
            if edge is not None:
                graph_edge_count += 1
                edges.append(edge)
            else:
                edges.append(_virtual_edge(src, dst))
        if graph_edge_count == len(edges):
            source = "graph_two_hop" if len(chain) >= 3 else "graph_direct"
        elif graph_edge_count > 0:
            source = "graph_plus_domain_template"
        else:
            source = "domain_template"
        edge_score = sum(_safe_float(edge.get("edge_confidence_v2")) for edge in edges) / max(1, len(edges))
        symptom_bonus = 0.05 if any(metric in symptoms for metric in chain[1:]) else 0.0
        impact_bonus = max(0.0, 0.05 - 0.008 * _impact_rank(chain[-1]))
        candidates.append(
            {
                "chain": chain,
                "edges": edges,
                "chain_source": source,
                "graph_score": min(1.0, edge_score + symptom_bonus + impact_bonus),
            }
        )
    return candidates


def _find_chain(root_metric: str, symptom_metrics: list[str], edges: pd.DataFrame) -> dict:
    by_src, by_pair, graph_metrics = _build_edge_indexes(edges)
    root = _canonical_metric(root_metric, graph_metrics)
    symptoms = _dedupe(_canonical_metric(metric, graph_metrics) for metric in symptom_metrics)
    symptoms = [metric for metric in symptoms if metric and metric != root]

    candidates = []

    for first in by_src.get(root, []):
        mid = str(first["dst_metric"])
        for second in by_src.get(mid, []):
            dst = str(second["dst_metric"])
            if dst == root or dst not in IMPACT_SET:
                continue
            symptom_bonus = 0.08 if mid in symptoms else 0.0
            impact_bonus = max(0.0, 0.06 - 0.01 * _impact_rank(dst))
            graph_score = (
                (_safe_float(first.get("edge_confidence_v2")) + _safe_float(second.get("edge_confidence_v2"))) / 2
                + symptom_bonus
                + impact_bonus
            )
            candidates.append(
                {
                    "chain": [root, mid, dst],
                    "edges": [first, second],
                    "chain_source": "graph_two_hop",
                    "graph_score": min(1.0, graph_score),
                }
            )

    for edge in by_src.get(root, []):
        dst = str(edge["dst_metric"])
        if dst == root or (dst not in IMPACT_SET and dst not in symptoms):
            continue
        symptom_bonus = 0.06 if dst in symptoms else 0.0
        impact_bonus = max(0.0, 0.04 - 0.008 * _impact_rank(dst))
        candidates.append(
            {
                "chain": [root, dst],
                "edges": [edge],
                "chain_source": "graph_direct",
                "graph_score": min(1.0, _safe_float(edge.get("edge_confidence_v2")) + symptom_bonus + impact_bonus),
            }
        )

    candidates.extend(_template_candidates(root, symptoms, by_pair))

    if root in IMPACT_SET:
        candidates.append(
            {
                "chain": [root],
                "edges": [],
                "chain_source": "root_equals_impact",
                "graph_score": 0.15,
            }
        )

    if candidates:
        return max(
            candidates,
            key=lambda item: (
                item["graph_score"] + SOURCE_BONUS.get(item["chain_source"], 0.0),
                len(item["edges"]),
                len(item["chain"]),
            ),
        )

    first_symptom = symptoms[0] if symptoms else ""
    impact = ""
    for metric in IMPACT_PRIORITY:
        if metric not in {root, first_symptom}:
            impact = metric
            break
    return {
        "chain": _dedupe([root_metric, first_symptom, impact]),
        "edges": [],
        "chain_source": "fallback_metric_rank_no_graph_path",
        "graph_score": 0.0,
    }


def _candidate_selection_score(candidate: dict, chain_info: dict, alpha: float) -> float:
    root_component = _clip01(candidate.get("score", 0.0))
    rank_prior = 1.0 / max(1.0, math.sqrt(_safe_float(candidate.get("rank", 1), 1)))
    root_component = max(root_component, 0.12 * rank_prior)
    evidence_component = _clip01(chain_info.get("graph_score", 0.0))
    source_bonus = SOURCE_BONUS.get(str(chain_info.get("chain_source")), 0.0)
    rank_penalty = 0.015 * max(0, int(candidate.get("rank", 1)) - 1)
    return alpha * root_component + (1.0 - alpha) * evidence_component + source_bonus - rank_penalty


def _choose_candidate(
    root_candidates: list[dict],
    chain_by_metric: dict,
    root_selection: str,
    alpha: float,
    strict_switch_guard_delta: float,
    strict_mpki_guard_delta: float,
    strict_policy: dict,
    pairwise_calibrator: dict,
) -> dict:
    if root_selection == "aerca_top1":
        candidate = root_candidates[0]
        metric_key = candidate["metric"]
        return {
            "candidate": candidate,
            "chain_info": chain_by_metric[metric_key],
            "candidate_selection_score": _candidate_selection_score(candidate, chain_by_metric[metric_key], alpha),
            "reranked_from_rank": candidate["rank"],
            "selection_basis": "aerca_top1",
        }

    if root_selection in {"strict_rerank", "hybrid_pairwise_rerank"}:
        top1 = root_candidates[0]
        scored = [
            (
                _safe_float(candidate.get("strict_candidate_score"), 0.0),
                -int(candidate.get("rank", 1)),
                candidate,
            )
            for candidate in root_candidates
        ]
        scored.sort(key=lambda item: item[:2], reverse=True)
        best_score, _, best_candidate = scored[0]
        score = best_score
        candidate = best_candidate
        top1_score = _safe_float(top1.get("strict_candidate_score"), 0.0)
        strict_margin = score - top1_score
        guard_reason = ""
        protected_roots = set(strict_policy.get("protected_top1_roots", sorted(HIGH_TRUST_TOP1_ROOTS)))
        switch_guard_delta = _safe_float(strict_policy.get("switch_guard_delta"), 0.0)
        protected_guard_delta = _safe_float(
            strict_policy.get("protected_switch_guard_delta"),
            strict_switch_guard_delta,
        )
        mpki_symptom_min = _safe_float(strict_policy.get("mpki_symptom_min"), 0.90)
        mpki_guard_delta = _safe_float(
            strict_policy.get("mpki_symptom_guard_delta"),
            strict_mpki_guard_delta,
        )
        if candidate.get("rank") != 1 and strict_margin < switch_guard_delta:
            candidate = top1
            score = top1_score
            guard_reason = "global_switch_guard"
        if (
            candidate.get("rank") != 1
            and top1["canonical_metric"] in protected_roots
            and strict_margin < protected_guard_delta
        ):
            candidate = top1
            score = top1_score
            guard_reason = "protected_top1_guard"
        if (
            candidate.get("rank") != 1
            and top1["canonical_metric"] == "mpki"
            and _safe_float(top1.get("symptom_alignment_score"), 0.0) >= mpki_symptom_min
            and strict_margin < mpki_guard_delta
        ):
            candidate = top1
            score = top1_score
            guard_reason = "mpki_symptom_guard"
        choice = {
            "candidate": candidate,
            "chain_info": chain_by_metric[candidate["metric"]],
            "candidate_selection_score": score,
            "reranked_from_rank": candidate["rank"],
            "selection_basis": "strict_no_event_graph_rerank",
            "strict_policy_name": strict_policy.get("name", "unnamed_strict_policy"),
            "strict_best_metric": best_candidate["metric"],
            "strict_best_rank": best_candidate["rank"],
            "strict_best_score": round(_safe_float(best_score), 6),
            "strict_top1_score": round(_safe_float(top1_score), 6),
            "strict_score_margin": round(_safe_float(strict_margin), 6),
            "strict_guard_reason": guard_reason,
        }
        if root_selection != "hybrid_pairwise_rerank":
            return choice

        choice.update(
            {
                "selection_basis": "hybrid_pairwise_no_event_graph_rerank",
                "pairwise_calibrator_name": pairwise_calibrator.get("name", ""),
                "pairwise_decision": "keep_strict_choice",
                "pairwise_best_metric": "",
                "pairwise_best_rank": "",
                "pairwise_best_probability": "",
                "pairwise_threshold": "",
            }
        )
        if not pairwise_calibrator:
            choice["pairwise_decision"] = "missing_calibrator_keep_strict"
            return choice
        if int(candidate.get("rank", 1)) != 1:
            choice["pairwise_decision"] = "strict_already_switched"
            return choice

        candidates = [item for item in root_candidates[1:] if "pairwise_switch_probability" in item]
        if not candidates:
            choice["pairwise_decision"] = "no_pairwise_candidate"
            return choice
        best = max(
            candidates,
            key=lambda item: (
                _safe_float(item.get("pairwise_switch_probability"), 0.0),
                -int(item.get("rank", 1)),
            ),
        )
        probability = _safe_float(best.get("pairwise_switch_probability"), 0.0)
        threshold = _safe_float(best.get("pairwise_switch_threshold"), pairwise_calibrator.get("threshold", 0.5))
        choice.update(
            {
                "pairwise_best_metric": best.get("metric", ""),
                "pairwise_best_rank": best.get("rank", ""),
                "pairwise_best_probability": round(probability, 6),
                "pairwise_threshold": round(threshold, 6),
            }
        )
        if not bool(best.get("pairwise_switch_allowed", False)):
            choice["pairwise_decision"] = "pair_not_allowed"
            return choice
        if probability < threshold:
            choice["pairwise_decision"] = "below_pairwise_threshold"
            return choice

        choice.update(
            {
                "candidate": best,
                "chain_info": chain_by_metric[best["metric"]],
                "candidate_selection_score": probability,
                "reranked_from_rank": best["rank"],
                "pairwise_decision": "pairwise_overlay_switch",
            }
        )
        return choice

    scored = []
    for candidate in root_candidates:
        chain_info = chain_by_metric[candidate["metric"]]
        scored.append(
            (
                _candidate_selection_score(candidate, chain_info, alpha),
                SOURCE_BONUS.get(chain_info["chain_source"], 0.0),
                -int(candidate.get("rank", 1)),
                candidate,
                chain_info,
            )
        )
    scored.sort(key=lambda item: item[:3], reverse=True)
    score, _, _, candidate, chain_info = scored[0]
    return {
        "candidate": candidate,
        "chain_info": chain_info,
        "candidate_selection_score": score,
        "reranked_from_rank": candidate["rank"],
        "selection_basis": "event_graph_evidence_rerank",
    }


def _chain_score(candidate: dict, chain_info: dict) -> float:
    root_component = _clip01(candidate.get("score", 0.0))
    evidence_component = _clip01(chain_info.get("graph_score", 0.0))
    source_bonus = SOURCE_BONUS.get(chain_info["chain_source"], 0.0)
    return round(min(1.0, 0.48 * root_component + 0.42 * evidence_component + source_bonus), 6)


def _chain_has_graph_edge(chain_info: dict) -> bool:
    return any(not bool(edge.get("edge_is_virtual", False)) for edge in chain_info.get("edges", []))


def _json_dump(path: Path, payload) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=str)
        handle.write("\n")


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, default=str))
            handle.write("\n")


def _candidate_contrast(root_candidates: list[dict], selected_root: dict, choice: dict, limit: int = 3) -> list[dict]:
    selected_metric = selected_root.get("metric", "")
    selected_score = _safe_float(selected_root.get("strict_candidate_score"), 0.0)
    ordered = sorted(
        root_candidates,
        key=lambda item: (
            _safe_float(item.get("strict_candidate_score"), 0.0),
            -int(item.get("rank", 1)),
        ),
        reverse=True,
    )
    contrast = []
    for candidate in ordered[:limit]:
        is_selected = candidate.get("metric") == selected_metric
        note = "selected"
        if not is_selected:
            note = "lower_strict_score"
        if choice.get("strict_guard_reason") and candidate.get("metric") == choice.get("strict_best_metric"):
            note = choice.get("strict_guard_reason")
        contrast.append(
            {
                "metric": candidate.get("metric", ""),
                "canonical_metric": candidate.get("canonical_metric", ""),
                "rank": int(candidate.get("rank", 0)),
                "selected": bool(is_selected),
                "strict_candidate_score": round(_safe_float(candidate.get("strict_candidate_score"), 0.0), 6),
                "delta_to_selected": round(_safe_float(candidate.get("strict_candidate_score"), 0.0) - selected_score, 6),
                "root_score": round(_safe_float(candidate.get("score"), 0.0), 6),
                "pyrca_score": round(_safe_float(candidate.get("pyrca_score"), 0.0), 6),
                "aerca_root_score": round(_safe_float(candidate.get("aerca_root_score"), 0.0), 6),
                "train_root_prior_score": round(_safe_float(candidate.get("train_root_prior_score"), 0.0), 6),
                "symptom_alignment_score": round(_safe_float(candidate.get("symptom_alignment_score"), 0.0), 6),
                "domain_explanation_score": round(_safe_float(candidate.get("domain_explanation_score"), 0.0), 6),
                "pairwise_switch_probability": candidate.get("pairwise_switch_probability", ""),
                "pairwise_switch_threshold": candidate.get("pairwise_switch_threshold", ""),
                "pairwise_switch_pair": candidate.get("pairwise_switch_pair", ""),
                "pairwise_switch_allowed": candidate.get("pairwise_switch_allowed", ""),
                "decision_note": note,
            }
        )
    return contrast


def _metric_observations(root_topk: list[dict], symptom_metrics: list[str], chain: list[str], time_info: dict) -> list[dict]:
    observations = []
    if root_topk:
        top = root_topk[0]
        observations.append(
            {
                "metric": top["metric"],
                "canonical_metric": top["canonical_metric"],
                "role": "selected_root",
                "rank": top["rank"],
                "score": top["score"],
                "root_time_step": time_info.get("root_time_step", ""),
                "relative_root_offset": time_info.get("relative_root_offset", ""),
                "source": top["source"],
            }
        )
    for metric in symptom_metrics:
        observations.append({"metric": metric, "canonical_metric": _canonical_metric(metric), "role": "upstream_symptom"})
    for metric in chain[1:]:
        observations.append({"metric": metric, "canonical_metric": _canonical_metric(metric), "role": "chain_node"})
    return observations


def _safe_mean(series: pd.Series) -> float:
    if series.empty:
        return 0.0
    return float(series.mean())


def _performance_summary(chain_df: pd.DataFrame, aerca: pd.DataFrame, selected: pd.DataFrame) -> dict:
    ok = chain_df[chain_df["chain_status"] == "ok"].copy()
    out = {
        "selected_events": int(len(selected)),
        "events_with_chain": int(len(ok)),
        "events_without_chain": int((chain_df["chain_status"] != "ok").sum()),
        "chain_status_counts": chain_df["chain_status"].value_counts(dropna=False).to_dict(),
        "chain_source_counts": ok["chain_source"].value_counts(dropna=False).to_dict() if not ok.empty else {},
        "mean_chain_length": round(_safe_mean(ok["chain_length"]), 6) if not ok.empty else 0.0,
        "graph_supported_chain_rate": round(_safe_mean(ok["has_real_graph_edge"].astype(float)), 6) if not ok.empty else 0.0,
        "non_fallback_chain_rate": round(
            _safe_mean((ok["chain_source"] != "fallback_metric_rank_no_graph_path").astype(float)), 6
        )
        if not ok.empty
        else 0.0,
        "two_hop_or_longer_rate": round(_safe_mean((ok["chain_length"] >= 3).astype(float)), 6) if not ok.empty else 0.0,
        "domain_template_edge_rate": round(_safe_mean(ok["has_virtual_template_edge"].astype(float)), 6)
        if not ok.empty
        else 0.0,
    }
    if not ok.empty and "root_metric" in ok.columns:
        chosen = ok["chosen_root_canonical"].astype(str)
        truth = ok["true_root_canonical"].astype(str)
        aerca_top1 = ok["aerca_top1_canonical"].astype(str) if "aerca_top1_canonical" in ok.columns else chosen
        aerca_top1_hit = aerca_top1 == truth
        chosen_hit = chosen == truth
        out.update(
            {
                "aerca_top1_hit_at_1_on_chained_events": round(float(aerca_top1_hit.mean()), 6),
                "chosen_root_hit_at_1": round(float(chosen_hit.mean()), 6),
                "true_root_in_selected_chain_rate": round(
                    float(ok.apply(lambda row: row["true_root_canonical"] in str(row["evidence_chain"]).split(" -> "), axis=1).mean()),
                    6,
                ),
                "reranked_event_rate": round(float((ok["chosen_root_rank"].astype(int) != 1).mean()), 6),
                "rerank_improved_events": int((~aerca_top1_hit & chosen_hit).sum()),
                "rerank_worsened_events": int((aerca_top1_hit & ~chosen_hit).sum()),
                "rerank_net_gain_events": int((~aerca_top1_hit & chosen_hit).sum() - (aerca_top1_hit & ~chosen_hit).sum()),
            }
        )
        by_type = {}
        for root_type, group in ok.groupby("root_type"):
            group_aerca_top1_hit = group["aerca_top1_canonical"].astype(str) == group["true_root_canonical"].astype(str)
            group_chosen_hit = group["chosen_root_canonical"].astype(str) == group["true_root_canonical"].astype(str)
            by_type[str(root_type)] = {
                "events": int(len(group)),
                "aerca_top1_hit_at_1": round(float(group_aerca_top1_hit.mean()), 6),
                "chosen_root_hit_at_1": round(float(group_chosen_hit.mean()), 6),
                "graph_supported_chain_rate": round(float(group["has_real_graph_edge"].astype(float).mean()), 6),
                "non_fallback_chain_rate": round(
                    float((group["chain_source"] != "fallback_metric_rank_no_graph_path").astype(float).mean()), 6
                ),
                "rerank_improved_events": int((~group_aerca_top1_hit & group_chosen_hit).sum()),
                "rerank_worsened_events": int((group_aerca_top1_hit & ~group_chosen_hit).sum()),
            }
        out["by_root_type"] = by_type

    if not aerca.empty:
        aerca_ok = aerca[aerca["status"] == "ok"].copy()
        if not aerca_ok.empty:
            out["input_aerca_metrics"] = {
                "evaluated_events": int(len(aerca_ok)),
                "hit_at_1": round(float(aerca_ok["after_hit_at_1"].mean()), 6),
                "hit_at_3": round(float(aerca_ok["after_hit_at_3"].mean()), 6),
                "hit_at_5": round(float(aerca_ok["after_hit_at_5"].mean()), 6),
                "mrr": round(float(aerca_ok["after_mrr"].mean()), 6),
                "ndcg_at_5": round(float(aerca_ok["after_ndcg_at_5"].mean()), 6),
            }
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-name", default="hgb")
    parser.add_argument("--split", default="test")
    parser.add_argument("--event-limit", type=int, default=0, help="0 means all selected events.")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--symptom-top-k", type=int, default=5)
    parser.add_argument(
        "--root-selection",
        choices=["aerca_top1", "strict_rerank", "hybrid_pairwise_rerank", "evidence_rerank"],
        default="hybrid_pairwise_rerank",
        help=(
            "aerca_top1 preserves AERCA Top-1; strict_rerank avoids current-event graph evidence; "
            "hybrid_pairwise_rerank adds a validation-trained no-graph pairwise overlay; "
            "evidence_rerank is a graph-assisted diagnostic/optional reranker."
        ),
    )
    parser.add_argument(
        "--selection-alpha",
        type=float,
        default=0.35,
        help="Evidence rerank weight for upstream root score; lower values trust graph evidence more.",
    )
    parser.add_argument(
        "--strict-switch-guard-delta",
        type=float,
        default=0.12,
        help="Minimum strict-score advantage needed to override high-trust AERCA Top-1 roots.",
    )
    parser.add_argument(
        "--strict-mpki-guard-delta",
        type=float,
        default=0.03,
        help="Minimum strict-score advantage needed to override an MPKI Top-1 with strong symptom support.",
    )
    parser.add_argument("--unified-input", type=Path, default=DEFAULT_UNIFIED_INPUT)
    parser.add_argument("--pyrca-topk", type=Path, default=DEFAULT_PYRCA_TOPK)
    parser.add_argument("--aerca-topk", type=Path, default=DEFAULT_AERCA_TOPK)
    parser.add_argument("--aerca-scores", type=Path, default=DEFAULT_AERCA_SCORES)
    parser.add_argument("--aerca-time-steps", type=Path, default=DEFAULT_AERCA_TIME_STEPS)
    parser.add_argument("--graph-edges", type=Path, default=DEFAULT_GRAPH_EDGES)
    parser.add_argument("--events", type=Path, default=DEFAULT_EVENTS)
    parser.add_argument("--prior-split", default="train")
    parser.add_argument(
        "--strict-policy-json",
        type=Path,
        default=None,
        help="Optional strict rerank policy JSON. If omitted, the built-in round2 validation-selected policy is used.",
    )
    parser.add_argument(
        "--pairwise-calibrator-json",
        type=Path,
        default=None,
        help="Optional pairwise calibrator JSON for hybrid_pairwise_rerank.",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    started = time.perf_counter()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    strict_policy = _load_strict_policy(args.strict_policy_json, args)
    pairwise_calibrator = _load_pairwise_calibrator(args.pairwise_calibrator_json, args.root_selection)

    unified = _load_event_table(args.unified_input, model_name=args.model_name, split=args.split)
    pyrca = _load_optional_table(args.pyrca_topk, model_name=args.model_name, split=args.split)
    aerca = _load_optional_table(args.aerca_topk, model_name=args.model_name, split=args.split)
    selected = _select_events(unified, aerca, pyrca, args.event_limit)

    event_ids = selected["event_id"].astype(str).tolist()
    graph_edges = _read_graph_edges(args.graph_edges, event_ids)
    edges_by_event = {event_id: frame.copy() for event_id, frame in graph_edges.groupby("event_id")}
    aerca_by_event = _row_map(aerca)
    pyrca_by_event = _row_map(pyrca)
    score_details = _load_score_details(args.aerca_scores)
    time_steps = _load_time_steps(args.aerca_time_steps)
    train_metric_priors = _load_train_metric_priors(args.events, args.prior_split)

    chain_rows = []
    graph_rows = []
    foundroot_records = []
    score_payload = {}

    for row in selected.to_dict(orient="records"):
        event_id = str(row["event_id"])
        node_id = str(row["node_id"])
        root_candidates = _root_candidates_for_event(event_id, aerca_by_event, pyrca_by_event, score_details)[: args.top_k]
        symptom_metrics = _split_metrics(row.get("predicted_top_metrics"))[: args.symptom_top_k]
        event_edges = edges_by_event.get(event_id, pd.DataFrame(columns=EDGE_COLUMNS))

        selected_edge_keys = set()
        if not root_candidates:
            chain_rows.append(
                {
                    "event_id": event_id,
                    "node_id": node_id,
                    "split": row.get("split", ""),
                    "model_name": args.model_name,
                    "root_type": row.get("root_type", ""),
                    "root_metric": row.get("root_metric", ""),
                    "true_root_canonical": _canonical_metric(row.get("root_metric", "")),
                    "aerca_top1_metric": "",
                    "aerca_top1_canonical": "",
                    "chosen_root_metric": "",
                    "chosen_root_canonical": "",
                    "chosen_root_rank": "",
                    "chosen_root_score": "",
                    "chosen_root_source": "",
                    "root_selection": args.root_selection,
                    "evidence_chain": "",
                    "chain_length": 0,
                    "chain_score": 0.0,
                    "graph_score": 0.0,
                    "candidate_selection_score": 0.0,
                    "chain_source": "no_root_candidate",
                    "edge_confidences": "",
                    "symptom_metrics": "|".join(symptom_metrics),
                    "has_real_graph_edge": False,
                    "has_virtual_template_edge": False,
                    "root_time_step": "",
                    "relative_root_offset": "",
                    "chain_status": "skipped_no_root_candidate",
                }
            )
            continue

        chain_by_metric = {
            candidate["metric"]: _find_chain(candidate["metric"], symptom_metrics, event_edges)
            for candidate in root_candidates
        }
        _attach_time_details(root_candidates, event_id, time_steps)
        _enrich_strict_candidate_scores(root_candidates, symptom_metrics, train_metric_priors, strict_policy)
        _attach_pairwise_probabilities(root_candidates, pairwise_calibrator)
        choice = _choose_candidate(
            root_candidates,
            chain_by_metric,
            args.root_selection,
            args.selection_alpha,
            args.strict_switch_guard_delta,
            args.strict_mpki_guard_delta,
            strict_policy,
            pairwise_calibrator,
        )
        root = choice["candidate"]
        chain_info = choice["chain_info"]
        chain = chain_info["chain"]
        edge_evidence = [_edge_record(edge, in_selected_chain=True) for edge in chain_info["edges"]]
        selected_edge_keys = {_edge_key(edge) for edge in chain_info["edges"] if not bool(edge.get("edge_is_virtual", False))}
        time_info = time_steps.get((event_id, root["metric"]), time_steps.get((event_id, root["canonical_metric"]), {}))
        has_virtual = any(bool(edge.get("edge_is_virtual", False)) for edge in chain_info["edges"])
        has_graph = _chain_has_graph_edge(chain_info)
        chain_score = _chain_score(root, chain_info)

        root_topk = []
        for candidate in root_candidates:
            item = dict(candidate)
            item["chain_source"] = chain_by_metric[candidate["metric"]]["chain_source"]
            item["graph_score"] = round(_safe_float(chain_by_metric[candidate["metric"]]["graph_score"]), 6)
            item["graph_candidate_selection_score"] = round(
                _candidate_selection_score(candidate, chain_by_metric[candidate["metric"]], args.selection_alpha), 6
            )
            item["candidate_selection_score"] = (
                round(_safe_float(candidate.get("strict_candidate_score")), 6)
                if args.root_selection in {"strict_rerank", "hybrid_pairwise_rerank"}
                else item["graph_candidate_selection_score"]
            )
            root_topk.append(item)
        candidate_contrast = _candidate_contrast(root_candidates, root, choice)

        chain_rows.append(
            {
                "event_id": event_id,
                "node_id": node_id,
                "split": row.get("split", ""),
                "model_name": args.model_name,
                "root_type": row.get("root_type", ""),
                "root_metric": row.get("root_metric", ""),
                "true_root_canonical": _canonical_metric(row.get("root_metric", "")),
                "aerca_top1_metric": root_candidates[0]["metric"],
                "aerca_top1_canonical": root_candidates[0]["canonical_metric"],
                "chosen_root_metric": root["metric"],
                "chosen_root_canonical": root["canonical_metric"],
                "chosen_root_rank": root["rank"],
                "chosen_root_score": root["score"],
                "chosen_root_source": root["source"],
                "root_selection": args.root_selection,
                "evidence_chain": " -> ".join(chain),
                "chain_length": len(chain),
                "chain_score": chain_score,
                "graph_score": round(_safe_float(chain_info["graph_score"]), 6),
                "candidate_selection_score": round(_safe_float(choice["candidate_selection_score"]), 6),
                "selection_basis": choice.get("selection_basis", ""),
                "strict_policy_name": choice.get("strict_policy_name", ""),
                "strict_best_metric": choice.get("strict_best_metric", ""),
                "strict_best_rank": choice.get("strict_best_rank", ""),
                "strict_best_score": choice.get("strict_best_score", ""),
                "strict_top1_score": choice.get("strict_top1_score", ""),
                "strict_score_margin": choice.get("strict_score_margin", ""),
                "strict_guard_reason": choice.get("strict_guard_reason", ""),
                "pairwise_calibrator_name": choice.get("pairwise_calibrator_name", ""),
                "pairwise_decision": choice.get("pairwise_decision", ""),
                "pairwise_best_metric": choice.get("pairwise_best_metric", ""),
                "pairwise_best_rank": choice.get("pairwise_best_rank", ""),
                "pairwise_best_probability": choice.get("pairwise_best_probability", ""),
                "pairwise_threshold": choice.get("pairwise_threshold", ""),
                "candidate_contrast_json": json.dumps(candidate_contrast, ensure_ascii=False),
                "chain_source": chain_info["chain_source"],
                "edge_confidences": "|".join(str(round(item["edge_confidence_v2"], 6)) for item in edge_evidence),
                "symptom_metrics": "|".join(symptom_metrics),
                "has_real_graph_edge": bool(has_graph),
                "has_virtual_template_edge": bool(has_virtual),
                "root_time_step": time_info.get("root_time_step", ""),
                "relative_root_offset": time_info.get("relative_root_offset", ""),
                "chain_status": "ok",
            }
        )

        score_payload[event_id] = {
            "chain_score": chain_score,
            "graph_score": round(_safe_float(chain_info["graph_score"]), 6),
            "chain_source": chain_info["chain_source"],
            "selected_root": root,
            "root_metric_topk": root_topk,
            "candidate_contrast": candidate_contrast,
            "root_selection": args.root_selection,
            "selection_details": {
                key: value
                for key, value in choice.items()
                if key
                not in {
                    "candidate",
                    "chain_info",
                }
            },
        }

        foundroot_records.append(
            {
                "incident_id": event_id,
                "node_id": node_id,
                "time_range": {"start_time": row.get("start_time"), "end_time": row.get("end_time")},
                "model_name": args.model_name,
                "root_selection": args.root_selection,
                "root_metric_topk": root_topk,
                "candidate_contrast": candidate_contrast,
                "selection_details": score_payload[event_id]["selection_details"],
                "selected_root_metric": root["metric"],
                "evidence_chain": chain,
                "edge_evidence": edge_evidence,
                "metric_observations": _metric_observations([root], symptom_metrics, chain, time_info),
                "module_trace": ["HGB", "PyRCA", "AERCA", "CoE"],
                "notes": [
                    "Dataset, FirstModule, SecondModule and ThirdModule are read-only inputs for this run.",
                    "AMTrace label root_metric/root_type is used only for evaluation columns, not for chain construction.",
                    "If root_selection=strict_rerank, current-event graph edges are not used for root selection.",
                    "If root_selection=evidence_rerank, the event graph can influence the selected CoE root.",
                ],
            }
        )

        for edge in event_edges.to_dict(orient="records"):
            graph_rows.append(
                {
                    "event_id": event_id,
                    "node_id": node_id,
                    "src_metric": edge["src_metric"],
                    "dst_metric": edge["dst_metric"],
                    "edge_confidence_v2": edge.get("edge_confidence_v2", ""),
                    "edge_quality": edge.get("edge_quality", ""),
                    "edge_type": edge.get("edge_type", ""),
                    "lag_window": edge.get("lag_window", ""),
                    "edge_supported_by_temporal_order": edge.get("edge_supported_by_temporal_order", ""),
                    "edge_supported_by_corr": edge.get("edge_supported_by_corr", ""),
                    "edge_in_selected_chain": _edge_key(edge) in selected_edge_keys,
                }
            )

    chain_df = pd.DataFrame(chain_rows)
    graph_df = pd.DataFrame(graph_rows)
    performance = _performance_summary(chain_df, aerca, selected)

    evidence_path = output_dir / "coe_evidence_chains.csv"
    graph_path = output_dir / "coe_event_graph_edges.csv"
    scores_path = output_dir / "coe_chain_scores.json"
    foundroot_path = output_dir / "foundroot_evidence_input.jsonl"
    metadata_path = output_dir / "metadata.json"
    performance_path = output_dir / "coe_performance_summary.json"

    chain_df.to_csv(evidence_path, index=False)
    graph_df.to_csv(graph_path, index=False)
    _json_dump(scores_path, score_payload)
    _write_jsonl(foundroot_path, foundroot_records)
    _json_dump(performance_path, performance)

    graph_evidence_sample = ""
    if not graph_edges.empty and "evidence" in graph_edges.columns:
        sample = graph_edges["evidence"].dropna().astype(str)
        if not sample.empty:
            graph_evidence_sample = sample.iloc[0]

    metadata = {
        "stage": "fourth_module_coe_evidence_chain",
        "created_at": _now(),
        "model_name": args.model_name,
        "split": args.split,
        "event_limit": args.event_limit,
        "root_selection": args.root_selection,
        "selection_alpha": args.selection_alpha,
        "strict_switch_guard_delta": args.strict_switch_guard_delta,
        "strict_mpki_guard_delta": args.strict_mpki_guard_delta,
        "strict_policy_json": str(args.strict_policy_json) if args.strict_policy_json else "",
        "strict_policy": strict_policy,
        "pairwise_calibrator_json": str(args.pairwise_calibrator_json or DEFAULT_PAIRWISE_CALIBRATOR)
        if args.root_selection == "hybrid_pairwise_rerank"
        else "",
        "pairwise_calibrator": pairwise_calibrator,
        "prior_split": args.prior_split,
        "runtime_seconds": round(time.perf_counter() - started, 6),
        "performance": performance,
        "created_outputs": {
            "coe_evidence_chains": str(evidence_path),
            "coe_event_graph_edges": str(graph_path),
            "coe_chain_scores": str(scores_path),
            "foundroot_evidence_input": str(foundroot_path),
            "coe_performance_summary": str(performance_path),
            "metadata": str(metadata_path),
        },
        "inputs": {
            "unified_event_inputs": str(args.unified_input),
            "pyrca_root_metric_topk": str(args.pyrca_topk),
            "aerca_root_metric_topk_final": str(args.aerca_topk),
            "aerca_root_scores": str(args.aerca_scores),
            "aerca_root_time_steps": str(args.aerca_time_steps),
            "amtrace_graph_edges": str(args.graph_edges),
            "amtrace_events_for_train_priors": str(args.events),
        },
        "input_rows": {
            "unified": int(len(unified)),
            "pyrca": int(len(pyrca)),
            "aerca": int(len(aerca)),
            "selected": int(len(selected)),
            "graph_edges_for_selected": int(len(graph_edges)),
        },
        "method_notes": [
            "The default aerca_top1 mode preserves the third module root ranking and only constructs CoE evidence.",
            "Graph direct edges are treated as valid AMTrace evidence chains, because the dataset graph is mostly one-hop root-to-impact supervision.",
            "Two-hop graph chains and domain-template extensions are preferred when available.",
            "The strict_rerank mode reselects the CoE root without using current-event graph support.",
            "Strict reranking uses AERCA/PyRCA candidate scores, root time offsets, HGB symptom alignment, fixed domain-template symptom explanation, and train-split root-metric priors.",
            "Round2 strict policy is validation-selected and records candidate_contrast_json for TopK root comparison.",
            "The hybrid_pairwise_rerank mode keeps the strict result as base and applies a validation-trained pairwise TopK-to-Top1 overlay without current-event graph evidence.",
            "The evidence_rerank mode can reselect the CoE root from AERCA/PyRCA TopK using graph/template support.",
        ],
        "leakage_caution": {
            "graph_edges_are_label_consistent_templates": "final_root_metric=" in graph_evidence_sample,
            "current_event_graph_used_for_root_selection": args.root_selection == "evidence_rerank",
            "reason": (
                "The AMTrace v2 graph edges were regenerated from audited event labels. "
                "Using graph support to rerank root candidates can therefore inflate label-based RCA metrics."
            ),
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
    }
    _json_dump(metadata_path, metadata)
    print(json.dumps(metadata, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
