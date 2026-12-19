#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fifth-stage FoundRoot reporter for the frozen AMTrace RCA pipeline.

This script treats AMTrace and modules 1-4 as read-only inputs. It writes only
under the requested FifthModule output directory.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd


MODULE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
FOURTH_DEFAULT_DIR = (
    REPO_ROOT
    / "models"
    / "FourthModule"
    / "coe_evidence_chain"
    / "outputs"
    / "final_round2_hybrid_pairwise_v1"
)

DEFAULT_INPUT_JSONL = FOURTH_DEFAULT_DIR / "foundroot_evidence_input.jsonl"
DEFAULT_COE_CHAINS = FOURTH_DEFAULT_DIR / "coe_evidence_chains.csv"
DEFAULT_COE_SUMMARY = FOURTH_DEFAULT_DIR / "coe_performance_summary.json"
DEFAULT_OUTPUT_DIR = MODULE_ROOT / "outputs" / "final_round2_clean_adjudication_compact_v1"

DEFAULT_MODEL_ID = "xiezhe22/FoundRoot-14B"
HF_MIRROR_ENDPOINT = "https://hf-mirror.com"

MODULE_TRACE = ["HGB", "PyRCA", "AERCA", "CoE", "FoundRoot-14B reporter"]
KNOWN_METRICS = {
    "freq_ratio",
    "mpki",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "socket_latency_skew",
    "socket_bw_skew",
    "cpi",
    "ipc",
    "llc_misses_sum",
    "mem_latency_max_ns",
    "mem_read_bw_sum_mibs",
    "mem_write_bw_sum_mibs",
    "batch_ratio",
    "uncore_sample_rows",
    "num_container_total",
    "num_container_cpushare",
    "pod_cpu_spec_sum",
    "ref_cycles_sum",
    "instructions_sum",
}


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S %z")


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    try:
        blank = pd.isna(value)
        if isinstance(blank, bool) and blank:
            return True
    except (TypeError, ValueError):
        pass
    return str(value).strip() == "" or str(value).strip().lower() == "nan"


def safe_float(value: Any, default: float | None = None) -> float | None:
    if is_blank(value):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def safe_round(value: Any, ndigits: int = 4, default: float | None = None) -> float | None:
    number = safe_float(value, default=default)
    return round(number, ndigits) if number is not None else default


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=str)
        handle.write("\n")


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, default=str))
            handle.write("\n")


def read_jsonl(path: Path, event_limit: int = 0) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
            if event_limit and len(records) >= event_limit:
                break
    return records


def split_chain(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if not is_blank(item)]
    if is_blank(value):
        return []
    if "->" in str(value):
        return [item.strip() for item in str(value).split("->") if item.strip()]
    return [item.strip() for item in str(value).split("|") if item.strip()]


def chain_text(chain: list[str]) -> str:
    return " -> ".join(chain) if chain else "N/A"


def metric_name_set(payload: dict[str, Any]) -> set[str]:
    metrics: set[str] = set()
    for item in payload.get("root_metric_topk") or []:
        for key in ("metric", "canonical_metric"):
            value = item.get(key)
            if not is_blank(value):
                metrics.add(str(value))
    for item in payload.get("metric_observations") or []:
        for key in ("metric", "canonical_metric"):
            value = item.get(key)
            if not is_blank(value):
                metrics.add(str(value))
    for item in payload.get("evidence_chain") or []:
        if not is_blank(item):
            metrics.add(str(item))
    for edge in payload.get("edge_evidence") or []:
        for key in ("src_metric", "dst_metric"):
            value = edge.get(key)
            if not is_blank(value):
                metrics.add(str(value))
    return metrics


def evidence_term_set(payload: dict[str, Any]) -> set[str]:
    terms: set[str] = set()
    for key in (
        "edge_evidence",
        "evidence_chain",
        "foundroot_rerank",
        "incident_id",
        "known_metric_names",
        "metric_observations",
        "model_name",
        "module_trace",
        "node_id",
        "clean_adjudication",
        "root_metric_topk",
        "root_selection",
        "selected_root_metric",
        "time_range",
        "upstream_evidence_chain",
        "upstream_selected_root_metric",
    ):
        terms.add(key)
    for item in payload.get("root_metric_topk") or []:
        terms.update(str(key) for key in item.keys())
        for key in ("source", "chain_source"):
            value = item.get(key)
            if not is_blank(value):
                terms.add(str(value))
        for value in item.values():
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,}", value):
                terms.add(value)
    for edge in payload.get("edge_evidence") or []:
        terms.update(str(key) for key in edge.keys())
        for key in ("edge_type", "edge_quality"):
            value = edge.get(key)
            if not is_blank(value):
                terms.add(str(value))
        for value in edge.values():
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,}", value):
                terms.add(value)
    for observation in payload.get("metric_observations") or []:
        terms.update(str(key) for key in observation.keys())
        for value in observation.values():
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,}", value):
                terms.add(value)
    for key in (payload.get("foundroot_rerank") or {}).keys():
        terms.add(str(key))
    for value in (payload.get("foundroot_rerank") or {}).values():
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,}", value):
            terms.add(value)
    adjudication = payload.get("clean_adjudication") or {}
    for key in adjudication.keys():
        terms.add(str(key))
    for value in adjudication.values():
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,}", value):
            terms.add(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,}", item):
                    terms.add(item)
        elif isinstance(value, dict):
            terms.update(str(key) for key in value.keys())
    for value in payload.get("module_trace") or []:
        if not is_blank(value):
            terms.add(str(value))
    for key in ("root_selection", "model_name"):
        value = payload.get(key)
        if not is_blank(value):
            terms.add(str(value))
    return terms


def load_coe_truth(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    data = pd.read_csv(path, dtype={"event_id": "string"})
    out: dict[str, dict[str, Any]] = {}
    for row in data.to_dict(orient="records"):
        event_id = str(row.get("event_id", "")).strip()
        if event_id:
            out[event_id] = row
    return out


def coe_truth_for(event_id: str, coe_rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    row = coe_rows.get(event_id, {})
    return {
        "root_type": row.get("root_type", ""),
        "root_metric": row.get("root_metric", ""),
        "true_root_canonical": row.get("true_root_canonical", ""),
        "coe_chosen_root": row.get("chosen_root_canonical", ""),
        "chain_status": row.get("chain_status", ""),
    }


def compact_topk(root_topk: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for rank, item in enumerate(root_topk[:top_k], start=1):
        compact.append(
            {
                "evidence_id": f"T{rank}",
                "rank": int(item.get("rank", rank) or rank),
                "metric": item.get("metric", ""),
                "canonical_metric": item.get("canonical_metric", item.get("metric", "")),
                "score": safe_round(item.get("score"), 6, 0.0),
                "source": item.get("source", ""),
                "pyrca_rank": item.get("pyrca_rank", ""),
                "final_root_score": safe_round(item.get("final_root_score"), 6, None),
                "residual_score": safe_round(item.get("residual_score"), 4, None),
                "deviation_score": safe_round(item.get("deviation_score"), 4, None),
                "early_score": safe_round(item.get("early_score"), 4, None),
                "chain_source": item.get("chain_source", ""),
                "candidate_selection_score": safe_round(item.get("candidate_selection_score"), 6, None),
            }
        )
    return compact


def compact_edges(edges: list[dict[str, Any]], max_edges: int = 4) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for edge_id, edge in enumerate(edges[:max_edges], start=1):
        out.append(
            {
                "evidence_id": f"E{edge_id}",
                "src_metric": edge.get("src_metric", ""),
                "dst_metric": edge.get("dst_metric", ""),
                "edge_type": edge.get("edge_type", ""),
                "edge_quality": edge.get("edge_quality", ""),
                "edge_confidence_v2": safe_round(edge.get("edge_confidence_v2"), 6, 0.0),
                "edge_is_virtual": bool(edge.get("edge_is_virtual", False)),
                "lag_window": edge.get("lag_window", ""),
                "supported_by_temporal_order": edge.get("edge_supported_by_temporal_order", ""),
                "supported_by_corr": edge.get("edge_supported_by_corr", ""),
            }
        )
    return out


def compact_observations(observations: list[dict[str, Any]], max_observations: int = 8) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for obs in observations:
        metric = str(obs.get("metric", "")).strip()
        role = str(obs.get("role", "")).strip()
        if not metric:
            continue
        key = (metric, role)
        if key in seen:
            continue
        seen.add(key)
        evidence_id = f"O{len(out) + 1}"
        out.append(
            {
                "evidence_id": evidence_id,
                "metric": metric,
                "canonical_metric": obs.get("canonical_metric", metric),
                "role": role,
                "rank": obs.get("rank", ""),
                "score": safe_round(obs.get("score"), 6, None),
                "root_time_step": obs.get("root_time_step", ""),
                "relative_root_offset": obs.get("relative_root_offset", ""),
            }
        )
        if len(out) >= max_observations:
            break
    return out


def candidate_metric(candidate: dict[str, Any]) -> str:
    return str(candidate.get("canonical_metric") or candidate.get("metric") or "").strip()


def candidate_for_metric(root_topk: list[dict[str, Any]], metric: Any) -> dict[str, Any]:
    target = str(metric).strip()
    for candidate in root_topk:
        if target in {
            str(candidate.get("metric", "")).strip(),
            str(candidate.get("canonical_metric", candidate.get("metric", ""))).strip(),
        }:
            return candidate
    return {}


def candidate_score(candidate: dict[str, Any], key: str = "candidate_selection_score") -> float:
    return safe_float(candidate.get(key), safe_float(candidate.get("score"), 0.0)) or 0.0


def candidate_rank(candidate: dict[str, Any]) -> int:
    rank = candidate.get("rank", 99)
    try:
        return int(float(rank))
    except (TypeError, ValueError):
        return 99


def metric_edge_support(metric: Any, edges: list[dict[str, Any]]) -> dict[str, Any]:
    name = str(metric).strip()
    related = [
        edge
        for edge in edges
        if name in {str(edge.get("src_metric", "")).strip(), str(edge.get("dst_metric", "")).strip()}
    ]
    real_count = sum(1 for edge in related if not edge.get("edge_is_virtual"))
    virtual_count = sum(1 for edge in related if edge.get("edge_is_virtual"))
    return {
        "related_edge_count": len(related),
        "real_edge_count": real_count,
        "virtual_edge_count": virtual_count,
        "has_real_edge_support": real_count > 0,
    }


def build_clean_adjudication(
    selected_root: Any,
    root_topk: list[dict[str, Any]],
    chain: list[str],
    edges: list[dict[str, Any]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    selected = str(selected_root or "").strip()
    selected_candidate = candidate_for_metric(root_topk, selected)
    top1_candidate = root_topk[0] if root_topk else {}
    selected_rank = candidate_rank(selected_candidate)
    selected_selection_score = candidate_score(selected_candidate, "candidate_selection_score")
    selected_root_score = candidate_score(selected_candidate, "score")
    top1_selection_score = candidate_score(top1_candidate, "candidate_selection_score")
    top1_metric = candidate_metric(top1_candidate)
    selected_support = metric_edge_support(selected, edges)

    risk_score = 0.0
    risk_flags: list[str] = []
    if not selected_candidate:
        risk_score += 0.30
        risk_flags.append("selected_missing_from_topk")
    if selected_rank > 1:
        risk_score += 0.25
        risk_flags.append("selected_not_top1")
    if str(selected_candidate.get("chain_source", "")) == "domain_template":
        risk_score += 0.18
        risk_flags.append("selected_domain_template")
    if not selected_support["has_real_edge_support"]:
        risk_score += 0.16
        risk_flags.append("selected_no_real_edge_support")
    if selected_support["virtual_edge_count"] >= 2:
        risk_score += 0.08
        risk_flags.append("multi_virtual_edges")
    if selected_selection_score < args.clean_uncertain_low_selection_score:
        risk_score += 0.12
        risk_flags.append("low_candidate_selection_score")
    if selected_root_score < args.clean_uncertain_low_root_score:
        risk_score += 0.10
        risk_flags.append("low_final_root_score")
    if selected_rank > 1 and top1_selection_score >= selected_selection_score - args.clean_uncertain_top1_margin:
        risk_score += 0.15
        risk_flags.append("top1_competitive_or_higher")
    if len(chain) <= 1:
        risk_score += 0.10
        risk_flags.append("single_node_chain")
    if len(root_topk) >= 2:
        second_selection_score = candidate_score(root_topk[1], "candidate_selection_score")
        if abs(top1_selection_score - second_selection_score) < args.clean_uncertain_top1_margin:
            risk_score += 0.05
            risk_flags.append("top2_close_candidate_score")

    decision_type = "uncertain" if risk_score >= args.clean_uncertain_threshold else "keep"
    reason_matrix = []
    for candidate in root_topk:
        metric = candidate_metric(candidate)
        support = metric_edge_support(metric, edges)
        reason_matrix.append(
            {
                "metric": metric,
                "rank": candidate.get("rank", ""),
                "is_selected": metric == selected,
                "score": candidate.get("score"),
                "candidate_selection_score": candidate.get("candidate_selection_score"),
                "chain_source": candidate.get("chain_source", ""),
                "source": candidate.get("source", ""),
                "pyrca_rank": candidate.get("pyrca_rank", ""),
                "edge_support": support,
            }
        )
    return {
        "evidence_id": "A1",
        "mode": "clean_freeze",
        "decision_type": decision_type,
        "risk_score": round(risk_score, 6),
        "risk_threshold": args.clean_uncertain_threshold,
        "risk_flags": risk_flags,
        "selected_root_metric": selected,
        "top1_metric": top1_metric,
        "selected_rank": selected_candidate.get("rank", ""),
        "selected_candidate_selection_score": safe_round(selected_selection_score, 6, 0.0),
        "top1_candidate_selection_score": safe_round(top1_selection_score, 6, 0.0),
        "top1_minus_selected_selection_score": safe_round(top1_selection_score - selected_selection_score, 6, 0.0),
        "selected_chain_source": selected_candidate.get("chain_source", ""),
        "top1_chain_source": top1_candidate.get("chain_source", ""),
        "selected_edge_support": selected_support,
        "reason_matrix": reason_matrix,
        "changes_root": False,
        "note": "Clean adjudication marks review risk only; it never changes selected_root_metric.",
    }


def rerank_root_metric(
    upstream_root: Any,
    root_topk: list[dict[str, Any]],
    args: argparse.Namespace,
) -> tuple[Any, dict[str, Any]]:
    decision = {
        "evidence_id": "R1",
        "mode": args.root_rerank_mode,
        "changed": False,
        "upstream_selected_root_metric": upstream_root,
        "selected_root_metric": upstream_root,
        "reason": "disabled",
    }
    if args.root_rerank_mode == "none" or not root_topk:
        return upstream_root, decision
    top = root_topk[0]
    top_metric = top.get("canonical_metric") or top.get("metric") or upstream_root
    top_score = safe_float(top.get("candidate_selection_score"), safe_float(top.get("score"), 0.0)) or 0.0
    top_chain_source = str(top.get("chain_source", ""))
    decision.update(
        {
            "upstream_selected_root_metric": upstream_root,
            "top1_metric": top_metric,
            "top1_candidate_selection_score": top_score,
            "top1_chain_source": top_chain_source,
            "threshold": args.root_rerank_margin,
            "reason": "kept_top1",
        }
    )
    if (
        args.root_rerank_mode in {"graph_direct_margin", "graph_direct_prefer"}
        and top_chain_source == "graph_direct"
        and str(top_metric) != str(upstream_root)
    ):
        decision.update(
            {
                "changed": True,
                "selected_root_metric": top_metric,
                "chosen_metric": top_metric,
                "chosen_rank": top.get("rank", ""),
                "chosen_candidate_selection_score": top_score,
                "chosen_chain_source": top_chain_source,
                "score_gap_to_top1": 0.0,
                "reason": "graph_direct_top1_candidate",
            }
        )
        return top_metric, decision
    if args.root_rerank_mode in {"graph_direct_margin", "graph_direct_prefer"} and top_chain_source == "graph_two_hop":
        decision.update(
            {
                "selected_root_metric": upstream_root,
                "chosen_metric": upstream_root,
                "chosen_rank": top.get("rank", ""),
                "chosen_candidate_selection_score": top_score,
                "chosen_chain_source": top_chain_source,
                "score_gap_to_top1": 0.0,
                "reason": "kept_graph_two_hop_top1",
            }
        )
        return upstream_root, decision
    if args.root_rerank_mode in {"graph_direct_margin", "graph_direct_prefer"} and top_chain_source != "graph_direct":
        for candidate in root_topk[1:]:
            candidate_chain_source = str(candidate.get("chain_source", ""))
            candidate_score = safe_float(
                candidate.get("candidate_selection_score"),
                safe_float(candidate.get("score"), 0.0),
            ) or 0.0
            score_gap = top_score - candidate_score
            if candidate_chain_source == "graph_direct" and (
                args.root_rerank_mode == "graph_direct_prefer" or score_gap <= args.root_rerank_margin
            ):
                chosen = candidate.get("canonical_metric") or candidate.get("metric") or upstream_root
                decision.update(
                    {
                        "changed": bool(chosen != upstream_root),
                        "selected_root_metric": chosen,
                        "chosen_metric": chosen,
                        "chosen_rank": candidate.get("rank", ""),
                        "chosen_candidate_selection_score": candidate_score,
                        "chosen_chain_source": candidate_chain_source,
                        "score_gap_to_top1": round(score_gap, 6),
                        "reason": (
                            "graph_direct_candidate_preferred"
                            if args.root_rerank_mode == "graph_direct_prefer"
                            else "graph_direct_candidate_within_margin"
                        ),
                    }
                )
                return chosen, decision
    return upstream_root, decision


def build_foundroot_payload(record: dict[str, Any], coe_rows: dict[str, dict[str, Any]], args: argparse.Namespace) -> dict[str, Any]:
    event_id = str(record.get("incident_id", ""))
    upstream_chain = split_chain(record.get("evidence_chain"))
    root_topk = compact_topk(record.get("root_metric_topk") or [], args.top_k)
    edge_evidence = compact_edges(record.get("edge_evidence") or [])
    metric_observations = compact_observations(record.get("metric_observations") or [])
    upstream_selected_root = record.get("selected_root_metric")
    if is_blank(upstream_selected_root) and root_topk:
        upstream_selected_root = root_topk[0].get("metric", "")
    selected_root, rerank_decision = rerank_root_metric(upstream_selected_root, root_topk, args)
    chain = upstream_chain
    if rerank_decision.get("changed"):
        chain = [str(selected_root)]
    clean_adjudication = build_clean_adjudication(selected_root, root_topk, chain, edge_evidence, args)
    return {
        "incident_id": event_id,
        "node_id": record.get("node_id", ""),
        "time_range": record.get("time_range", {}),
        "model_name": record.get("model_name", "hgb"),
        "module_trace": MODULE_TRACE,
        "root_selection": record.get("root_selection", "strict_rerank"),
        "upstream_selected_root_metric": upstream_selected_root,
        "selected_root_metric": selected_root,
        "foundroot_rerank": rerank_decision,
        "clean_adjudication": clean_adjudication,
        "root_metric_topk": root_topk,
        "evidence_chain": chain,
        "upstream_evidence_chain": upstream_chain,
        "edge_evidence": edge_evidence,
        "metric_observations": metric_observations,
        "known_metric_names": sorted(metric_name_set(record)),
        "evaluation_truth": coe_truth_for(event_id, coe_rows),
        "prompt_policy": {
            "labels_hidden_from_prompt": True,
            "use_only_supplied_evidence": True,
            "no_external_kernel_facts_required": False,
            "require_evidence_references": True,
            "avoid_unsupported_directional_claims": True,
            "root_selection_frozen": args.root_rerank_mode == "none",
            "model_root_override_allowed": args.root_rerank_mode != "none",
            "current_event_graph_used_for_root_selection": args.root_rerank_mode != "none",
        },
    }


def prompt_payload(payload: dict[str, Any]) -> dict[str, Any]:
    clean = dict(payload)
    clean.pop("evaluation_truth", None)
    clean.pop("prompt_policy", None)
    if isinstance(clean.get("clean_adjudication"), dict):
        adjudication = clean["clean_adjudication"]
        # The full matrix is preserved in foundroot_report.json. The prompt
        # only needs the compact decision summary because root_metric_topk and
        # edge_evidence are already included separately.
        clean["clean_adjudication"] = {
            "evidence_id": adjudication.get("evidence_id", "A1"),
            "mode": adjudication.get("mode", "clean_freeze"),
            "decision_type": adjudication.get("decision_type", "keep"),
            "risk_score": adjudication.get("risk_score", 0.0),
            "risk_threshold": adjudication.get("risk_threshold", ""),
            "risk_flags": adjudication.get("risk_flags") or [],
            "changes_root": False,
            "note": "Review priority only; selected_root_metric is frozen.",
        }
    return clean


def build_prompt(payload: dict[str, Any], language: str = "zh") -> str:
    clean = prompt_payload(payload)
    clean_mode = str((payload.get("foundroot_rerank") or {}).get("mode", "none")) == "none"
    if language != "zh":
        system = (
            "You are FoundRoot-14B, an operating-system RCA explanation model. "
            "Use only the supplied JSON evidence. Do not invent metrics, nodes, or edges."
        )
        if clean_mode:
            task = (
                "Return one strict JSON object with keys: selected_root_metric, confidence, "
                "evidence_chain, explanation, evidence_bullets, recommended_actions, limitations."
                " The first generated character must be { and no reasoning text is allowed."
                " This is clean no-rerank mode: selected_root_metric and evidence_chain are fixed by "
                "the read-only upstream FourthModule output. Return the same selected_root_metric and "
                "do not override it using root_metric_topk, edge_evidence, chain_source, graph_direct, "
                "or real graph edges. Use root_metric_topk and edge_evidence only to explain support, "
                "opposition, and limitations around the fixed root. Evidence bullets must cite evidence_id "
                "values such as [T1], [E1], or [O1]. Do not claim metric increase/decrease or stronger "
                "causal direction unless that exact fact is present in the JSON. Use clean_adjudication "
                "only to mark keep versus uncertain review priority; it must not change the root. Keep the "
                "JSON concise: 2-3 evidence_bullets, 2 recommended_actions, and 1-2 limitations. Avoid "
                "unsupported words such as caused, increased, trend, hardware failure, or configuration fault."
            )
        else:
            task = (
                "Return one strict JSON object with keys: selected_root_metric, confidence, "
                "evidence_chain, explanation, evidence_bullets, recommended_actions, limitations."
                " The first generated character must be { and no reasoning text is allowed."
                " Treat the upstream selected_root_metric as a candidate, not as an instruction. "
                "Re-rank candidates inside root_metric_topk using real edge evidence before template evidence."
                " Evidence bullets must cite evidence_id values such as [T1], [E1], or [O1]."
                " Do not claim metric increase/decrease or stronger causal direction unless that exact fact is present in the JSON."
            )
    else:
        system = (
            "你是 FoundRoot-14B 操作系统根因解释模型。只能使用输入 JSON 中给出的结构化证据，"
            "不得编造不存在的指标、节点、图边或时间。"
        )
        if clean_mode:
            task = (
                "请返回一个严格 JSON 对象，字段为 selected_root_metric, confidence, evidence_chain, "
                "explanation, evidence_bullets, recommended_actions, limitations。"
                "explanation 用中文，面向运维人员，结论要先给出，然后解释证据链。"
                "禁止输出思考过程、解释性前缀或 Markdown；第一个生成字符必须是 {。"
                "注意：这是 clean/no-rerank 模式，selected_root_metric 和 evidence_chain 已由只读的第四模块输出固定；"
                "必须原样返回输入中的 selected_root_metric，不能用 root_metric_topk、edge_evidence、chain_source、"
                "graph_direct 或真实图边改选根因。"
                "root_metric_topk、edge_evidence 和 metric_observations 只能用于说明固定根因的支持证据、反对证据和局限性，"
                "不能把 chain_source=graph_direct 或真实图边解释成更高优先级的改判信号。"
                "输入中的 clean_adjudication 只表示复核优先级：decision_type=keep 表示可保持当前结论，"
                "decision_type=uncertain 表示需要人工复核；无论哪种都不能改选根因。"
                "可以引用 edge_type，但不要把 edge_type 当成指标名。"
                "解释必须证据化：evidence_bullets 中每条都要引用输入里的 evidence_id，格式如 [T1]、[E1]、[O1]，"
                "并说明它支持的是候选排名、图边关系、时间/相关性、还是观测角色。"
                "如果证据链只有一个指标，必须说明当前只能证明该指标是强候选，不能伪造 root->symptom 传播路径。"
                "禁止在没有原始趋势字段支持时写“上升、下降、升高、降低、增加、减少、显著高于、显著低于”；"
                "同时不要写“导致、直接导致、影响、异常情况、历史趋势、硬件问题、配置问题、根本原因”等输入未证明的判断；"
                "可以写“候选分数/排名更靠前”“chain_source=graph_direct”“supported_by_corr=True”等输入中确实存在的事实，"
                "但这些事实不能作为改选根因的理由。"
                "不要使用空泛表达替代证据，例如“直接关联到性能问题”“问题的核心”“影响更显著”“链路更可靠”；"
                "如果要比较两个候选，必须引用 rank、candidate_selection_score、score_gap_to_top1 或 chain_source。"
                "输出要短：evidence_bullets 只写 2-3 条，recommended_actions 只写 2 条，limitations 只写 1-2 条，"
                "避免因为过长导致 JSON 被截断。"
                "recommended_actions 只能写复核和排查建议，不能断言已经确认具体硬件或业务故障。"
            )
        else:
            task = (
                "请返回一个严格 JSON 对象，字段为 selected_root_metric, confidence, evidence_chain, "
                "explanation, evidence_bullets, recommended_actions, limitations。"
                "explanation 用中文，面向运维人员，结论要先给出，然后解释证据链。"
                "禁止输出思考过程、解释性前缀或 Markdown；第一个生成字符必须是 {。"
                "注意：输入中的 selected_root_metric 是当前第五模块给出的初始选择，不是强制答案；"
                "upstream_selected_root_metric 是第四模块原始选择。"
                "必须在 root_metric_topk 内复核根因；真实图边、时间先后和相关性证据优先于领域模板边。"
                "当选中链路主要是 edge_is_virtual=true 或 edge_type=domain_template 时，"
                "需要认真比较 TopK 中 chain_source=graph_direct 或真实图边支持更强的候选。"
                "如果 foundroot_rerank.changed=true，必须按 foundroot_rerank.reason、chosen_chain_source、"
                "score_gap_to_top1 解释改选原因；除非候选分数确实高于 Top1，否则不要声称其分数更高。"
                "如果 reason=graph_direct_top1_candidate，说明 TopK 证据排序已经将真实图边候选置于第一。"
                "如果 reason=graph_direct_candidate_preferred，说明第五模块优先采用真实图直连候选；"
                "如果 reason=kept_graph_two_hop_top1，说明 Top1 的 graph_two_hop 证据被保留，未被直连候选覆盖。"
                "可以引用 edge_type，但不要把 edge_type 当成指标名。"
                "解释必须证据化：evidence_bullets 中每条都要引用输入里的 evidence_id，格式如 [T1]、[E1]、[O1]，"
                "并说明它支持的是候选排名、图边关系、时间/相关性、还是观测角色。"
                "如果证据链只有一个指标，必须说明当前只能证明该指标是强候选，不能伪造 root->symptom 传播路径。"
                "禁止在没有原始趋势字段支持时写“上升、下降、升高、降低、增加、减少、显著高于、显著低于”；"
                "可以写“候选分数/排名更靠前”“chain_source=graph_direct”“supported_by_corr=True”等输入中确实存在的事实。"
                "不要使用空泛表达替代证据，例如“直接关联到性能问题”“问题的核心”“影响更显著”“链路更可靠”；"
                "如果要比较两个候选，必须引用 rank、candidate_selection_score、score_gap_to_top1 或 chain_source。"
                "recommended_actions 只能写复核和排查建议，不能断言已经确认具体硬件或业务故障。"
            )
    return (
        f"{system}\n\n"
        f"任务：{task}\n\n"
        "输入证据 JSON：\n"
        f"{json.dumps(clean, ensure_ascii=False, sort_keys=True)}\n\n"
        "只输出 JSON，不要输出 Markdown。"
    )


def candidate_matches_metric(candidate: dict[str, Any], metric: str) -> bool:
    return metric in {
        str(candidate.get("metric", "")).strip(),
        str(candidate.get("canonical_metric", candidate.get("metric", ""))).strip(),
    }


def selected_candidate_for(payload: dict[str, Any], root: str) -> dict[str, Any]:
    topk = payload.get("root_metric_topk") or []
    if not topk:
        return {}
    return next((item for item in topk if candidate_matches_metric(item, root)), topk[0])


def metric_pair_in_chain(edge: dict[str, Any], chain: list[str]) -> bool:
    if not chain:
        return False
    src = str(edge.get("src_metric", "")).strip()
    dst = str(edge.get("dst_metric", "")).strip()
    chain_set = set(chain)
    return src in chain_set and dst in chain_set


def generation_prompt(prompt: str, args: argparse.Namespace, tokenizer: Any | None = None) -> str:
    if getattr(args, "use_chat_template", False) and tokenizer is not None and getattr(tokenizer, "chat_template", None):
        rendered = tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
        )
        if getattr(args, "json_prefill", False):
            rendered = rendered.rstrip()
            if rendered.endswith("<think>"):
                return rendered + "\n</think>\n{"
            return rendered + "\n{"
        return rendered
    if getattr(args, "json_prefill", False):
        return prompt.rstrip() + "\n{"
    return prompt


def generation_text(text: str, args: argparse.Namespace) -> str:
    if getattr(args, "json_prefill", False):
        return "{" + text.lstrip()
    return text


def template_report(payload: dict[str, Any]) -> dict[str, Any]:
    topk = payload.get("root_metric_topk") or []
    root = str(payload.get("selected_root_metric") or (topk[0].get("metric") if topk else "") or "N/A")
    selected_candidate = selected_candidate_for(payload, root)
    selected_rank = selected_candidate.get("rank", "")
    selected_evidence_id = selected_candidate.get("evidence_id", "T?")
    selected_chain_source = selected_candidate.get("chain_source", "")
    rerank = payload.get("foundroot_rerank") or {}
    adjudication = payload.get("clean_adjudication") or {}
    chain = payload.get("evidence_chain") or []
    edges = payload.get("edge_evidence") or []
    observations = payload.get("metric_observations") or []
    relevant_edges = [edge for edge in edges if metric_pair_in_chain(edge, chain)]
    if not relevant_edges:
        relevant_edges = [edge for edge in edges if root in {str(edge.get("src_metric", "")), str(edge.get("dst_metric", ""))}]
    real_edges = [edge for edge in relevant_edges if not edge.get("edge_is_virtual")]
    virtual_edges = [edge for edge in relevant_edges if edge.get("edge_is_virtual")]
    score = safe_float(selected_candidate.get("score"), safe_float(selected_candidate.get("candidate_selection_score"), 0.0)) or 0.0
    selection_score = safe_float(selected_candidate.get("candidate_selection_score"), score) or score
    confidence = min(0.95, max(0.10, 0.45 + 0.30 * score + 0.10 * selection_score + 0.08 * len(real_edges) - 0.04 * len(virtual_edges)))
    evidence_bullets = [
        f"[{selected_evidence_id}] 选定根因候选 `{root}` 的 TopK 排名为 {selected_rank or 'N/A'}，"
        f"score={score:.4f}，candidate_selection_score={selection_score:.4f}，chain_source=`{selected_chain_source or 'N/A'}`。",
    ]
    if rerank.get("changed"):
        evidence_bullets.append(
            f"[{rerank.get('evidence_id', 'R1')}] 第五模块将第四模块原始选择 "
            f"`{rerank.get('upstream_selected_root_metric')}` 调整为 `{root}`；"
            f"依据为 reason=`{rerank.get('reason')}`、chosen_chain_source=`{rerank.get('chosen_chain_source')}`、"
            f"score_gap_to_top1={rerank.get('score_gap_to_top1')}。"
        )
    if adjudication:
        flags = "|".join(adjudication.get("risk_flags") or []) or "none"
        evidence_bullets.append(
            f"[{adjudication.get('evidence_id', 'A1')}] clean_adjudication decision_type="
            f"`{adjudication.get('decision_type')}`，risk_score={adjudication.get('risk_score')}，"
            f"risk_flags=`{flags}`；该裁决只标记复核优先级，不改变根因。"
        )
    if chain:
        evidence_bullets.append(f"[{selected_evidence_id}] 当前报告采用的证据链为 `{chain_text(chain)}`。")
    for edge in relevant_edges[:3]:
        evidence_bullets.append(
            f"[{edge.get('evidence_id', 'E?')}] 图边 `{edge.get('src_metric')}` -> `{edge.get('dst_metric')}`，"
            f"edge_type=`{edge.get('edge_type')}`，edge_quality=`{edge.get('edge_quality')}`，"
            f"edge_is_virtual={edge.get('edge_is_virtual')}，"
            f"supported_by_temporal_order={edge.get('supported_by_temporal_order')}，"
            f"supported_by_corr={edge.get('supported_by_corr')}。"
        )
    root_observations = [
        obs
        for obs in observations
        if root in {str(obs.get("metric", "")), str(obs.get("canonical_metric", obs.get("metric", "")))}
    ]
    for obs in root_observations[:1]:
        evidence_bullets.append(
            f"[{obs.get('evidence_id', 'O?')}] 观测记录中 `{root}` 的 role=`{obs.get('role')}`，"
            f"rank={obs.get('rank') or 'N/A'}，score={obs.get('score') if obs.get('score') is not None else 'N/A'}。"
        )
    limitations = []
    if not relevant_edges:
        limitations.append("当前报告没有可引用的 root->symptom 图边，解释主要依赖候选排序和重排规则。")
    if virtual_edges:
        limitations.append("部分链路来自 CoE 领域模板边，不是当前事件中的真实图边。")
    if len(chain) <= 1:
        limitations.append("证据链长度为 1，当前只能证明该指标是强候选，不能证明完整传播路径。")
    if rerank.get("changed"):
        limitations.append("当前根因由第五模块 TopK 复核规则改选，报告不伪造该候选的新传播链路。")
    if adjudication.get("decision_type") == "uncertain":
        limitations.append("clean 裁决标记为 uncertain：当前根因不自动改判，但建议人工优先复核相邻候选。")
    if not limitations:
        limitations.append("解释完全基于结构化证据，仍建议结合业务现场日志确认。")
    actions = [
        f"优先复核 `{root}` 对应的监控曲线、PMU 采样或节点资源状态。",
        "对照 TopK 中相邻候选，复查 candidate_selection_score、chain_source 与图边质量。",
        "若模板边较多，使用监控曲线或 perf/PMU 采样复核这些关系是否在现场成立。",
    ]
    explanation_parts = [
        f"本事件最可能的根因指标是 `{root}`。",
        f"证据上，`{root}` 在 TopK 中排名 {selected_rank or 'N/A'}，"
        f"score={score:.4f}，candidate_selection_score={selection_score:.4f}，"
        f"chain_source=`{selected_chain_source or 'N/A'}`。",
    ]
    if rerank.get("changed"):
        explanation_parts.append(
            f"第五模块依据 `{rerank.get('reason')}` 将第四模块选择 "
            f"`{rerank.get('upstream_selected_root_metric')}` 改为 `{root}`，"
            f"该结论只引用输入中的重排字段，不额外断言原始指标趋势。"
        )
    if adjudication.get("decision_type") == "uncertain":
        explanation_parts.append(
            f"clean 裁决给出 `uncertain` 标记，risk_score={adjudication.get('risk_score')}；"
            "该标记只表示需要复核，不改变当前根因。"
        )
    if relevant_edges:
        explanation_parts.append(
            f"当前可引用图边中，真实图边 {len(real_edges)} 条、模板边 {len(virtual_edges)} 条；"
            "这些图边用于说明候选之间的结构关系。"
        )
    else:
        explanation_parts.append("当前没有可引用的完整 root->symptom 图边，因此报告不声称存在完整传播路径。")
    explanation = "".join(explanation_parts)
    return {
        "selected_root_metric": root,
        "confidence": round(confidence, 4),
        "evidence_chain": chain,
        "explanation": explanation,
        "evidence_bullets": evidence_bullets,
        "recommended_actions": actions,
        "limitations": limitations,
        "clean_adjudication": adjudication,
    }


def extract_json_object(text: str) -> tuple[dict[str, Any] | None, str]:
    if not text:
        return None, "empty_generation"
    cleaned = text.strip()
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    candidates = [cleaned]
    first = cleaned.find("{")
    last = cleaned.rfind("}")
    if first >= 0 and last > first:
        candidates.append(cleaned[first : last + 1])
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed, ""
    return None, "json_parse_failed"


def clean_root_selection_locked(payload: dict[str, Any]) -> bool:
    return str((payload.get("foundroot_rerank") or {}).get("mode", "none")) == "none"


def enforce_clean_root_freeze(
    report: dict[str, Any],
    payload: dict[str, Any],
    fallback: dict[str, Any],
) -> dict[str, Any]:
    if not clean_root_selection_locked(payload):
        report.setdefault("used_root_freeze_repair", False)
        report.setdefault("root_freeze_repair_reasons", [])
        return report

    reasons: list[str] = []
    frozen_root = str(fallback.get("selected_root_metric", "")).strip()
    reported_root = str(report.get("selected_root_metric", "")).strip()
    if reported_root != frozen_root:
        report["model_selected_root_metric_before_freeze"] = report.get("selected_root_metric", "")
        report["selected_root_metric"] = fallback.get("selected_root_metric", "")
        reasons.append("clean_mode_model_changed_root")

    frozen_chain = split_chain(fallback.get("evidence_chain"))
    reported_chain = split_chain(report.get("evidence_chain"))
    if reported_chain != frozen_chain:
        report["model_evidence_chain_before_freeze"] = reported_chain
        report["evidence_chain"] = frozen_chain
        reasons.append("clean_mode_model_changed_evidence_chain")

    existing_reasons = report.get("root_freeze_repair_reasons") or []
    if isinstance(existing_reasons, str):
        existing_reasons = [existing_reasons]
    merged_reasons = sorted(set(str(item) for item in [*existing_reasons, *reasons] if str(item).strip()))
    report["used_root_freeze_repair"] = bool(merged_reasons)
    report["root_freeze_repair_reasons"] = merged_reasons

    if reasons:
        limitations = report.get("limitations") or []
        if isinstance(limitations, str):
            limitations = [limitations]
        freeze_note = (
            "clean/no-rerank 模式下根因选择和报告链已锁定为第四模块输出；"
            "FoundRoot 只生成证据化解释，不使用 TopK 或图边改选根因。"
        )
        if freeze_note not in limitations:
            limitations.append(freeze_note)
        report["limitations"] = limitations
    return report


def normalize_model_report(parsed: dict[str, Any] | None, payload: dict[str, Any], raw_text: str, parse_error: str) -> dict[str, Any]:
    fallback = template_report(payload)
    if parsed is None:
        report = dict(fallback)
        report["backend_parse_error"] = parse_error
        report["raw_generation"] = raw_text
        report["used_template_repair"] = True
        return enforce_clean_root_freeze(report, payload, fallback)
    report = {
        "selected_root_metric": parsed.get("selected_root_metric", fallback["selected_root_metric"]),
        "confidence": safe_round(parsed.get("confidence"), 4, fallback["confidence"]),
        "evidence_chain": split_chain(parsed.get("evidence_chain")) or fallback["evidence_chain"],
        "explanation": str(parsed.get("explanation", fallback["explanation"])).strip(),
        "evidence_bullets": parsed.get("evidence_bullets", fallback["evidence_bullets"]),
        "recommended_actions": parsed.get("recommended_actions", fallback["recommended_actions"]),
        "limitations": parsed.get("limitations", fallback["limitations"]),
        "clean_adjudication": payload.get("clean_adjudication", fallback.get("clean_adjudication", {})),
        "raw_generation": raw_text,
        "used_template_repair": False,
    }
    if isinstance(report["evidence_bullets"], str):
        report["evidence_bullets"] = [report["evidence_bullets"]]
    if isinstance(report["recommended_actions"], str):
        report["recommended_actions"] = [report["recommended_actions"]]
    if isinstance(report["limitations"], str):
        report["limitations"] = [report["limitations"]]
    return enforce_clean_root_freeze(report, payload, fallback)


@dataclass
class GenerationResult:
    reports: list[dict[str, Any]]
    backend_status: str
    backend_error: str = ""
    backend_details: dict[str, Any] | None = None


def run_template_backend(payloads: list[dict[str, Any]]) -> GenerationResult:
    reports = [template_report(payload) for payload in payloads]
    return GenerationResult(reports=reports, backend_status="ok_template")


def run_transformers_backend(payloads: list[dict[str, Any]], prompts: list[str], args: argparse.Namespace) -> GenerationResult:
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except Exception as exc:
        return GenerationResult([], "failed_import", repr(exc), {"traceback": traceback.format_exc(limit=5)})

    try:
        tokenizer = AutoTokenizer.from_pretrained(
            args.model_id,
            trust_remote_code=args.trust_remote_code,
            local_files_only=args.local_files_only,
        )
        dtype = torch.bfloat16 if args.torch_dtype == "bfloat16" else torch.float16
        model = AutoModelForCausalLM.from_pretrained(
            args.model_id,
            torch_dtype=dtype,
            device_map=args.device_map,
            trust_remote_code=args.trust_remote_code,
            local_files_only=args.local_files_only,
        )
        model.eval()
    except Exception as exc:
        return GenerationResult(
            [],
            "failed_model_load",
            repr(exc),
            {
                "traceback": traceback.format_exc(limit=8),
                "model_id": args.model_id,
                "local_files_only": args.local_files_only,
            },
        )

    model_prompts = [generation_prompt(prompt, args, tokenizer=tokenizer) for prompt in prompts]
    reports: list[dict[str, Any]] = []
    for payload, prompt in zip(payloads, model_prompts):
        try:
            inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=args.max_input_tokens)
            inputs = {key: value.to(model.device) for key, value in inputs.items()}
            with torch.no_grad():
                output_ids = model.generate(
                    **inputs,
                    max_new_tokens=args.max_new_tokens,
                    temperature=args.temperature,
                    do_sample=args.temperature > 0,
                    top_p=args.top_p,
                    pad_token_id=tokenizer.eos_token_id,
                )
            generated_ids = output_ids[0][inputs["input_ids"].shape[1] :]
            text = generation_text(tokenizer.decode(generated_ids, skip_special_tokens=True), args)
            parsed, error = extract_json_object(text)
            reports.append(normalize_model_report(parsed, payload, text, error))
        except Exception as exc:
            report = template_report(payload)
            report["backend_parse_error"] = "generation_failed"
            report["backend_exception"] = repr(exc)
            report["used_template_repair"] = True
            reports.append(report)
    return GenerationResult(reports, "ok_transformers")


def run_vllm_backend(payloads: list[dict[str, Any]], prompts: list[str], args: argparse.Namespace) -> GenerationResult:
    try:
        from transformers import AutoTokenizer
        from vllm import LLM, SamplingParams
    except Exception as exc:
        return GenerationResult([], "failed_import", repr(exc), {"traceback": traceback.format_exc(limit=5)})
    try:
        tokenizer = AutoTokenizer.from_pretrained(
            args.model_id,
            trust_remote_code=args.trust_remote_code,
            local_files_only=args.local_files_only,
        )
        llm = LLM(
            model=args.model_id,
            tensor_parallel_size=args.tensor_parallel_size,
            trust_remote_code=args.trust_remote_code,
            dtype=args.vllm_dtype,
            gpu_memory_utilization=args.gpu_memory_utilization,
            max_model_len=args.max_model_len,
            download_dir=args.download_dir or None,
        )
        sampling = SamplingParams(
            temperature=args.temperature,
            top_p=args.top_p,
            max_tokens=args.max_new_tokens,
        )
        model_prompts = [generation_prompt(prompt, args, tokenizer=tokenizer) for prompt in prompts]
        outputs = llm.generate(model_prompts, sampling)
    except Exception as exc:
        return GenerationResult(
            [],
            "failed_model_load_or_generate",
            repr(exc),
            {"traceback": traceback.format_exc(limit=8), "model_id": args.model_id},
        )
    reports: list[dict[str, Any]] = []
    for payload, output in zip(payloads, outputs):
        text = generation_text(output.outputs[0].text if output.outputs else "", args)
        parsed, error = extract_json_object(text)
        reports.append(normalize_model_report(parsed, payload, text, error))
    return GenerationResult(reports, "ok_vllm")


def inspect_environment(model_id: str, output_dir: Path) -> dict[str, Any]:
    details: dict[str, Any] = {
        "created_at": now(),
        "model_id": model_id,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "dependencies": {},
        "gpu": {},
        "huggingface": {},
    }
    for module in ["torch", "transformers", "vllm", "huggingface_hub", "accelerate", "llama_cpp"]:
        try:
            imported = __import__(module)
            details["dependencies"][module] = {
                "available": True,
                "version": getattr(imported, "__version__", ""),
                "path": getattr(imported, "__file__", ""),
            }
        except Exception as exc:
            details["dependencies"][module] = {"available": False, "error": repr(exc)}
    try:
        import torch

        details["gpu"] = {
            "cuda_available": bool(torch.cuda.is_available()),
            "device_count": int(torch.cuda.device_count()),
            "devices": [],
        }
        for idx in range(torch.cuda.device_count()):
            free, total = torch.cuda.mem_get_info(idx)
            details["gpu"]["devices"].append(
                {
                    "index": idx,
                    "name": torch.cuda.get_device_name(idx),
                    "free_gb": round(free / 1024**3, 3),
                    "total_gb": round(total / 1024**3, 3),
                }
            )
    except Exception as exc:
        details["gpu"] = {"error": repr(exc)}

    try:
        from huggingface_hub import HfApi, scan_cache_dir

        for endpoint in ["https://huggingface.co", HF_MIRROR_ENDPOINT]:
            try:
                api = HfApi(endpoint=endpoint)
                info = api.model_info(model_id, files_metadata=True)
                total_size = sum((getattr(sibling, "size", None) or 0) for sibling in (info.siblings or []))
                details["huggingface"][endpoint] = {
                    "available": True,
                    "sha": info.sha,
                    "gated": getattr(info, "gated", None),
                    "private": getattr(info, "private", None),
                    "tags": info.tags,
                    "siblings": [
                        {"file": sibling.rfilename, "size": getattr(sibling, "size", None)}
                        for sibling in (info.siblings or [])
                    ],
                    "total_size_gb": round(total_size / 1024**3, 3),
                }
            except Exception as exc:
                details["huggingface"][endpoint] = {"available": False, "error": repr(exc)}
        try:
            cache = scan_cache_dir()
            cached = []
            for repo in cache.repos:
                if repo.repo_id == model_id:
                    cached.append(
                        {
                            "repo_id": repo.repo_id,
                            "repo_type": repo.repo_type,
                            "size_on_disk_gb": round(repo.size_on_disk / 1024**3, 3),
                            "nb_files": repo.nb_files,
                            "refs": sorted(repo.refs),
                        }
                    )
            details["huggingface"]["local_cache"] = cached
        except Exception as exc:
            details["huggingface"]["local_cache_error"] = repr(exc)
    except Exception as exc:
        details["huggingface"]["error"] = repr(exc)

    write_json(output_dir / "foundroot_environment_inspection.json", details)
    return details


def report_text_values(report: dict[str, Any]) -> list[str]:
    chunks: list[str] = []
    for key in (
        "selected_root_metric",
        "evidence_chain",
        "explanation",
        "evidence_bullets",
        "recommended_actions",
        "limitations",
    ):
        value = report.get(key)
        if isinstance(value, list):
            chunks.extend(str(item) for item in value if not is_blank(item))
        elif not is_blank(value):
            chunks.append(str(value))
    return chunks


def report_mentions_unknown_metric(report: dict[str, Any], known_metrics: set[str]) -> list[str]:
    text = "\n".join(report_text_values(report))
    candidates = set(re.findall(r"`?([A-Za-z][A-Za-z0-9_]{2,})`?", text))
    allow = known_metrics | KNOWN_METRICS | {
        "N/A",
        "Top1",
        "CoE",
        "PyRCA",
        "AERCA",
        "HGB",
        "FoundRoot",
        "JSON",
        "CPU",
        "NUMA",
        "PMU",
        "edge_type",
        "edge_quality",
        "edge_confidence_v2",
        "edge_is_virtual",
        "supported_by_corr",
        "supported_by_temporal_order",
        "temporal_order",
        "src_metric",
        "dst_metric",
        "chain_source",
        "graph_direct",
        "graph_plus_domain_template",
        "graph_two_hop",
        "domain_template",
        "corr",
        "memory_stall",
        "root",
        "symptom",
        "impact",
        "clean_adjudication",
        "clean_freeze",
        "decision_type",
        "risk_score",
        "risk_flags",
        "risk_threshold",
        "reason_matrix",
        "edge_support",
        "real_edge_count",
        "virtual_edge_count",
        "related_edge_count",
        "has_real_edge_support",
        "selected_not_top1",
        "selected_domain_template",
        "selected_no_real_edge_support",
        "multi_virtual_edges",
        "low_candidate_selection_score",
        "low_final_root_score",
        "top1_competitive_or_higher",
        "single_node_chain",
        "top2_close_candidate_score",
        "keep",
        "uncertain",
    }
    metric_like = {item for item in candidates if "_" in item and item not in allow}
    return sorted(metric_like)


def report_text(report: dict[str, Any], keys: tuple[str, ...] | None = None) -> str:
    if keys is None:
        return "\n".join(report_text_values(report))
    chunks: list[str] = []
    for key in keys:
        value = report.get(key)
        if isinstance(value, list):
            chunks.extend(str(item) for item in value if not is_blank(item))
        elif not is_blank(value):
            chunks.append(str(value))
    return "\n".join(chunks)


def split_sentences(text: str) -> list[str]:
    return [item.strip() for item in re.split(r"[。！？!?；;\n]+", text) if item.strip()]


def valid_evidence_ids(payload: dict[str, Any]) -> set[str]:
    ids: set[str] = {"R1"}
    for collection in ("root_metric_topk", "edge_evidence", "metric_observations"):
        for item in payload.get(collection) or []:
            evidence_id = item.get("evidence_id")
            if not is_blank(evidence_id):
                ids.add(str(evidence_id))
    rerank_id = (payload.get("foundroot_rerank") or {}).get("evidence_id")
    if not is_blank(rerank_id):
        ids.add(str(rerank_id))
    adjudication_id = (payload.get("clean_adjudication") or {}).get("evidence_id")
    if not is_blank(adjudication_id):
        ids.add(str(adjudication_id))
    return ids


def extract_evidence_refs(text: str) -> list[str]:
    return re.findall(r"\[([A-Z]\d+)\]", text)


def sentence_has_grounding(sentence: str, valid_refs: set[str]) -> bool:
    refs = set(extract_evidence_refs(sentence))
    if refs & valid_refs:
        return True
    return bool(
        re.search(
            r"(score|rank|TopK|Top1|candidate_selection_score|score_gap_to_top1|chain_source|"
            r"edge_type|edge_quality|edge_is_virtual|supported_by_corr|supported_by_temporal_order|"
            r"lag_window|reason=|graph_direct|graph_two_hop|domain_template|clean_adjudication|"
            r"decision_type|risk_score|risk_flags)",
            sentence,
        )
    )


RAW_TREND_PATTERN = re.compile(
    r"(上升|下降|升高|降低|增加|减少|变大|变小|变高|变低|显著高于|显著低于|高延迟|低带宽|性能下降趋势)"
)
COMPARATIVE_PATTERN = re.compile(r"(更高|更低|更强|更弱|更可靠|更显著|优于|劣于|高于|低于|排名更靠前|分数更高)")
GENERIC_EXPLANATION_PATTERN = re.compile(
    r"(直接关联到性能问题|直接反映了性能问题|问题的核心|核心症状|影响更为显著|链路更可靠|主要根源|更适合作为根因)"
)


def assess_explanation_grounding(payload: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    root = str(report.get("selected_root_metric", "")).strip()
    explanation = str(report.get("explanation", "")).strip()
    bullets = report.get("evidence_bullets") or []
    if isinstance(bullets, str):
        bullets = [bullets]
    actions = report.get("recommended_actions") or []
    if isinstance(actions, str):
        actions = [actions]

    valid_refs = valid_evidence_ids(payload)
    all_text = report_text(report)
    all_refs = extract_evidence_refs(all_text)
    invalid_refs = sorted({ref for ref in all_refs if ref not in valid_refs})
    valid_ref_count = sum(1 for ref in all_refs if ref in valid_refs)

    bullet_ref_flags = []
    for bullet in bullets:
        refs = set(extract_evidence_refs(str(bullet)))
        bullet_ref_flags.append(bool(refs & valid_refs))
    bullet_ref_rate = sum(bullet_ref_flags) / len(bullet_ref_flags) if bullet_ref_flags else 0.0

    unsupported_directional: list[str] = []
    unsupported_comparative: list[str] = []
    generic_sentences: list[str] = []
    for sentence in split_sentences(report_text(report, ("explanation", "evidence_bullets"))):
        grounded = sentence_has_grounding(sentence, valid_refs)
        if RAW_TREND_PATTERN.search(sentence):
            unsupported_directional.append(sentence)
        if COMPARATIVE_PATTERN.search(sentence) and not grounded:
            unsupported_comparative.append(sentence)
        if GENERIC_EXPLANATION_PATTERN.search(sentence) and not grounded:
            generic_sentences.append(sentence)

    action_text = "\n".join(str(item) for item in actions)
    action_mentions_root = bool(root and root in action_text)
    explanation_mentions_root = bool(root and root in explanation)
    has_evidence_refs = valid_ref_count > 0

    penalties = 0.0
    if not explanation_mentions_root:
        penalties += 0.25
    if not has_evidence_refs:
        penalties += 0.20
    if bullet_ref_rate < 0.75:
        penalties += 0.15 * (0.75 - bullet_ref_rate) / 0.75
    if invalid_refs:
        penalties += min(0.20, 0.05 * len(invalid_refs))
    penalties += min(0.30, 0.08 * len(unsupported_directional))
    penalties += min(0.20, 0.05 * len(unsupported_comparative))
    penalties += min(0.20, 0.05 * len(generic_sentences))
    if not action_mentions_root:
        penalties += 0.05
    grounded_score = max(0.0, 1.0 - penalties)
    grounded_pass = (
        grounded_score >= 0.85
        and explanation_mentions_root
        and has_evidence_refs
        and not invalid_refs
        and not unsupported_directional
        and not unsupported_comparative
        and not generic_sentences
        and action_mentions_root
    )
    return {
        "explanation_mentions_selected_root": explanation_mentions_root,
        "valid_evidence_reference_count": valid_ref_count,
        "invalid_evidence_reference_count": len(invalid_refs),
        "invalid_evidence_references": "|".join(invalid_refs),
        "evidence_bullet_reference_rate": round(bullet_ref_rate, 6),
        "unsupported_directional_claim_count": len(unsupported_directional),
        "unsupported_directional_claims": " || ".join(unsupported_directional[:3]),
        "unsupported_comparative_claim_count": len(unsupported_comparative),
        "generic_explanation_sentence_count": len(generic_sentences),
        "generic_explanation_sentences": " || ".join(generic_sentences[:3]),
        "action_mentions_selected_root": action_mentions_root,
        "explanation_grounded_score": round(grounded_score, 6),
        "explanation_grounded_pass": grounded_pass,
    }


def maybe_repair_explanation(payload: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    known_terms = set(payload.get("known_metric_names") or []) | evidence_term_set(payload)
    hallucinated = report_mentions_unknown_metric(report, known_terms)
    grounding = assess_explanation_grounding(payload, report)
    reasons: list[str] = []
    if hallucinated:
        reasons.append("hallucinated_metric_or_field")
    if not grounding["explanation_grounded_pass"]:
        reasons.append("failed_evidence_grounding")
    if not reasons:
        clean = dict(report)
        clean.setdefault("used_explanation_repair", False)
        clean.setdefault("explanation_repair_reasons", [])
        return clean

    fallback = template_report(payload)
    repaired = dict(report)
    for key in (
        "selected_root_metric",
        "confidence",
        "evidence_chain",
        "explanation",
        "evidence_bullets",
        "recommended_actions",
        "limitations",
    ):
        repaired[key] = fallback[key]
    repaired["used_explanation_repair"] = True
    repaired["explanation_repair_reasons"] = sorted(set(reasons))
    repaired["explanation_quality_before_repair"] = {
        "hallucinated_metrics": hallucinated,
        "grounded_score": grounding["explanation_grounded_score"],
        "grounded_pass": grounding["explanation_grounded_pass"],
        "unsupported_directional_claim_count": grounding["unsupported_directional_claim_count"],
        "unsupported_comparative_claim_count": grounding["unsupported_comparative_claim_count"],
        "generic_explanation_sentence_count": grounding["generic_explanation_sentence_count"],
        "valid_evidence_reference_count": grounding["valid_evidence_reference_count"],
    }
    return repaired


def true_root_rank_in_topk(payload: dict[str, Any], true_root: str) -> int | None:
    if not true_root:
        return None
    for fallback_rank, item in enumerate(payload.get("root_metric_topk") or [], start=1):
        metric = str(item.get("metric", "")).strip()
        canonical = str(item.get("canonical_metric", metric)).strip()
        if true_root in {metric, canonical}:
            rank = item.get("rank", fallback_rank)
            try:
                return int(rank)
            except (TypeError, ValueError):
                return fallback_rank
    return None


def build_report_quality_rows(payloads: list[dict[str, Any]], reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for payload, report in zip(payloads, reports):
        truth = payload.get("evaluation_truth", {})
        true_root = str(truth.get("true_root_canonical", "")).strip()
        selected = str(report.get("selected_root_metric", "")).strip()
        chain = split_chain(report.get("evidence_chain"))
        known_terms = set(payload.get("known_metric_names") or []) | evidence_term_set(payload)
        hallucinated = report_mentions_unknown_metric(report, known_terms)
        grounding = assess_explanation_grounding(payload, report)
        topk_rank = true_root_rank_in_topk(payload, true_root)
        edges = payload.get("edge_evidence") or []
        rerank = payload.get("foundroot_rerank") or {}
        adjudication = payload.get("clean_adjudication") or {}
        real_edge_count = sum(1 for edge in edges if not edge.get("edge_is_virtual"))
        virtual_edge_count = sum(1 for edge in edges if edge.get("edge_is_virtual"))
        hit_at_1 = bool(true_root and selected == true_root)
        true_root_in_chain = bool(true_root and true_root in chain)
        true_root_in_topk = topk_rank is not None
        if hit_at_1:
            issue_type = "correct_root"
        elif true_root_in_chain:
            issue_type = "wrong_top1_truth_in_chain"
        elif true_root_in_topk:
            issue_type = "wrong_top1_truth_in_topk"
        else:
            issue_type = "truth_missing_from_report_evidence"
        rows.append(
            {
                "incident_id": payload.get("incident_id"),
                "true_root_canonical": true_root,
                "upstream_selected_root_metric": payload.get("upstream_selected_root_metric", ""),
                "selected_root_metric": selected,
                "rerank_changed": bool(rerank.get("changed", False)),
                "rerank_reason": rerank.get("reason", ""),
                "rerank_score_gap_to_top1": rerank.get("score_gap_to_top1", ""),
                "adjudication_decision_type": adjudication.get("decision_type", ""),
                "adjudication_risk_score": adjudication.get("risk_score", ""),
                "adjudication_risk_flags": "|".join(adjudication.get("risk_flags") or []),
                "adjudication_selected_rank": adjudication.get("selected_rank", ""),
                "adjudication_top1_metric": adjudication.get("top1_metric", ""),
                "adjudication_top1_minus_selected_selection_score": adjudication.get(
                    "top1_minus_selected_selection_score", ""
                ),
                "hit_at_1": hit_at_1,
                "true_root_in_chain": true_root_in_chain,
                "true_root_in_topk": true_root_in_topk,
                "true_root_topk_rank": topk_rank,
                "issue_type": issue_type,
                "has_explanation": bool(str(report.get("explanation", "")).strip()),
                "has_actions": bool(report.get("recommended_actions")),
                "has_limitations": bool(report.get("limitations")),
                "chain_length": len(chain),
                "edge_count": len(edges),
                "real_edge_count": real_edge_count,
                "virtual_edge_count": virtual_edge_count,
                "used_template_repair": bool(report.get("used_template_repair", False)),
                "used_explanation_repair": bool(report.get("used_explanation_repair", False)),
                "explanation_repair_reasons": "|".join(report.get("explanation_repair_reasons") or []),
                "used_root_freeze_repair": bool(report.get("used_root_freeze_repair", False)),
                "root_freeze_repair_reasons": "|".join(report.get("root_freeze_repair_reasons") or []),
                "model_selected_root_metric_before_freeze": report.get("model_selected_root_metric_before_freeze", ""),
                "model_evidence_chain_before_freeze": chain_text(
                    split_chain(report.get("model_evidence_chain_before_freeze", ""))
                ),
                "hallucinated_metric_count": len(hallucinated),
                "hallucinated_metrics": "|".join(hallucinated),
                "explanation_mentions_selected_root": grounding["explanation_mentions_selected_root"],
                "valid_evidence_reference_count": grounding["valid_evidence_reference_count"],
                "invalid_evidence_reference_count": grounding["invalid_evidence_reference_count"],
                "invalid_evidence_references": grounding["invalid_evidence_references"],
                "evidence_bullet_reference_rate": grounding["evidence_bullet_reference_rate"],
                "unsupported_directional_claim_count": grounding["unsupported_directional_claim_count"],
                "unsupported_directional_claims": grounding["unsupported_directional_claims"],
                "unsupported_comparative_claim_count": grounding["unsupported_comparative_claim_count"],
                "generic_explanation_sentence_count": grounding["generic_explanation_sentence_count"],
                "generic_explanation_sentences": grounding["generic_explanation_sentences"],
                "action_mentions_selected_root": grounding["action_mentions_selected_root"],
                "explanation_grounded_score": grounding["explanation_grounded_score"],
                "explanation_grounded_pass": grounding["explanation_grounded_pass"],
                "explanation_trustworthy": bool(
                    hit_at_1
                    and grounding["explanation_grounded_pass"]
                    and len(hallucinated) == 0
                ),
            }
        )
    return rows


def evaluate_reports(payloads: list[dict[str, Any]], reports: list[dict[str, Any]], backend: str) -> dict[str, Any]:
    rows = build_report_quality_rows(payloads, reports)
    df = pd.DataFrame(rows)
    if df.empty:
        return {
            "backend": backend,
            "reported_events": 0,
            "quality": {},
            "rows": rows,
        }
    uncertain_mask = df["adjudication_decision_type"] == "uncertain"
    keep_mask = df["adjudication_decision_type"] == "keep"
    wrong_mask = ~df["hit_at_1"]
    return {
        "backend": backend,
        "reported_events": int(len(df)),
        "root_hit_at_1": float(df["hit_at_1"].mean()),
        "true_root_in_report_chain_rate": float(df["true_root_in_chain"].mean()),
        "has_explanation_rate": float(df["has_explanation"].mean()),
        "has_actions_rate": float(df["has_actions"].mean()),
        "has_limitations_rate": float(df["has_limitations"].mean()),
        "template_repair_rate": float(df["used_template_repair"].mean()),
        "explanation_repair_rate": float(df["used_explanation_repair"].mean()),
        "root_freeze_repair_rate": float(df["used_root_freeze_repair"].mean()),
        "hallucinated_metric_event_rate": float((df["hallucinated_metric_count"] > 0).mean()),
        "explanation_mentions_selected_root_rate": float(df["explanation_mentions_selected_root"].mean()),
        "evidence_reference_event_rate": float((df["valid_evidence_reference_count"] > 0).mean()),
        "avg_evidence_bullet_reference_rate": float(df["evidence_bullet_reference_rate"].mean()),
        "invalid_evidence_reference_event_rate": float((df["invalid_evidence_reference_count"] > 0).mean()),
        "unsupported_directional_claim_event_rate": float((df["unsupported_directional_claim_count"] > 0).mean()),
        "unsupported_comparative_claim_event_rate": float((df["unsupported_comparative_claim_count"] > 0).mean()),
        "generic_explanation_event_rate": float((df["generic_explanation_sentence_count"] > 0).mean()),
        "action_mentions_selected_root_rate": float(df["action_mentions_selected_root"].mean()),
        "avg_explanation_grounded_score": float(df["explanation_grounded_score"].mean()),
        "explanation_grounded_pass_rate": float(df["explanation_grounded_pass"].mean()),
        "explanation_trustworthy_rate": float(df["explanation_trustworthy"].mean()),
        "avg_chain_length": float(df["chain_length"].mean()),
        "true_root_in_topk_rate": float(df["true_root_in_topk"].mean()),
        "recoverable_by_chain_or_topk_rate": float((df["true_root_in_chain"] | df["true_root_in_topk"]).mean()),
        "rerank_changed_rate": float(df["rerank_changed"].mean()),
        "clean_adjudication_uncertain_rate": float(uncertain_mask.mean()),
        "clean_adjudication_keep_rate": float(keep_mask.mean()),
        "clean_adjudication_uncertain_events": int(uncertain_mask.sum()),
        "clean_adjudication_keep_events": int(keep_mask.sum()),
        "clean_adjudication_uncertain_root_hit_at_1": float(df.loc[uncertain_mask, "hit_at_1"].mean())
        if bool(uncertain_mask.any())
        else None,
        "clean_adjudication_keep_root_hit_at_1": float(df.loc[keep_mask, "hit_at_1"].mean())
        if bool(keep_mask.any())
        else None,
        "clean_adjudication_uncertain_wrong_root_precision": float((uncertain_mask & wrong_mask).sum() / uncertain_mask.sum())
        if bool(uncertain_mask.any())
        else None,
        "clean_adjudication_wrong_root_uncertain_capture_rate": float((uncertain_mask & wrong_mask).sum() / wrong_mask.sum())
        if bool(wrong_mask.any())
        else None,
        "rerank_changed_hit_at_1": float(df.loc[df["rerank_changed"], "hit_at_1"].mean())
        if bool(df["rerank_changed"].any())
        else None,
        "issue_breakdown": {key: int(value) for key, value in df["issue_type"].value_counts().to_dict().items()},
        "explanation_repair_breakdown": {
            key: int(value)
            for key, value in (
                df.loc[df["used_explanation_repair"], "explanation_repair_reasons"]
                .replace("", "unknown")
                .value_counts()
                .to_dict()
                .items()
            )
        },
        "root_freeze_repair_breakdown": {
            key: int(value)
            for key, value in (
                df.loc[df["used_root_freeze_repair"], "root_freeze_repair_reasons"]
                .replace("", "unknown")
                .value_counts()
                .to_dict()
                .items()
            )
        },
        "explanation_failure_breakdown": {
            "missing_evidence_reference": int((df["valid_evidence_reference_count"] == 0).sum()),
            "invalid_evidence_reference": int((df["invalid_evidence_reference_count"] > 0).sum()),
            "unsupported_directional_claim": int((df["unsupported_directional_claim_count"] > 0).sum()),
            "unsupported_comparative_claim": int((df["unsupported_comparative_claim_count"] > 0).sum()),
            "generic_explanation": int((df["generic_explanation_sentence_count"] > 0).sum()),
            "action_missing_selected_root": int((~df["action_mentions_selected_root"]).sum()),
            "wrong_root": int((~df["hit_at_1"]).sum()),
        },
        "by_true_root": {
            root: {
                "events": int(len(group)),
                "root_hit_at_1": float(group["hit_at_1"].mean()),
                "true_root_in_report_chain_rate": float(group["true_root_in_chain"].mean()),
                "true_root_in_topk_rate": float(group["true_root_in_topk"].mean()),
            }
            for root, group in df.groupby("true_root_canonical")
            if root
        },
        "by_selected_root": {
            root: {
                "events": int(len(group)),
                "root_hit_at_1": float(group["hit_at_1"].mean()),
                "true_root_in_report_chain_rate": float(group["true_root_in_chain"].mean()),
            }
            for root, group in df.groupby("selected_root_metric")
            if root
        },
        "top_confusion_pairs": [
            {
                "true_root_canonical": str(index[0]),
                "selected_root_metric": str(index[1]),
                "events": int(value),
            }
            for index, value in (
                df.loc[~df["hit_at_1"]]
                .groupby(["true_root_canonical", "selected_root_metric"])
                .size()
                .sort_values(ascending=False)
                .head(15)
                .items()
            )
        ],
        "problem_examples": rows[:20],
    }


def write_markdown(path: Path, reports: list[dict[str, Any]], payloads: list[dict[str, Any]], metadata: dict[str, Any]) -> None:
    lines = [
        "# FoundRoot RCA Explanation Report",
        "",
        f"- Backend: `{metadata.get('backend')}`",
        f"- Backend status: `{metadata.get('backend_status')}`",
        f"- Input events: `{metadata.get('input_events')}`",
        f"- Reported events: `{metadata.get('reported_events')}`",
        f"- Module trace: `{' -> '.join(MODULE_TRACE)}`",
        "",
        "This fifth module treats AMTrace and modules 1-4 as read-only inputs.",
        "",
    ]
    for payload, report in zip(payloads, reports):
        tr = payload.get("time_range", {})
        grounding = assess_explanation_grounding(payload, report)
        lines.extend(
            [
                f"## Incident {payload.get('incident_id')}",
                "",
                f"- Node: `{payload.get('node_id')}`",
                f"- Time range: `{tr.get('start_time')} ~ {tr.get('end_time')}`",
                f"- Selected root: `{report.get('selected_root_metric')}`",
                f"- Confidence: `{safe_round(report.get('confidence'), 4, 0.0)}`",
                f"- Evidence chain: `{chain_text(split_chain(report.get('evidence_chain')))}`",
                f"- Explanation grounded score: `{grounding.get('explanation_grounded_score')}`",
                f"- Explanation grounded pass: `{grounding.get('explanation_grounded_pass')}`",
                "",
                "### Explanation",
                "",
                str(report.get("explanation", "")),
                "",
                "### Evidence",
                "",
            ]
        )
        for item in report.get("evidence_bullets") or []:
            lines.append(f"- {item}")
        lines.extend(["", "### Recommended Actions", ""])
        for item in report.get("recommended_actions") or []:
            lines.append(f"- {item}")
        lines.extend(["", "### Limitations", ""])
        for item in report.get("limitations") or []:
            lines.append(f"- {item}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run FifthModule FoundRoot reporter on FourthModule strict CoE outputs.")
    parser.add_argument("--backend", choices=["template", "inspect", "transformers", "vllm"], default="template")
    parser.add_argument("--input-jsonl", type=Path, default=DEFAULT_INPUT_JSONL)
    parser.add_argument("--coe-chains", type=Path, default=DEFAULT_COE_CHAINS)
    parser.add_argument("--coe-summary", type=Path, default=DEFAULT_COE_SUMMARY)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--event-limit", type=int, default=20, help="0 means all events.")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--language", choices=["zh", "en"], default="zh")
    parser.add_argument("--root-rerank-mode", choices=["none", "graph_direct_margin", "graph_direct_prefer"], default="none")
    parser.add_argument("--root-rerank-margin", type=float, default=0.13)
    parser.add_argument("--clean-uncertain-threshold", type=float, default=0.55)
    parser.add_argument("--clean-uncertain-top1-margin", type=float, default=0.03)
    parser.add_argument("--clean-uncertain-low-selection-score", type=float, default=0.62)
    parser.add_argument("--clean-uncertain-low-root-score", type=float, default=0.35)
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--local-files-only", action="store_true")
    parser.add_argument("--allow-download", action="store_true")
    parser.add_argument("--trust-remote-code", action="store_true")
    parser.add_argument("--device-map", default="auto")
    parser.add_argument("--torch-dtype", choices=["bfloat16", "float16"], default="bfloat16")
    parser.add_argument("--max-input-tokens", type=int, default=4096)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--top-p", type=float, default=0.9)
    parser.add_argument("--no-json-prefill", action="store_true", help="Disable the '{' JSON prefill for real model backends.")
    parser.add_argument("--no-chat-template", action="store_true", help="Disable tokenizer chat_template rendering for real model backends.")
    parser.add_argument("--tensor-parallel-size", type=int, default=2)
    parser.add_argument("--vllm-dtype", default="bfloat16")
    parser.add_argument("--gpu-memory-utilization", type=float, default=0.86)
    parser.add_argument("--max-model-len", type=int, default=8192)
    parser.add_argument("--download-dir", default="")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    started = time.perf_counter()
    if args.allow_download:
        args.local_files_only = False
    elif args.backend in {"transformers", "vllm"} and not args.local_files_only:
        # Avoid accidental 30GB downloads unless the caller opts in.
        args.local_files_only = True
    args.json_prefill = args.backend in {"transformers", "vllm"} and not args.no_json_prefill
    args.use_chat_template = args.backend in {"transformers", "vllm"} and not args.no_chat_template

    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.backend == "inspect":
        inspection = inspect_environment(args.model_id, args.output_dir)
        metadata = {
            "stage": "fifth_module_foundroot_reporter",
            "created_at": now(),
            "backend": "inspect",
            "backend_status": "inspection_complete",
            "model_id": args.model_id,
            "runtime_seconds": round(time.perf_counter() - started, 6),
            "created_outputs": {
                "environment_inspection": str(args.output_dir / "foundroot_environment_inspection.json"),
            },
            "inspection_summary": {
                "torch_available": inspection.get("dependencies", {}).get("torch", {}).get("available"),
                "transformers_available": inspection.get("dependencies", {}).get("transformers", {}).get("available"),
                "vllm_available": inspection.get("dependencies", {}).get("vllm", {}).get("available"),
                "gpu_device_count": inspection.get("gpu", {}).get("device_count"),
                "local_cache_entries": len(inspection.get("huggingface", {}).get("local_cache", []) or []),
            },
        }
        write_json(args.output_dir / "metadata.json", metadata)
        print(json.dumps(metadata, indent=2, ensure_ascii=False))
        return

    records = read_jsonl(args.input_jsonl, args.event_limit)
    coe_rows = load_coe_truth(args.coe_chains)
    coe_summary = read_json(args.coe_summary, default={})
    payloads = [build_foundroot_payload(record, coe_rows, args) for record in records]
    prompts = [build_prompt(payload, language=args.language) for payload in payloads]

    payload_path = args.output_dir / "foundroot_prompt_payload.jsonl"
    prompt_path = args.output_dir / "foundroot_prompts.jsonl"
    write_jsonl(payload_path, [prompt_payload(payload) for payload in payloads])
    write_jsonl(prompt_path, [{"incident_id": p["incident_id"], "prompt": prompt} for p, prompt in zip(payloads, prompts)])

    backend_details: dict[str, Any] = {}
    if args.backend == "template":
        generation = run_template_backend(payloads)
    elif args.backend == "transformers":
        generation = run_transformers_backend(payloads, prompts, args)
    else:
        generation = run_vllm_backend(payloads, prompts, args)
    reports = generation.reports
    if generation.backend_details:
        backend_details.update(generation.backend_details)
    if generation.backend_status.startswith("failed"):
        reports = [template_report(payload) for payload in payloads]
        for report in reports:
            report["used_template_repair"] = True
            report["backend_error"] = generation.backend_error
    reports = [maybe_repair_explanation(payload, report) for payload, report in zip(payloads, reports)]

    enriched_reports = []
    for payload, report in zip(payloads, reports):
        enriched = {
            "incident_id": payload.get("incident_id"),
            "node_id": payload.get("node_id"),
            "time_range": payload.get("time_range"),
            "model_name": payload.get("model_name"),
            "backend": args.backend,
            "backend_status": generation.backend_status,
            "module_trace": MODULE_TRACE,
            "report": report,
            "evaluation_truth": payload.get("evaluation_truth"),
            "prompt_policy": payload.get("prompt_policy"),
        }
        enriched_reports.append(enriched)

    report_path = args.output_dir / "foundroot_report.json"
    markdown_path = args.output_dir / "RCA_REPORT.md"
    quality_path = args.output_dir / "report_quality_summary.json"
    quality_rows_path = args.output_dir / "report_quality_rows.csv"
    metadata_path = args.output_dir / "metadata.json"
    write_json(report_path, enriched_reports)
    quality = evaluate_reports(payloads, reports, args.backend)
    write_json(quality_path, quality)
    pd.DataFrame(build_report_quality_rows(payloads, reports)).to_csv(quality_rows_path, index=False)

    metadata = {
        "stage": "fifth_module_foundroot_reporter",
        "created_at": now(),
        "backend": args.backend,
        "backend_status": generation.backend_status,
        "backend_error": generation.backend_error,
        "backend_details": backend_details,
        "model_id": args.model_id,
        "input_events": len(records),
        "reported_events": len(reports),
        "event_limit": args.event_limit,
        "root_rerank_mode": args.root_rerank_mode,
        "root_rerank_margin": args.root_rerank_margin,
        "root_selection_policy": {
            "clean_no_rerank_mode": args.root_rerank_mode == "none",
            "model_root_override_allowed": args.root_rerank_mode != "none",
            "root_selection_frozen_after_generation": args.root_rerank_mode == "none",
            "current_event_graph_used_for_root_selection": args.root_rerank_mode != "none",
            "graph_assisted_mode_is_upper_bound": args.root_rerank_mode != "none",
            "clean_adjudication_changes_root": False,
            "clean_uncertain_threshold": args.clean_uncertain_threshold,
            "clean_uncertain_top1_margin": args.clean_uncertain_top1_margin,
            "clean_uncertain_low_selection_score": args.clean_uncertain_low_selection_score,
            "clean_uncertain_low_root_score": args.clean_uncertain_low_root_score,
        },
        "json_prefill": args.json_prefill,
        "use_chat_template": args.use_chat_template,
        "runtime_seconds": round(time.perf_counter() - started, 6),
        "inputs": {
            "foundroot_evidence_input": str(args.input_jsonl),
            "coe_evidence_chains": str(args.coe_chains),
            "coe_performance_summary": str(args.coe_summary),
        },
        "read_only_upstream": {
            "dataset": True,
            "first_module": True,
            "second_module": True,
            "third_module": True,
            "fourth_module": True,
        },
        "created_outputs": {
            "foundroot_prompt_payload": str(payload_path),
            "foundroot_prompts": str(prompt_path),
            "foundroot_report": str(report_path),
            "rca_report_markdown": str(markdown_path),
            "report_quality_summary": str(quality_path),
            "report_quality_rows": str(quality_rows_path),
            "metadata": str(metadata_path),
        },
        "upstream_formal_metrics": {
            "fourth_module_chosen_root_hit_at_1": coe_summary.get("chosen_root_hit_at_1"),
            "fourth_module_true_root_in_chain_rate": coe_summary.get("true_root_in_selected_chain_rate"),
            "fourth_module_events_with_chain": coe_summary.get("events_with_chain"),
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "method_notes": [
            "The prompt hides evaluation truth fields; truth is used only for report-quality evaluation.",
            "The template backend is an evidence-grounded fallback, not real FoundRoot-14B inference.",
            "Real model backends default to local_files_only unless --allow-download is passed.",
            "Real model backends use a JSON '{' prefill by default to reduce non-JSON reasoning output.",
            "Transformers backend renders the tokenizer chat_template by default when available.",
            "Explanation quality is checked with evidence references, unsupported trend claims, generic wording, and action alignment.",
            "This module never writes to AMTrace or modules 1-4.",
        ],
    }
    write_markdown(markdown_path, reports, payloads, metadata)
    write_json(metadata_path, metadata)
    print(json.dumps(metadata, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
