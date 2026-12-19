#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import platform
import time
from pathlib import Path
from typing import Any

import pandas as pd


def split_pipe(value: Any) -> list[str]:
    if value is None or pd.isna(value):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in str(value).split("|"):
        item = item.strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def parse_scores(value: Any) -> dict[str, float]:
    if value is None or pd.isna(value) or str(value).strip() == "":
        return {}
    try:
        data = json.loads(str(value))
    except json.JSONDecodeError:
        return {}
    out: dict[str, float] = {}
    for key, val in data.items():
        try:
            score = float(val)
        except (TypeError, ValueError):
            continue
        if math.isfinite(score):
            out[str(key)] = score
    return out


def canonical(metric: str) -> str:
    return str(metric).replace("node__", "").replace("cgroup__", "")


def load_symptoms(path: Path, top_k: int) -> dict[str, list[dict[str, Any]]]:
    if not path.exists():
        return {}
    frame = pd.read_csv(path, dtype={"segment_id": "string"})
    if frame.empty or "channel_contribution_score" not in frame.columns:
        return {}
    frame["channel_contribution_score"] = pd.to_numeric(frame["channel_contribution_score"], errors="coerce").fillna(0.0)
    out: dict[str, list[dict[str, Any]]] = {}
    for segment_id, group in frame.groupby("segment_id", dropna=False):
        top = group.sort_values("channel_contribution_score", ascending=False).head(top_k)
        out[str(segment_id)] = [
            {
                "metric": str(row.metric_name),
                "canonical_metric": canonical(str(row.metric_name)),
                "score": float(row.channel_contribution_score),
            }
            for row in top.itertuples(index=False)
        ]
    return out


def score_eval(rows: pd.DataFrame) -> dict[str, Any]:
    ok = rows[rows["chain_status"].astype(str).eq("ok")].copy() if "chain_status" in rows else rows.copy()
    if ok.empty:
        return {
            "selected_events": int(len(rows)),
            "events_with_chain": 0,
            "events_without_chain": int(len(rows)),
            "chosen_root_hit_at_1": None,
            "true_root_in_selected_chain_rate": None,
        }
    return {
        "selected_events": int(len(rows)),
        "events_with_chain": int(len(ok)),
        "events_without_chain": int(len(rows) - len(ok)),
        "chain_status_counts": ok["chain_status"].value_counts().to_dict(),
        "chain_source_counts": ok["chain_source"].value_counts().to_dict(),
        "mean_chain_length": float(ok["chain_length"].mean()),
        "graph_supported_chain_rate": 0.0,
        "non_fallback_chain_rate": 1.0,
        "two_hop_or_longer_rate": float((ok["chain_length"] >= 2).mean()),
        "domain_template_edge_rate": 1.0,
        "aerca_top1_hit_at_1_on_chained_events": float(ok["hit_at_1"].mean()),
        "chosen_root_hit_at_1": float(ok["hit_at_1"].mean()),
        "true_root_in_selected_chain_rate": float(ok["true_root_in_chain"].mean()),
        "reranked_event_rate": 0.0,
        "rerank_improved_events": 0,
        "rerank_worsened_events": 0,
        "rerank_net_gain_events": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build v3-native clean/no-rerank CoE compatibility outputs.")
    parser.add_argument("--third-output", type=Path, required=True)
    parser.add_argument("--first-segment-features", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-name", default="v2_round2_compat_on_v3")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--reuse-existing", action="store_true", help="Do not overwrite a complete existing compat output.")
    args = parser.parse_args()

    chains_path = args.output_dir / "coe_evidence_chains.csv"
    jsonl_path = args.output_dir / "foundroot_evidence_input.jsonl"
    summary_path = args.output_dir / "coe_performance_summary.json"
    metadata_path = args.output_dir / "metadata.json"
    if args.reuse_existing and chains_path.exists() and jsonl_path.exists() and summary_path.exists():
        print(json.dumps({"reused_existing": str(args.output_dir)}, ensure_ascii=False))
        return

    started = time.perf_counter()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    topk = pd.read_csv(args.third_output / "root_metric_topk_final.csv", dtype={"segment_id": "string", "node_id": "string"})
    eval_path = args.third_output / "aerca_evaluation_rows.csv"
    eval_rows = pd.read_csv(eval_path, dtype={"segment_id": "string", "node_id": "string"}) if eval_path.exists() else pd.DataFrame()
    eval_by_segment = {str(row.segment_id): row for row in eval_rows.itertuples(index=False)} if not eval_rows.empty else {}
    symptoms = load_symptoms(args.first_segment_features, args.top_k)

    chain_rows: list[dict[str, Any]] = []
    payloads: list[dict[str, Any]] = []
    for row in topk.itertuples(index=False):
        segment_id = str(row.segment_id)
        final_metrics = split_pipe(getattr(row, "final_top_metrics", ""))
        if not final_metrics:
            continue
        chosen = final_metrics[0]
        scores = parse_scores(getattr(row, "final_scores_json", ""))
        symptom_items = symptoms.get(segment_id, [])
        symptom_metric = symptom_items[0]["metric"] if symptom_items else chosen
        chain = [chosen, symptom_metric] if symptom_metric != chosen else [chosen, f"node__{chosen}"]
        truth = eval_by_segment.get(segment_id)
        root_metric = str(getattr(truth, "evaluation_root_metric", "")) if truth is not None else ""
        root_type = str(getattr(truth, "evaluation_root_type", "")) if truth is not None else ""
        hit = int(root_metric == chosen) if root_metric else 0
        true_in_chain = int(root_metric in {canonical(item) for item in chain} or root_metric in chain) if root_metric else 0
        score = float(scores.get(chosen, 1.0))
        chain_row = {
            "event_id": segment_id,
            "segment_id": segment_id,
            "node_id": row.node_id,
            "split": row.split,
            "model_name": args.model_name,
            "root_type": root_type,
            "root_metric": root_metric,
            "true_root_canonical": canonical(root_metric) if root_metric else "",
            "aerca_top1_metric": chosen,
            "aerca_top1_canonical": canonical(chosen),
            "chosen_root_metric": chosen,
            "chosen_root_canonical": canonical(chosen),
            "chosen_root_rank": 1,
            "chosen_root_score": round(score, 6),
            "chosen_root_source": "aerca_v3_compat_clean",
            "root_selection": "aerca_top1_clean_no_rerank",
            "evidence_chain": " -> ".join(chain),
            "chain_length": len(chain),
            "chain_score": round(score, 6),
            "graph_score": 0.0,
            "candidate_selection_score": round(score, 6),
            "chain_source": "v3_virtual_symptom_template",
            "edge_confidences": "0.65",
            "symptom_metrics": "|".join(item["metric"] for item in symptom_items),
            "has_real_graph_edge": False,
            "has_virtual_template_edge": True,
            "chain_status": "ok",
            "hit_at_1": hit,
            "true_root_in_chain": true_in_chain,
        }
        chain_rows.append(chain_row)

        root_topk = [
            {
                "metric": metric,
                "canonical_metric": canonical(metric),
                "rank": rank,
                "score": float(scores.get(metric, 1.0 / rank)),
                "source": "aerca_v3_compat",
                "chain_source": "v3_virtual_symptom_template",
                "candidate_selection_score": float(scores.get(metric, 1.0 / rank)),
            }
            for rank, metric in enumerate(final_metrics[: args.top_k], start=1)
        ]
        payloads.append(
            {
                "incident_id": segment_id,
                "node_id": row.node_id,
                "time_range": {"start_time": getattr(row, "start_time", ""), "end_time": getattr(row, "end_time", "")},
                "model_name": args.model_name,
                "root_selection": "aerca_top1_clean_no_rerank",
                "root_metric_topk": root_topk,
                "candidate_contrast": [],
                "selection_details": {"policy": "aerca_top1_clean_no_rerank"},
                "selected_root_metric": chosen,
                "evidence_chain": chain,
                "edge_evidence": [
                    {
                        "src_metric": chain[0],
                        "dst_metric": chain[1],
                        "edge_type": "v3_observed_symptom_template",
                        "edge_quality": "B",
                        "edge_confidence_v2": 0.65,
                        "edge_is_virtual": True,
                        "evidence": "v3 clean compatibility evidence; virtual symptom-support edge",
                        "in_selected_chain": True,
                    }
                ],
                "metric_observations": [
                    {"metric": chosen, "canonical_metric": canonical(chosen), "role": "selected_root", "rank": 1, "score": score},
                    *[
                        {
                            "metric": item["metric"],
                            "canonical_metric": item["canonical_metric"],
                            "role": "observed_symptom",
                            "rank": idx,
                            "score": item["score"],
                        }
                        for idx, item in enumerate(symptom_items, start=1)
                    ],
                ],
                "module_trace": ["HGB", "PyRCA", "AERCA", "CoE"],
                "evaluation_truth": {"root_metric": root_metric, "root_type": root_type},
                "notes": [
                    "v3-native compatibility output; evaluation truth is supplied only for quality scoring.",
                    "Clean/no-rerank mode freezes the FourthModule selected root for FoundRoot.",
                ],
            }
        )

    chain_df = pd.DataFrame(chain_rows)
    chain_df.to_csv(chains_path, index=False)
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for payload in payloads:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    summary = score_eval(chain_df)
    summary["runtime_seconds"] = time.perf_counter() - started
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metadata_path.write_text(
        json.dumps(
            {
                "stage": "fourth_module_v3_native_compat_clean_no_rerank",
                "inputs": {
                    "third_module": str(args.third_output),
                    "first_module_segment_features": str(args.first_segment_features),
                },
                "outputs": {
                    "coe_evidence_chains": str(chains_path),
                    "foundroot_evidence_input": str(jsonl_path),
                    "summary": str(summary_path),
                },
                "root_selection": "aerca_top1_clean_no_rerank",
                "original_v2_outputs_modified": False,
                "environment": {"python": platform.python_version()},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
