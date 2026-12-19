# -*- coding: utf-8 -*-
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
MODELS_ROOT = REPO_ROOT / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.dataset_registry import get_dataset_spec  # noqa: E402


AMTRACE_OUTPUT = get_dataset_spec("amtrace-v2-complex").data_output_dir
EVENTS_PATH = AMTRACE_OUTPUT / "amtrace_kernel_events_audited.csv"

TSPULSE_OUTPUT = REPO_ROOT / "models" / "tspulse_smd_repro" / "outputs" / "amtrace_tspulse"
MOMENT_OUTPUT = REPO_ROOT / "models" / "MOMENT-SMD-PRO46-repro" / "outputs"
HGB_OUTPUTS_ROOT = REPO_ROOT / "models" / "FirstModule" / "hgb_detector" / "outputs"
HGB_ROUND2_EVENTOP_OUTPUT = HGB_OUTPUTS_ROOT / "final_round2_eventop"
HGB_OUTPUT = HGB_ROUND2_EVENTOP_OUTPUT

OUTPUT_DIR = PIPELINE_ROOT / "outputs" / "rca_inputs"

EVENT_COLUMNS = [
    "event_id",
    "node_id",
    "split",
    "start_t_window",
    "end_t_window",
    "root_type",
    "root_metric",
    "label_confidence_v2",
    "label_quality",
    "suggested_root_metric_top3",
]

REQUIRED_OUTPUT_COLUMNS = [
    "event_id",
    "node_id",
    "split",
    "start_time",
    "end_time",
    "root_type",
    "root_metric",
    "model_name",
    "event_score",
    "predicted_top_metrics",
    "predicted_symptom_top_metrics",
    "root_candidate_scores_json",
    "suggested_root_metric_top3",
]


def _read_events(events_path=EVENTS_PATH):
    events = pd.read_csv(
        events_path,
        usecols=EVENT_COLUMNS,
        dtype={"event_id": "string", "node_id": "string", "split": "string"},
    )
    events = events.rename(columns={"start_t_window": "start_time", "end_t_window": "end_time"})
    events["start_time"] = pd.to_numeric(events["start_time"], errors="coerce")
    events["end_time"] = pd.to_numeric(events["end_time"], errors="coerce")
    return events


def _model_config(model_name, hgb_output_dir=None, prefer_label_free_predictions=True):
    if model_name == "tspulse":
        return {
            "model_name": "tspulse",
            "event_scores": TSPULSE_OUTPUT / "event_scores.csv",
            "event_predictions": None,
            "channel_files": [],
            "channel_parts": sorted(TSPULSE_OUTPUT.glob("channel_scores.csv.part-*")),
        }
    if model_name == "moment":
        return {
            "model_name": "moment",
            "event_scores": MOMENT_OUTPUT / "event_scores.csv",
            "event_predictions": None,
            "channel_files": [],
            "channel_parts": sorted(MOMENT_OUTPUT.glob("channel_scores.csv.part-*")),
        }
    if model_name == "hgb":
        output_dir = Path(hgb_output_dir) if hgb_output_dir else HGB_OUTPUT
        event_predictions = output_dir / "event_predictions.csv"
        event_scores = output_dir / "event_scores.csv"
        return {
            "model_name": "hgb",
            "event_scores": event_scores,
            "event_predictions": event_predictions if prefer_label_free_predictions and event_predictions.exists() else None,
            "channel_files": [output_dir / "event_channel_scores.csv"],
            "channel_parts": sorted(output_dir.glob("channel_scores.csv.part-*")),
        }
    raise ValueError(f"Unknown model: {model_name}")


def _read_event_scores(model_name, hgb_output_dir=None, prefer_label_free_predictions=True):
    cfg = _model_config(model_name, hgb_output_dir, prefer_label_free_predictions)
    score_path = cfg.get("event_predictions") or cfg["event_scores"]
    if not score_path.exists():
        raise FileNotFoundError(f"{model_name} event scores not found: {score_path}")
    scores = pd.read_csv(
        score_path,
        dtype={"event_id": "string", "node_id": "string", "split": "string"},
    )
    if "predicted_top_metrics" not in scores.columns:
        scores["predicted_top_metrics"] = ""
    for col in ("predicted_symptom_top_metrics", "root_candidate_scores_json"):
        if col not in scores.columns:
            scores[col] = ""
    keep = ["event_id", "event_score", "predicted_top_metrics", "predicted_symptom_top_metrics", "root_candidate_scores_json"]
    scores = scores[keep].copy()
    scores["event_score"] = pd.to_numeric(scores["event_score"], errors="coerce")
    return scores


def _is_blank(value):
    if value is None:
        return True
    if pd.isna(value):
        return True
    return str(value).strip() == ""


def _extract_channel_top_metrics(model_name, event_ids, top_k, hgb_output_dir=None, prefer_label_free_predictions=True, chunksize=250_000):
    cfg = _model_config(model_name, hgb_output_dir, prefer_label_free_predictions)
    event_ids = set(str(x) for x in event_ids if not _is_blank(x))
    if not event_ids:
        return {}

    best = {}
    usecols = ["event_id", "metric_name", "channel_score"]
    channel_paths = [p for p in [*cfg.get("channel_files", []), *cfg.get("channel_parts", [])] if p.exists()]
    for part in channel_paths:
        for chunk in pd.read_csv(part, usecols=usecols, dtype={"event_id": "string"}, chunksize=chunksize):
            chunk = chunk[chunk["event_id"].isin(event_ids)].copy()
            if chunk.empty:
                continue
            chunk["channel_score"] = pd.to_numeric(chunk["channel_score"], errors="coerce").fillna(0.0)
            grouped = chunk.groupby(["event_id", "metric_name"], as_index=False)["channel_score"].max()
            for row in grouped.itertuples(index=False):
                key = (str(row.event_id), str(row.metric_name))
                old = best.get(key)
                if old is None or float(row.channel_score) > old:
                    best[key] = float(row.channel_score)

    by_event = {}
    for (event_id, metric_name), score in best.items():
        by_event.setdefault(event_id, []).append((metric_name, score))
    return {
        event_id: "|".join(metric for metric, _ in sorted(values, key=lambda item: item[1], reverse=True)[:top_k])
        for event_id, values in by_event.items()
    }


def _prepare_model_inputs(
    events,
    model_name,
    split=None,
    event_limit=None,
    use_channel_scores=False,
    top_k=5,
    hgb_output_dir=None,
    prefer_label_free_predictions=True,
):
    scores = _read_event_scores(model_name, hgb_output_dir, prefer_label_free_predictions)
    merged = events.merge(scores, on="event_id", how="inner")
    merged["model_name"] = model_name

    if split:
        merged = merged[merged["split"].astype(str) == split].copy()
    merged = merged.sort_values(["event_score", "event_id"], ascending=[False, True]).reset_index(drop=True)
    if event_limit is not None:
        merged = merged.head(event_limit).copy()

    if use_channel_scores:
        missing = merged["predicted_top_metrics"].map(_is_blank)
        if missing.any():
            extracted = _extract_channel_top_metrics(
                model_name,
                merged.loc[missing, "event_id"],
                top_k=top_k,
                hgb_output_dir=hgb_output_dir,
                prefer_label_free_predictions=prefer_label_free_predictions,
            )
            merged.loc[missing, "predicted_top_metrics"] = merged.loc[missing, "event_id"].map(extracted).fillna("")

    for col in REQUIRED_OUTPUT_COLUMNS:
        if col not in merged.columns:
            merged[col] = ""
    extra_cols = ["label_confidence_v2", "label_quality"]
    return merged[REQUIRED_OUTPUT_COLUMNS + extra_cols].copy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="amtrace-v2-complex")
    parser.add_argument("--data-root", type=Path, default=None)
    parser.add_argument("--model", choices=["hgb", "tspulse", "moment", "both", "all"], default="hgb")
    parser.add_argument("--split", default=None, help="Optional split filter, e.g. test")
    parser.add_argument("--event-limit", type=int, default=None, help="Optional per-model event limit")
    parser.add_argument("--use-channel-scores", action="store_true", help="Scan channel score parts to fill missing top metrics")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--hgb-output-dir", type=Path, default=HGB_OUTPUT)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument(
        "--use-event-scores-with-labels",
        action="store_true",
        help="For HGB diagnostics only: read event_scores.csv instead of label-free event_predictions.csv if that optional file exists.",
    )
    args = parser.parse_args()

    started = time.perf_counter()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    data_root = args.data_root if args.data_root is not None else get_dataset_spec(args.dataset).dataset_dir
    events_path = data_root / "output" / "amtrace_kernel_events_audited.csv"
    events = _read_events(events_path)
    if args.model == "both":
        models = ["tspulse", "moment"]
    elif args.model == "all":
        models = ["hgb", "tspulse", "moment"]
    else:
        models = [args.model]
    frames = []
    per_model = {}
    for model_name in models:
        frame = _prepare_model_inputs(
            events=events,
            model_name=model_name,
            split=args.split,
            event_limit=args.event_limit,
            use_channel_scores=args.use_channel_scores,
            top_k=args.top_k,
            hgb_output_dir=args.hgb_output_dir,
            prefer_label_free_predictions=not args.use_event_scores_with_labels,
        )
        frame.to_csv(output_dir / f"{model_name}_event_inputs.csv", index=False)
        frames.append(frame)
        per_model[model_name] = {
            "rows": int(len(frame)),
            "event_score_non_null": int(frame["event_score"].notna().sum()),
            "predicted_top_metrics_non_empty": int((frame["predicted_top_metrics"].fillna("").astype(str).str.len() > 0).sum()),
        }

    unified = pd.concat(frames, axis=0, ignore_index=True) if frames else pd.DataFrame(columns=REQUIRED_OUTPUT_COLUMNS)
    unified.to_csv(output_dir / "unified_event_inputs.csv", index=False)

    args_for_metadata = vars(args).copy()
    args_for_metadata["hgb_output_dir"] = str(args.hgb_output_dir)
    args_for_metadata["output_dir"] = str(output_dir)
    metadata = {
        "task": "prepare AMTrace v2 event-level RCA inputs for PyRCA",
        "runtime_seconds": time.perf_counter() - started,
        "args": args_for_metadata,
        "inputs": {
            "events": str(events_path),
            "hgb_output_dir": str(args.hgb_output_dir),
            "hgb_event_scores_optional": str(args.hgb_output_dir / "event_scores.csv"),
            "hgb_event_scores_exists": (args.hgb_output_dir / "event_scores.csv").exists(),
            "hgb_event_predictions": str(args.hgb_output_dir / "event_predictions.csv"),
            "hgb_prefer_label_free_event_predictions": not args.use_event_scores_with_labels,
            "tspulse_event_scores": str(TSPULSE_OUTPUT / "event_scores.csv"),
            "moment_event_scores": str(MOMENT_OUTPUT / "event_scores.csv"),
        },
        "outputs": {
            "unified_event_inputs": str(output_dir / "unified_event_inputs.csv"),
            "hgb_event_inputs": str(output_dir / "hgb_event_inputs.csv"),
            "tspulse_event_inputs": str(output_dir / "tspulse_event_inputs.csv"),
            "moment_event_inputs": str(output_dir / "moment_event_inputs.csv"),
        },
        "rows": {
            "events_total": int(len(events)),
            "unified": int(len(unified)),
            "per_model": per_model,
        },
        "notes": [
            "HGB is the current optimized first-module line; TSPulse/MOMENT remain comparison lines.",
            "For HGB round2 outputs, event_predictions.csv is preferred because it is label-free.",
            "root_metric and suggested_root_metric_top3 are retained for evaluation/reporting only.",
            "root_candidate_scores_json comes from the FirstModule label-free candidate scorer and can be used as an upstream model signal.",
            "channel_scores are scanned only when --use-channel-scores is passed and event-level predicted_top_metrics are missing.",
        ],
    }
    with (output_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(json.dumps(metadata["rows"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
