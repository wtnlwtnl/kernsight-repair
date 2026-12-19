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


def rank_of(target: str, metrics: list[str]) -> int | None:
    target = str(target)
    for idx, metric in enumerate(metrics, start=1):
        if str(metric) == target:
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


def metric_summary(rows: pd.DataFrame, prefix: str) -> dict[str, Any]:
    ok = rows[rows["status"].astype(str).eq("ok")].copy() if "status" in rows else rows.copy()
    if ok.empty:
        return {"events_ok": 0, "RootMetric Hit@1": None, "RootMetric Hit@3": None, "RootMetric Hit@5": None, "MRR": None, "NDCG@5": None}
    return {
        "events_ok": int(len(ok)),
        "RootMetric Hit@1": float(ok[f"{prefix}_hit_at_1"].mean()),
        "RootMetric Hit@3": float(ok[f"{prefix}_hit_at_3"].mean()),
        "RootMetric Hit@5": float(ok[f"{prefix}_hit_at_5"].mean()),
        "MRR": float(ok[f"{prefix}_mrr"].mean()),
        "NDCG@5": float(ok[f"{prefix}_ndcg_at_5"].mean()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build v3-native ThirdModule compatibility outputs from SecondModule top-k.")
    parser.add_argument("--second-output", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--dataset-revision", default="v3_native")
    parser.add_argument("--model-name", default="v2_round2_compat_on_v3")
    parser.add_argument("--reuse-existing", action="store_true", help="Do not overwrite a complete existing compat output.")
    args = parser.parse_args()

    topk_path = args.second_output / "pyrca_root_metric_topk.csv"
    eval_path = args.second_output / "pyrca_evaluation_rows.csv"
    summary_path = args.second_output / "pyrca_metrics_summary.json"
    output_topk = args.output_dir / "root_metric_topk_final.csv"
    output_eval = args.output_dir / "aerca_evaluation_rows.csv"
    output_summary = args.output_dir / "aerca_metrics_summary.json"
    output_metadata = args.output_dir / "metadata.json"
    if args.reuse_existing and output_topk.exists() and output_eval.exists() and output_summary.exists():
        print(json.dumps({"reused_existing": str(args.output_dir)}, ensure_ascii=False))
        return

    started = time.perf_counter()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    topk = pd.read_csv(topk_path, dtype={"segment_id": "string", "node_id": "string"})
    eval_rows = pd.read_csv(eval_path, dtype={"segment_id": "string", "node_id": "string"}) if eval_path.exists() else pd.DataFrame()

    output_rows: list[dict[str, Any]] = []
    for row in topk.itertuples(index=False):
        metrics = split_pipe(getattr(row, "pyrca_root_metric_topk", ""))
        scores = parse_scores(getattr(row, "pyrca_scores_json", ""))
        selected_scores = {metric: float(scores.get(metric, 1.0 / rank)) for rank, metric in enumerate(metrics, start=1)}
        output_rows.append(
            {
                "segment_id": row.segment_id,
                "node_id": row.node_id,
                "split": row.split,
                "split_semantic": row.split_semantic,
                "model_name": args.model_name,
                "start_time": getattr(row, "start_time", ""),
                "end_time": getattr(row, "end_time", ""),
                "status": getattr(row, "status", "ok"),
                "pyrca_top_metrics": "|".join(metrics),
                "final_top_metrics": "|".join(metrics),
                "final_scores_json": json.dumps(selected_scores, ensure_ascii=False),
                "selection_policy": "pyrca_order_preserved",
                "aerca_policy": "v3_native_compat_preserve_pyrca",
                "normal_points": getattr(row, "normal_points", ""),
                "abnormal_points": getattr(row, "abnormal_points", ""),
            }
        )

    final_topk = pd.DataFrame(output_rows)
    final_topk.to_csv(output_topk, index=False)

    if eval_rows.empty:
        eval_out = pd.DataFrame()
    else:
        top_map = final_topk.set_index("segment_id")[["pyrca_top_metrics", "final_top_metrics", "selection_policy"]].to_dict(orient="index")
        enriched: list[dict[str, Any]] = []
        for row in eval_rows.to_dict(orient="records"):
            item = dict(row)
            compat = top_map.get(str(item.get("segment_id")), {})
            before = split_pipe(compat.get("pyrca_top_metrics", ""))
            after = split_pipe(compat.get("final_top_metrics", ""))
            root = str(item.get("evaluation_root_metric", ""))
            before_rank = rank_of(root, before) if bool(item.get("matched", False)) and root else None
            after_rank = rank_of(root, after) if bool(item.get("matched", False)) and root else None
            before_scores = score_metrics(before_rank)
            after_scores = score_metrics(after_rank)
            item.update(
                {
                    "pyrca_top_metrics": "|".join(before),
                    "final_top_metrics": "|".join(after),
                    "selection_policy": compat.get("selection_policy", "pyrca_order_preserved"),
                    "before_rank_of_root_metric": before_rank if before_rank is not None else "",
                    "after_rank_of_root_metric": after_rank if after_rank is not None else "",
                    "before_hit_at_1": before_scores["hit_at_1"],
                    "after_hit_at_1": after_scores["hit_at_1"],
                    "before_hit_at_3": before_scores["hit_at_3"],
                    "after_hit_at_3": after_scores["hit_at_3"],
                    "before_hit_at_5": before_scores["hit_at_5"],
                    "after_hit_at_5": after_scores["hit_at_5"],
                    "before_mrr": before_scores["mrr"],
                    "after_mrr": after_scores["mrr"],
                    "before_ndcg_at_5": before_scores["ndcg_at_5"],
                    "after_ndcg_at_5": after_scores["ndcg_at_5"],
                }
            )
            enriched.append(item)
        eval_out = pd.DataFrame(enriched)
    eval_out.to_csv(output_eval, index=False)

    before = metric_summary(eval_out, "before") if not eval_out.empty else {}
    after = metric_summary(eval_out, "after") if not eval_out.empty else {}
    summary = {
        "stage": "Stage 3: AERCA v3-native compatibility review",
        "method": "compatibility pass-through over SecondModule v2 no-oracle candidate scores",
        "dataset_revision": args.dataset_revision,
        "policy": {
            "name": "v3_native_compat_preserve_pyrca",
            "test_used_for_selection": False,
        },
        "test_holdout": {
            "before_pyrca": before,
            "after_aerca": after,
            "delta": {
                key: (after.get(key) - before.get(key)) if isinstance(after.get(key), (int, float)) and isinstance(before.get(key), (int, float)) else None
                for key in set(before) | set(after)
            },
        },
        "input_second_module_summary": str(summary_path),
        "runtime_context": {
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
            "python": platform.python_version(),
            "runtime_seconds": time.perf_counter() - started,
        },
        "leakage_guard": {
            "runtime_outputs_contain_truth": False,
            "evaluation_rows_contain_truth": True,
            "test_used_for_selection": False,
        },
    }
    output_summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    output_metadata.write_text(
        json.dumps(
            {
                "stage": "third_module_v3_native_compat",
                "inputs": {"second_module": str(args.second_output)},
                "outputs": {
                    "root_metric_topk_final": str(output_topk),
                    "aerca_evaluation_rows": str(output_eval),
                    "summary": str(output_summary),
                },
                "original_v2_outputs_modified": False,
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
