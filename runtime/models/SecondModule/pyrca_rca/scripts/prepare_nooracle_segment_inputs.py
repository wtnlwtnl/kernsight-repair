# -*- coding: utf-8 -*-
import argparse
import json
import time
from pathlib import Path
import sys

import numpy as np
import pandas as pd


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
MODELS_ROOT = REPO_ROOT / "models"
if str(MODELS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODELS_ROOT))

from kernsight_rca.dataset_registry import get_dataset_spec  # noqa: E402

AMTRACE_OUTPUT = get_dataset_spec("amtrace-v2-complex").data_output_dir
EVENTS_PATH = AMTRACE_OUTPUT / "amtrace_kernel_events_audited.csv"
FIRST_MODULE_OUTPUT = (
    REPO_ROOT
    / "models"
    / "FirstModule"
    / "hgb_detector"
    / "outputs"
    / "final_round2_eventop"
)
OUTPUT_DIR = PIPELINE_ROOT / "outputs" / "rca_inputs_round2_segment_nooracle"

EVENT_USECOLS = [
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

OUTPUT_COLUMNS = [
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
    "label_confidence_v2",
    "label_quality",
    "matched_event_id",
    "match_overlap_seconds",
    "match_iou",
    "match_overlap_over_event",
    "match_overlap_over_segment",
    "segment_n_points",
    "segment_duration_seconds",
    "no_oracle_window",
]


def _duration_seconds(start, end):
    return max(0.0, float(end) - float(start) + 60.0)


def _read_events(events_path: Path):
    events = pd.read_csv(events_path, usecols=EVENT_USECOLS, dtype={"event_id": "string", "node_id": "string", "split": "string"})
    events = events.rename(columns={"start_t_window": "start_time", "end_t_window": "end_time"})
    events["start_time"] = pd.to_numeric(events["start_time"], errors="coerce")
    events["end_time"] = pd.to_numeric(events["end_time"], errors="coerce")
    return events.dropna(subset=["event_id", "node_id", "split", "start_time", "end_time"]).copy()


def _read_segments(first_module_output):
    path = first_module_output / "predicted_segments.csv"
    if not path.exists():
        raise FileNotFoundError(f"predicted_segments.csv not found: {path}")
    segments = pd.read_csv(path, dtype={"node_id": "string", "split": "string"})
    segments = segments.rename(columns={"start_t_window": "start_time", "end_t_window": "end_time", "score": "event_score"})
    segments["start_time"] = pd.to_numeric(segments["start_time"], errors="coerce")
    segments["end_time"] = pd.to_numeric(segments["end_time"], errors="coerce")
    segments["event_score"] = pd.to_numeric(segments["event_score"], errors="coerce").fillna(0.0)
    return segments.dropna(subset=["node_id", "split", "start_time", "end_time"]).copy()


def _event_groups(events):
    groups = {}
    for (node_id, split), group in events.groupby(["node_id", "split"], dropna=False):
        group = group.reset_index(drop=True)
        groups[(str(node_id), str(split))] = {
            "records": group.to_dict("records"),
            "starts": group["start_time"].to_numpy(dtype=float),
            "ends": group["end_time"].to_numpy(dtype=float),
            "confidences": pd.to_numeric(group["label_confidence_v2"], errors="coerce").fillna(0.0).to_numpy(dtype=float),
            "event_ids": group["event_id"].astype(str).to_numpy(),
        }
    return groups


def _best_overlap(segment, event_group):
    if not event_group:
        return None
    start = float(segment.start_time)
    end = float(segment.end_time)
    starts = event_group["starts"]
    ends = event_group["ends"]
    match_indices = np.flatnonzero((starts <= end) & (ends >= start))
    if len(match_indices) == 0:
        return None

    overlap_start = np.maximum(starts[match_indices], start)
    overlap_end = np.minimum(ends[match_indices], end)
    overlap_seconds = np.maximum(0.0, overlap_end - overlap_start + 60.0)
    event_duration = (ends[match_indices] - starts[match_indices] + 60.0).clip(min=60.0)
    segment_duration = _duration_seconds(start, end)
    union = np.maximum(segment_duration + event_duration - overlap_seconds, 1e-12)
    iou = overlap_seconds / union
    confidences = event_group["confidences"][match_indices]
    event_ids = event_group["event_ids"][match_indices]
    best_pos = sorted(
        range(len(match_indices)),
        key=lambda pos: (-overlap_seconds[pos], -iou[pos], -confidences[pos], event_ids[pos]),
    )[0]
    event_index = int(match_indices[best_pos])
    match = dict(event_group["records"][event_index])
    match["match_overlap_seconds"] = float(overlap_seconds[best_pos])
    match["match_iou"] = float(iou[best_pos])
    match["match_overlap_over_event"] = float(overlap_seconds[best_pos] / event_duration[best_pos])
    match["match_overlap_over_segment"] = float(overlap_seconds[best_pos] / max(segment_duration, 1e-12))
    return match


def _build_inputs(segments, events, matched_only):
    by_key = _event_groups(events)
    rows = []
    matched_event_ids = set()
    matched_segments = 0
    for idx, segment in enumerate(segments.itertuples(index=False), start=1):
        key = (str(segment.node_id), str(segment.split))
        match = _best_overlap(segment, by_key.get(key))
        if match is None and matched_only:
            continue
        if match is not None:
            matched_segments += 1
            matched_event_ids.add(str(match["event_id"]))

        split = str(segment.split)
        segment_id = f"SEG_{split}_{idx:06d}"
        rows.append(
            {
                "event_id": segment_id,
                "node_id": str(segment.node_id),
                "split": split,
                "start_time": float(segment.start_time),
                "end_time": float(segment.end_time),
                "root_type": "" if match is None else match.get("root_type", ""),
                "root_metric": "" if match is None else match.get("root_metric", ""),
                "model_name": "hgb",
                "event_score": float(segment.event_score),
                "predicted_top_metrics": "",
                "predicted_symptom_top_metrics": "",
                "root_candidate_scores_json": "",
                "suggested_root_metric_top3": "" if match is None else match.get("suggested_root_metric_top3", ""),
                "label_confidence_v2": "" if match is None else match.get("label_confidence_v2", ""),
                "label_quality": "" if match is None else match.get("label_quality", ""),
                "matched_event_id": "" if match is None else match.get("event_id", ""),
                "match_overlap_seconds": "" if match is None else float(match.get("match_overlap_seconds", 0.0)),
                "match_iou": "" if match is None else float(match.get("match_iou", 0.0)),
                "match_overlap_over_event": "" if match is None else float(match.get("match_overlap_over_event", 0.0)),
                "match_overlap_over_segment": "" if match is None else float(match.get("match_overlap_over_segment", 0.0)),
                "segment_n_points": getattr(segment, "n_points", ""),
                "segment_duration_seconds": getattr(segment, "duration_seconds", _duration_seconds(segment.start_time, segment.end_time)),
                "no_oracle_window": True,
            }
        )
    frame = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    stats = {
        "predicted_segments_total": int(len(segments)),
        "matched_predicted_segments": int(matched_segments),
        "output_rows": int(len(frame)),
        "matched_true_events": int(len(matched_event_ids)),
        "true_events_total": int(len(events)),
        "matched_only": bool(matched_only),
    }
    return frame, stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="amtrace-v2-complex")
    parser.add_argument("--data-root", type=Path, default=None)
    parser.add_argument("--first-module-output", type=Path, default=FIRST_MODULE_OUTPUT)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--include-unmatched", action="store_true", help="Keep predicted segments with no audited-event overlap.")
    args = parser.parse_args()

    started = time.perf_counter()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    data_root = args.data_root if args.data_root is not None else get_dataset_spec(args.dataset).dataset_dir
    events_path = data_root / "output" / "amtrace_kernel_events_audited.csv"
    events = _read_events(events_path)
    segments = _read_segments(args.first_module_output)
    frame, stats = _build_inputs(segments, events, matched_only=not args.include_unmatched)

    for split, split_frame in frame.groupby("split", dropna=False):
        split_frame.to_csv(output_dir / f"hgb_segment_{split}_inputs.csv", index=False)
    frame.to_csv(output_dir / "unified_event_inputs.csv", index=False)

    split_stats = {}
    for split in sorted(set(events["split"].astype(str)) | set(segments["split"].astype(str))):
        split_events = events[events["split"].astype(str) == split]
        split_segments = segments[segments["split"].astype(str) == split]
        split_output = frame[frame["split"].astype(str) == split]
        split_stats[split] = {
            "true_events": int(len(split_events)),
            "predicted_segments": int(len(split_segments)),
            "matched_output_rows": int(len(split_output)),
            "matched_true_events": int(split_output["matched_event_id"].dropna().astype(str).replace("", np.nan).dropna().nunique()),
        }

    metadata = {
        "task": "Prepare no-oracle segment-window RCA inputs from FirstModule predicted segments",
        "runtime_seconds": time.perf_counter() - started,
        "args": {
            "first_module_output": str(args.first_module_output),
            "output_dir": str(output_dir),
            "include_unmatched": bool(args.include_unmatched),
        },
        "inputs": {
            "predicted_segments": str(args.first_module_output / "predicted_segments.csv"),
            "audited_events_for_evaluation_matching_only": str(events_path),
        },
        "outputs": {
            "unified_event_inputs": str(output_dir / "unified_event_inputs.csv"),
        },
        "rows": stats,
        "split_stats": split_stats,
        "label_leakage_guard": {
            "uses_true_event_windows_for_rca": False,
            "uses_predicted_segments_for_rca_windows": True,
            "labels_used_for_scoring_or_candidate_generation": False,
            "audited_events_used_for_evaluation_matching_only": True,
            "note": "Root labels are attached after overlap matching so run_pyrca can compute metrics; start_time/end_time come from FirstModule predicted_segments, not audited event windows.",
        },
    }
    with (output_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(json.dumps({"rows": stats, "split_stats": split_stats}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
