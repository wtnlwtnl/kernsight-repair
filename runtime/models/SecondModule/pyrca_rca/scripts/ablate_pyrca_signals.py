# -*- coding: utf-8 -*-
import argparse
import json
import platform
import time
from pathlib import Path

import pandas as pd

import rerank_pyrca_outputs as rerank


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PIPELINE_ROOT / "outputs" / "pyrca_round2_eventop_ablation"


def _weights_json(weights):
    return json.dumps({name: float(weights.get(name, 0.0)) for name in rerank.SIGNALS}, ensure_ascii=False, sort_keys=True)


def _summary_columns(prefix, summary):
    return {
        f"{prefix}_events_ok": summary.get("events_ok"),
        f"{prefix}_hit_at_1": summary.get("RootMetric Hit@1"),
        f"{prefix}_hit_at_3": summary.get("RootMetric Hit@3"),
        f"{prefix}_hit_at_5": summary.get("RootMetric Hit@5"),
        f"{prefix}_mrr": summary.get("MRR"),
        f"{prefix}_ndcg_at_5": summary.get("NDCG@5"),
    }


def _grid_search(records, grid_step, top_k, predicate):
    best = None
    candidate_count = 0
    for weights in rerank._generate_weight_grid(grid_step):
        if not predicate(weights):
            continue
        candidate_count += 1
        summary = rerank._evaluate_records(records, weights, top_k)
        objective = rerank._objective_tuple(summary)
        if best is None or objective > best["objective"]:
            best = {"weights": weights, "summary": summary, "objective": objective}
    if best is None:
        raise ValueError("No weights matched a constraint.")
    best["candidate_count"] = candidate_count
    return best


def _add_fixed(rows, name, weights, val_records, test_records, top_k):
    val_summary = rerank._evaluate_records(val_records, weights, top_k)
    test_summary = rerank._evaluate_records(test_records, weights, top_k)
    rows.append(
        {
            "experiment": name,
            "selection": "fixed",
            "candidate_count": 1,
            "weights_json": _weights_json(weights),
            **_summary_columns("val", val_summary),
            **_summary_columns("test", test_summary),
        }
    )


def _add_tuned(rows, name, predicate, val_records, test_records, grid_step, top_k):
    best = _grid_search(val_records, grid_step, top_k, predicate)
    weights = best["weights"]
    test_summary = rerank._evaluate_records(test_records, weights, top_k)
    rows.append(
        {
            "experiment": name,
            "selection": "val_grid",
            "candidate_count": best["candidate_count"],
            "weights_json": _weights_json(weights),
            **_summary_columns("val", best["summary"]),
            **_summary_columns("test", test_summary),
        }
    )


def _nonzero(weights, name):
    return float(weights.get(name, 0.0)) > 1e-12


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--val-input", type=Path, required=True)
    parser.add_argument("--test-input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--grid-step", type=float, default=0.1)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    started = time.perf_counter()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    val_df = rerank._read_input(args.val_input)
    test_df = rerank._read_input(args.test_input)
    val_records = rerank._prepare_records(val_df)
    test_records = rerank._prepare_records(test_df)

    rows = []
    zero = {name: 0.0 for name in rerank.SIGNALS}
    for name in rerank.SIGNALS:
        weights = zero.copy()
        weights[name] = 1.0
        _add_fixed(rows, f"{name}_only", weights, val_records, test_records, args.top_k)

    _add_fixed(rows, "deviation_directional_equal", {"raw": 0.0, "deviation": 0.5, "directional": 0.5, "hgb": 0.0}, val_records, test_records, args.top_k)
    _add_fixed(rows, "deviation_hgb_equal", {"raw": 0.0, "deviation": 0.5, "directional": 0.0, "hgb": 0.5}, val_records, test_records, args.top_k)
    _add_fixed(rows, "directional_hgb_equal", {"raw": 0.0, "deviation": 0.0, "directional": 0.5, "hgb": 0.5}, val_records, test_records, args.top_k)

    _add_tuned(rows, "val_tuned_unrestricted", lambda w: True, val_records, test_records, args.grid_step, args.top_k)
    _add_tuned(rows, "val_tuned_no_raw", lambda w: not _nonzero(w, "raw"), val_records, test_records, args.grid_step, args.top_k)
    _add_tuned(rows, "val_tuned_no_hgb", lambda w: not _nonzero(w, "hgb"), val_records, test_records, args.grid_step, args.top_k)
    _add_tuned(rows, "val_tuned_no_deviation", lambda w: not _nonzero(w, "deviation"), val_records, test_records, args.grid_step, args.top_k)
    _add_tuned(rows, "val_tuned_no_directional", lambda w: not _nonzero(w, "directional"), val_records, test_records, args.grid_step, args.top_k)
    _add_tuned(rows, "val_tuned_raw_at_least_0.1", lambda w: float(w.get("raw", 0.0)) >= 0.1, val_records, test_records, args.grid_step, args.top_k)
    _add_tuned(rows, "val_tuned_raw_at_least_0.2", lambda w: float(w.get("raw", 0.0)) >= 0.2, val_records, test_records, args.grid_step, args.top_k)

    out = pd.DataFrame(rows)
    out = out.sort_values(["test_hit_at_1", "test_mrr", "test_ndcg_at_5"], ascending=[False, False, False]).reset_index(drop=True)
    out.insert(0, "test_rank", range(1, len(out) + 1))
    out.to_csv(output_dir / "ablation_results.csv", index=False)

    summary = {
        "task": "Ablate PyRCA reranking signals with val-only selection for tuned variants",
        "runtime_seconds": time.perf_counter() - started,
        "args": {
            "val_input": str(args.val_input),
            "test_input": str(args.test_input),
            "output_dir": str(output_dir),
            "grid_step": args.grid_step,
            "top_k": args.top_k,
        },
        "best_by_test_hit_at_1": out.iloc[0].to_dict() if not out.empty else {},
        "results": rows,
        "label_leakage_guard": {
            "fixed_experiments_use_labels_for_selection": False,
            "tuned_experiments_selection_split": "val",
            "test_used_for_selection": False,
            "graph_direct_used": False,
            "test_labels_used_for_metrics_only": True,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
    }
    with (output_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
