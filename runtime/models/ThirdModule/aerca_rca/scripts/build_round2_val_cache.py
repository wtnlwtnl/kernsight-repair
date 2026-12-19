# -*- coding: utf-8 -*-
import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd


MODULE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
SECOND_MODULE_ROOT = REPO_ROOT / "models" / "SecondModule" / "pyrca_rca"

DEFAULT_UNIFIED_INPUT = SECOND_MODULE_ROOT / "outputs" / "inputs" / "event_oracle_round2" / "unified_event_inputs.csv"
DEFAULT_SELECTED_CONFIG = SECOND_MODULE_ROOT / "outputs" / "final_event_oracle_round2" / "selected_config.json"
DEFAULT_BASE_DIR = MODULE_ROOT / "outputs" / "validation" / "cache" / "event_oracle_base_val"
DEFAULT_FINAL_DIR = MODULE_ROOT / "outputs" / "validation" / "cache" / "event_oracle_final_val"

RUN_PYRCA_SCRIPT = SECOND_MODULE_ROOT / "scripts" / "run_pyrca_amtrace.py"
RERANK_SCRIPT = SECOND_MODULE_ROOT / "scripts" / "rerank_pyrca_outputs.py"


def _load_rerank_module():
    spec = importlib.util.spec_from_file_location("second_module_rerank_pyrca_outputs", RERANK_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load rerank module from {RERANK_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _val_event_count(input_path, model_name):
    usecols = ["split", "model_name"]
    df = pd.read_csv(input_path, usecols=usecols, dtype={"split": "string", "model_name": "string"})
    mask = (df["split"].astype(str) == "val") & (df["model_name"].astype(str).str.lower() == model_name.lower())
    return int(mask.sum())


def _run_base_pyrca(args, event_count):
    base_topk = args.base_dir / "pyrca_root_metric_topk.csv"
    if base_topk.exists() and not args.force:
        return False

    args.base_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(RUN_PYRCA_SCRIPT),
        "--input-file",
        str(args.unified_input),
        "--model",
        args.model_name,
        "--split",
        "val",
        "--event-limit",
        str(event_count),
        "--top-k",
        str(args.top_k),
        "--candidate-limit",
        str(args.candidate_limit),
        "--candidate-policy",
        "root_plus_deviation",
        "--rerank-policy",
        "none",
        "--output-dir",
        str(args.base_dir),
    ]
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)
    return True


def _load_selected_weights(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    weights = config.get("weights") or {}
    if not weights:
        raise ValueError(f"No selected weights found in {path}")
    return {
        "raw": float(weights.get("raw", 0.0)),
        "deviation": float(weights.get("deviation", 0.0)),
        "directional": float(weights.get("directional", 0.0)),
        "onset": float(weights.get("onset", 0.0)),
        "hgb": float(weights.get("hgb", 0.0)),
    }


def _write_fixed_weight_val_topk(args, weights):
    final_topk = args.final_dir / "pyrca_root_metric_topk.csv"
    if final_topk.exists() and not args.force:
        return False

    args.final_dir.mkdir(parents=True, exist_ok=True)
    rerank = _load_rerank_module()
    base_topk = args.base_dir / "pyrca_root_metric_topk.csv"
    val_df = rerank._read_input(base_topk)
    val_records = rerank._prepare_records(val_df)
    val_output = rerank._annotate_dataframe(val_df, val_records, weights, args.top_k, "val_fixed_second_module_weights")
    val_output.to_csv(final_topk, index=False)

    val_summary = rerank._evaluate_records(val_records, weights, args.top_k)
    summary = {
        **val_summary,
        "split": "val",
        "top_k": args.top_k,
        "rerank_policy": "val_fixed_second_module_weights",
        "selected_weights": weights,
        "selection_split": "val",
        "test_used_for_weight_selection": False,
        "source_selected_config": str(args.selected_config),
    }
    with (args.final_dir / "pyrca_metrics_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    metadata = {
        "task": "Build ThirdModule validation cache matching SecondModule final event-oracle weights",
        "inputs": {
            "unified_event_inputs": str(args.unified_input),
            "second_module_selected_config": str(args.selected_config),
            "base_val_topk": str(base_topk),
        },
        "outputs": {
            "val_topk": str(final_topk),
            "summary": str(args.final_dir / "pyrca_metrics_summary.json"),
            "metadata": str(args.final_dir / "metadata.json"),
        },
        "weights": weights,
        "label_leakage_guard": {
            "test_used_for_weight_selection": False,
            "test_rows_loaded": False,
            "label_fields_used_for_scoring": [],
            "label_fields_used_for_validation_metrics": ["root_metric", "root_type"],
            "note": "This cache applies the already selected SecondModule validation weights to validation rows only. Test rows are not read.",
        },
    }
    with (args.final_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--unified-input", type=Path, default=DEFAULT_UNIFIED_INPUT)
    parser.add_argument("--selected-config", type=Path, default=DEFAULT_SELECTED_CONFIG)
    parser.add_argument("--base-dir", type=Path, default=DEFAULT_BASE_DIR)
    parser.add_argument("--final-dir", type=Path, default=DEFAULT_FINAL_DIR)
    parser.add_argument("--model-name", default="hgb")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-limit", type=int, default=8)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    started = time.perf_counter()
    event_count = _val_event_count(args.unified_input, args.model_name)
    weights = _load_selected_weights(args.selected_config)
    base_ran = _run_base_pyrca(args, event_count)
    final_written = _write_fixed_weight_val_topk(args, weights)
    result = {
        "event_count": event_count,
        "weights": weights,
        "base_ran": base_ran,
        "final_written": final_written,
        "base_dir": str(args.base_dir),
        "final_dir": str(args.final_dir),
        "runtime_seconds": time.perf_counter() - started,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
