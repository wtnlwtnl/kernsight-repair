#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import pandas as pd


SPLIT_MAP = {
    "native_train": ("train_platform_a", "v3_native_train_as_dev_calibration"),
    "native_val": ("val_cross_platform_b", "v3_native_val_as_external_validation"),
    "native_test": ("test_holdout", "v3_native_test_main"),
}

CROSS_PLATFORM_SPLIT_MAP = {
    "native_train": ("train_platform_a", "v3_dev_calibration"),
    "native_val": ("val_cross_platform_b", "v3_external_cross_platform_benchmark"),
    "native_test": ("test_holdout", "v3_blind_mixed_holdout"),
}


def split_map_for_mode(mode: str) -> dict[str, tuple[str, str]]:
    if mode == "native":
        return SPLIT_MAP
    if mode == "cross-platform":
        return CROSS_PLATFORM_SPLIT_MAP
    raise ValueError(f"Unsupported semantic mode: {mode}")


def convert_predicted_segments(source: Path, output: Path, split_map: dict[str, tuple[str, str]]) -> dict[str, object]:
    frame = pd.read_csv(source)
    before = {
        "rows": int(len(frame)),
        "split_counts": frame["split"].astype(str).value_counts().to_dict() if "split" in frame else {},
    }
    if "split" not in frame.columns:
        raise ValueError(f"predicted_segments.csv has no split column: {source}")

    frame["split"] = frame["split"].astype(str)
    keep_mask = frame["split"].isin(split_map)
    frame = frame[keep_mask].copy()
    frame["split_semantic"] = frame["split"].map(lambda value: split_map[value][1])
    frame["split"] = frame["split"].map(lambda value: split_map[value][0])
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    return {
        "source": str(source),
        "output": str(output),
        "before": before,
        "after": {
            "rows": int(len(frame)),
            "split_counts": frame["split"].astype(str).value_counts().to_dict(),
            "split_semantic_counts": frame["split_semantic"].astype(str).value_counts().to_dict(),
        },
        "dropped_non_native_rows": int(before["rows"] - len(frame)),
    }


def convert_event_catalog(source: Path, output: Path, split_map: dict[str, tuple[str, str]]) -> dict[str, object]:
    frame = pd.read_csv(source)
    if "native_split" not in frame.columns:
        raise ValueError(f"event split file has no native_split column: {source}")
    before = {
        "rows": int(len(frame)),
        "native_split_counts": frame["native_split"].astype(str).value_counts().to_dict(),
    }
    if "strict_event_usable" in frame.columns:
        usable = pd.to_numeric(frame["strict_event_usable"], errors="coerce").fillna(0).astype(int).eq(1)
        frame = frame[usable].copy()
    frame["native_split"] = frame["native_split"].astype(str)
    frame = frame[frame["native_split"].isin(split_map)].copy()
    frame["split"] = frame["native_split"].map(lambda value: split_map[value][0])
    frame["split_semantic"] = frame["native_split"].map(lambda value: split_map[value][1])
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    return {
        "source": str(source),
        "output": str(output),
        "before": before,
        "after": {
            "rows": int(len(frame)),
            "split_counts": frame["split"].astype(str).value_counts().to_dict(),
            "native_split_counts": frame["native_split"].astype(str).value_counts().to_dict(),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare v3 native FirstModule output for PyRCA split matching.")
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--event-source", type=Path, default=None)
    parser.add_argument("--event-output", type=Path, default=None)
    parser.add_argument("--semantic-mode", choices=["native", "cross-platform"], default="native")
    args = parser.parse_args()

    source_pred = args.source_dir / "predicted_segments.csv"
    if not source_pred.exists():
        raise FileNotFoundError(source_pred)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    split_map = split_map_for_mode(args.semantic_mode)
    manifest = {
        "predicted_segments": convert_predicted_segments(source_pred, args.output_dir / "predicted_segments.csv", split_map)
    }
    if args.event_source is not None:
        event_output = args.event_output if args.event_output is not None else args.output_dir / "event_catalog.csv"
        manifest["event_catalog"] = convert_event_catalog(args.event_source, event_output, split_map)

    readme = args.source_dir / "README.md"
    if readme.exists():
        shutil.copy2(readme, args.output_dir / "README.source.md")
    manifest["conversion"] = {
        "purpose": "Map native_train/native_val/native_test predicted segments to PyRCA evaluation splits.",
        "semantic_mode": args.semantic_mode,
        "split_map": split_map,
        "stress_and_audit_splits_excluded": True,
    }
    (args.output_dir / "compat_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
