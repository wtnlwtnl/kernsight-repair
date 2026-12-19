from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import gzip

import numpy as np
import pandas as pd
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import torch


DATASET_PROTOCOL = "amtrace_v2_audited"

EXPLICIT_NON_FEATURE_COLUMNS = {
    "dataset_version",
    "node_id",
    "t_window",
    "t_window_end",
    "timestamp",
    "cpu_num",
    "machine_model",
    "cpu_model",
    "ref_freq_ghz",
    "dimms_per_channel",
    "anomaly_score",
    "is_anomaly",
    "root_type",
    "root_metric",
    "event_id",
    "confidence",
    "evidence_rule",
    "label_source",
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
    "correction_reason",
    "root_metric_active_len",
    "root_metric_max_z",
    "top1_candidate_score",
    "top2_candidate_score",
    "root_rank_score",
    "margin_score",
    "boundary_score",
    "temporal_score",
    "duration_score",
    "event_span_min",
    "event_active_window_count",
    "event_gap_window_count",
    "event_gap_ratio",
    "label_fix_applied",
    "z_freq_ratio_low_capped",
    "label_review_status",
    "label_issue_flags",
    "label_benchmark_recommendation",
    "split",
}

FORBIDDEN_Z_FEATURES = {
    "z_cpi",
    "z_ipc_low",
    "z_mpki",
    "z_mem_bw_total",
    "z_mem_latency",
    "z_socket_latency_skew",
    "z_socket_bw_skew",
    "z_freq_ratio_low",
    "z_freq_ratio_low_capped",
}

FORBIDDEN_INPUT_PREFIXES = (
    "z_",
    "label_",
    "audit_",
    "suggested_",
    "event_",
)

FORBIDDEN_INPUT_SUBSTRINGS = (
    "anomaly",
    "confidence",
    "quality",
    "correction",
    "boundary",
)

OUTPUT_CONTEXT_COLUMNS = [
    "node_id",
    "t_window",
    "t_window_end",
    "split",
    "is_anomaly",
    "event_id",
    "root_type",
    "root_metric",
    "label_confidence_v2",
    "label_quality",
    "train_weight",
    "suggested_root_metric_top3",
]


def forbidden_feature_reason(column: str) -> str | None:
    col = str(column)
    lowered = col.lower()
    if col in FORBIDDEN_Z_FEATURES or lowered.startswith("z_"):
        return "forbidden z_* label-generation feature"
    if col in EXPLICIT_NON_FEATURE_COLUMNS:
        return "forbidden label/audit/split/weight/id/static field"
    if any(lowered.startswith(prefix) for prefix in FORBIDDEN_INPUT_PREFIXES):
        return "forbidden label/audit/suggested/event prefix"
    if lowered in {"split", "event_id", "root_type", "root_metric", "root_metric_rank", "train_weight"}:
        return "forbidden label/split/root-cause field"
    if any(token in lowered for token in FORBIDDEN_INPUT_SUBSTRINGS):
        return "forbidden label/audit diagnostic substring"
    return None


def audit_feature_columns(feature_columns: list[str]) -> dict[str, Any]:
    violations = {column: reason for column in feature_columns if (reason := forbidden_feature_reason(column))}
    return {
        "contains_z_features": any(reason.startswith("forbidden z_") for reason in violations.values()),
        "contains_label_features": any(
            reason != "forbidden z_* label-generation feature" for reason in violations.values()
        ),
        "violations": violations,
        "n_features": len(feature_columns),
    }


def assert_safe_feature_columns(feature_columns: list[str]) -> None:
    audit = audit_feature_columns(feature_columns)
    if audit["violations"]:
        formatted = ", ".join(f"{col} ({reason})" for col, reason in audit["violations"].items())
        raise ValueError(f"Unsafe AMTrace model input features detected: {formatted}")


@dataclass(frozen=True)
class AmtracePaths:
    data_root: Path
    output_dir: Path
    metrics_files: list[Path]
    events_file: Path
    split_manifest_file: Path
    audit_summary_file: Path
    field_schema_file: Path


@dataclass(frozen=True)
class AmtraceFeatureSpec:
    feature_columns: list[str]
    excluded_columns: list[str]
    schema_excluded_columns: list[str]


@dataclass(frozen=True)
class AmtraceNormalizer:
    mean: np.ndarray
    std: np.ndarray
    feature_columns: list[str]
    fill_values: dict[str, float]

    def transform(self, frame: pd.DataFrame) -> np.ndarray:
        values = frame[self.feature_columns].to_numpy(dtype=np.float32, copy=True)
        return ((values - self.mean) / self.std).astype(np.float32)

    def to_json(self) -> dict[str, Any]:
        return {
            "method": "per_feature_train_mean_std_after_node_forward_fill",
            "feature_columns": self.feature_columns,
            "mean": {name: float(value) for name, value in zip(self.feature_columns, self.mean.reshape(-1))},
            "std": {name: float(value) for name, value in zip(self.feature_columns, self.std.reshape(-1))},
            "fill_values": self.fill_values,
        }


class AmtraceWindowDataset:
    """Map-style dataset. Only materializing tensors needs PyTorch."""
    def __init__(self, values: np.ndarray, starts: np.ndarray, context_length: int) -> None:
        self.values = np.asarray(values, dtype=np.float32)
        self.starts = np.asarray(starts, dtype=np.int64)
        self.context_length = int(context_length)

    def __len__(self) -> int:
        return int(len(self.starts))

    def __getitem__(self, index: int) -> torch.Tensor:
        import torch

        start = int(self.starts[index])
        window = self.values[start : start + self.context_length].T
        return torch.from_numpy(np.ascontiguousarray(window, dtype=np.float32))


class ChainedBinaryFiles:
    """Read split gzip bytes as one continuous file object."""

    def __init__(self, paths: list[Path]) -> None:
        self.paths = paths
        self.index = 0
        self.current = None

    def readable(self) -> bool:
        return True

    def _ensure_current(self):
        while self.current is None and self.index < len(self.paths):
            self.current = self.paths[self.index].open("rb")
            self.index += 1
        return self.current is not None

    def read(self, size: int = -1) -> bytes:
        chunks: list[bytes] = []
        remaining = size
        while size < 0 or remaining > 0:
            if not self._ensure_current():
                break
            request_size = -1 if size < 0 else remaining
            data = self.current.read(request_size)
            if data:
                chunks.append(data)
                if size > 0:
                    remaining -= len(data)
            else:
                self.current.close()
                self.current = None
        return b"".join(chunks)

    def close(self) -> None:
        if self.current is not None:
            self.current.close()
            self.current = None


def open_metrics_gzip(metrics_files: list[Path]):
    if len(metrics_files) == 1:
        return gzip.open(metrics_files[0], "rb")
    return gzip.GzipFile(fileobj=ChainedBinaryFiles(metrics_files), mode="rb")


def resolve_amtrace_paths(data_root: str | Path) -> AmtracePaths:
    root = Path(data_root)
    if not root.is_absolute():
        root = Path.cwd() / root
    output_dir = root / "output"
    if not output_dir.exists():
        raise FileNotFoundError(f"AMTrace output directory not found: {output_dir}")

    single_metrics = output_dir / "amtrace_kernel_metrics_1min_audited.csv.gz"
    if single_metrics.exists():
        metrics_files = [single_metrics]
    else:
        metrics_files = sorted(output_dir.glob("amtrace_kernel_metrics_1min_audited.csv.gz.part-*"))
    if not metrics_files:
        raise FileNotFoundError(
            f"No AMTrace metrics file found. Expected {single_metrics.name} or .part-* files under {output_dir}"
        )

    return AmtracePaths(
        data_root=root,
        output_dir=output_dir,
        metrics_files=metrics_files,
        events_file=output_dir / "amtrace_kernel_events_audited.csv",
        split_manifest_file=output_dir / "split_manifest.csv",
        audit_summary_file=output_dir / "label_audit_summary.json",
        field_schema_file=output_dir / "label_audit_field_schema.csv",
    )


def read_metrics_header(metrics_files: list[Path]) -> list[str]:
    with open_metrics_gzip(metrics_files) as f:
        return list(pd.read_csv(f, nrows=0).columns)


def read_metrics_sample(metrics_files: list[Path], nrows: int = 256) -> pd.DataFrame:
    with open_metrics_gzip(metrics_files) as f:
        return pd.read_csv(f, nrows=nrows)


def iter_metrics_chunks(metrics_files: list[Path], usecols: list[str], chunksize: int = 200_000):
    with open_metrics_gzip(metrics_files) as f:
        yield from pd.read_csv(f, usecols=usecols, chunksize=chunksize)


def load_field_schema(schema_file: Path) -> pd.DataFrame:
    if not schema_file.exists():
        return pd.DataFrame(columns=["field_name", "dtype", "meaning"])
    return pd.read_csv(schema_file)


def schema_excluded_columns(schema: pd.DataFrame) -> set[str]:
    excluded: set[str] = set()
    if schema.empty:
        return excluded
    patterns = ("label", "audit", "split", "weight", "confidence", "quality", "correction", "boundary", "event")
    for _, row in schema.iterrows():
        field = str(row.get("field_name", ""))
        meaning = str(row.get("meaning", "")).lower()
        if any(pattern in field.lower() for pattern in patterns) or any(pattern in meaning for pattern in patterns):
            excluded.add(field)
    return excluded


def infer_feature_spec(metrics_files: list[Path], schema_file: Path) -> AmtraceFeatureSpec:
    header = read_metrics_header(metrics_files)
    sample = read_metrics_sample(metrics_files, nrows=256)
    schema = load_field_schema(schema_file)
    schema_excluded = schema_excluded_columns(schema)
    excluded = set(EXPLICIT_NON_FEATURE_COLUMNS) | schema_excluded
    feature_columns: list[str] = []
    for column in header:
        if forbidden_feature_reason(column) is not None:
            continue
        if column in excluded:
            continue
        if column not in sample.columns:
            continue
        if pd.api.types.is_numeric_dtype(sample[column]):
            feature_columns.append(column)
    if not feature_columns:
        raise ValueError("No AMTrace metric feature columns were inferred")
    assert_safe_feature_columns(feature_columns)
    return AmtraceFeatureSpec(
        feature_columns=feature_columns,
        excluded_columns=sorted(excluded & set(header)),
        schema_excluded_columns=sorted(schema_excluded & set(header)),
    )


def load_split_manifest(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"split_manifest.csv not found: {path}")
    manifest = pd.read_csv(path)
    if manifest.groupby("event_id")["split"].nunique().gt(1).any():
        raise ValueError("Split leakage detected: at least one event_id appears in multiple splits")
    return manifest


def load_events(path: Path, split_manifest: pd.DataFrame) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"AMTrace events file not found: {path}")
    events = pd.read_csv(path)
    if "split" not in events.columns:
        events = events.merge(split_manifest[["event_id", "split"]], on="event_id", how="left")
    return events


def select_nodes(metrics_files: list[Path], node_limit: int | None = None) -> list[str] | None:
    if node_limit is None:
        return None
    nodes: list[str] = []
    seen: set[str] = set()
    for chunk in iter_metrics_chunks(metrics_files, usecols=["node_id"]):
        for node in chunk["node_id"].dropna().astype(str).unique():
            if node not in seen:
                seen.add(node)
                nodes.append(node)
                if len(nodes) >= node_limit:
                    return nodes
    return nodes


def load_metrics_frame(
    paths: AmtracePaths,
    feature_spec: AmtraceFeatureSpec,
    node_limit: int | None = None,
) -> pd.DataFrame:
    selected_nodes = select_nodes(paths.metrics_files, node_limit=node_limit)
    usecols = [column for column in OUTPUT_CONTEXT_COLUMNS + feature_spec.feature_columns if column in read_metrics_header(paths.metrics_files)]
    frames: list[pd.DataFrame] = []
    for chunk in iter_metrics_chunks(paths.metrics_files, usecols=usecols):
        if selected_nodes is not None:
            chunk = chunk[chunk["node_id"].astype(str).isin(selected_nodes)]
        if not chunk.empty:
            frames.append(chunk)
    if not frames:
        raise ValueError("No AMTrace rows loaded; check node_limit and data files")
    frame = pd.concat(frames, ignore_index=True)
    frame["node_id"] = frame["node_id"].astype(str)
    if "split" in frame.columns:
        frame["split"] = frame["split"].astype(str)
    else:
        frame = assign_split_from_manifest_or_time_blocks(frame, load_split_manifest(paths.split_manifest_file))
    frame = frame.sort_values(["node_id", "t_window"]).reset_index(drop=True)
    return frame


def assign_split_from_manifest_or_time_blocks(frame: pd.DataFrame, split_manifest: pd.DataFrame) -> pd.DataFrame:
    """Fallback for metrics files without a split column.

    Event rows inherit the official event split from split_manifest. Normal rows
    have no event_id, so they are assigned by contiguous node-level time blocks
    to avoid random-row leakage across neighboring timestamps.
    """
    output = frame.copy()
    event_to_split = split_manifest.set_index("event_id")["split"].to_dict()
    output["split"] = output.get("event_id", pd.Series(index=output.index, dtype=object)).map(event_to_split)

    for node_id, index in output[output["split"].isna()].groupby("node_id", sort=False).groups.items():
        ordered = output.loc[index].sort_values("t_window").index.to_numpy()
        n = len(ordered)
        train_end = int(np.floor(n * 0.6))
        val_end = int(np.floor(n * 0.8))
        output.loc[ordered[:train_end], "split"] = "train"
        output.loc[ordered[train_end:val_end], "split"] = "val"
        output.loc[ordered[val_end:], "split"] = "test"
    return output


def ensure_split_alignment(frame: pd.DataFrame, split_manifest: pd.DataFrame) -> dict[str, Any]:
    report: dict[str, Any] = {"metrics_has_split": "split" in frame.columns}
    if "event_id" in frame.columns and "split" in frame.columns:
        event_rows = frame[frame["event_id"].notna() & (frame["event_id"].astype(str) != "")]
        if not event_rows.empty:
            counts = event_rows.groupby("event_id")["split"].nunique()
            report["event_ids_with_multiple_metric_splits"] = int(counts.gt(1).sum())
    manifest_counts = split_manifest.groupby("event_id")["split"].nunique()
    report["event_ids_with_multiple_manifest_splits"] = int(manifest_counts.gt(1).sum())
    if report["event_ids_with_multiple_manifest_splits"] > 0:
        raise ValueError("split_manifest has event_id leakage across splits")
    return report


def fill_missing_by_node_then_train_stats(
    frame: pd.DataFrame,
    feature_columns: list[str],
    train_fill_values: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, dict[str, float]]:
    filled = frame.copy()
    filled[feature_columns] = filled.groupby("node_id", sort=False)[feature_columns].ffill()
    if train_fill_values is None:
        train_rows = filled["split"].eq("train")
        train_values = filled.loc[train_rows, feature_columns]
        train_fill_values = {
            column: float(train_values[column].mean()) if np.isfinite(train_values[column].mean()) else 0.0
            for column in feature_columns
        }
    for column, value in train_fill_values.items():
        filled[column] = filled[column].fillna(value)
    return filled, train_fill_values


def fit_normalizer(frame: pd.DataFrame, feature_columns: list[str]) -> AmtraceNormalizer:
    filled, fill_values = fill_missing_by_node_then_train_stats(frame, feature_columns)
    train = filled[filled["split"].eq("train")]
    if train.empty:
        raise ValueError("Cannot fit AMTrace normalizer: no train rows")
    values = train[feature_columns].to_numpy(dtype=np.float32)
    mean = np.nanmean(values, axis=0, keepdims=True)
    std = np.nanstd(values, axis=0, keepdims=True)
    mean = np.where(np.isfinite(mean), mean, 0.0)
    std = np.where((std < 1e-8) | ~np.isfinite(std), 1.0, std)
    return AmtraceNormalizer(
        mean=mean.astype(np.float32),
        std=std.astype(np.float32),
        feature_columns=feature_columns,
        fill_values=fill_values,
    )


def apply_preprocessing(frame: pd.DataFrame, normalizer: AmtraceNormalizer) -> tuple[pd.DataFrame, np.ndarray]:
    filled, _ = fill_missing_by_node_then_train_stats(frame, normalizer.feature_columns, normalizer.fill_values)
    values = normalizer.transform(filled)
    return filled, values


def split_filter(frame: pd.DataFrame, split: str) -> pd.Series:
    if split == "all":
        return pd.Series(True, index=frame.index)
    allowed = {item.strip() for item in split.split(",") if item.strip()}
    return frame["split"].isin(allowed)


def make_window_starts(length: int, context_length: int, stride: int, max_windows: int | None = None) -> np.ndarray:
    if length < context_length:
        return np.array([], dtype=np.int64)
    starts = np.arange(0, length - context_length + 1, stride, dtype=np.int64)
    final_start = length - context_length
    if len(starts) == 0 or starts[-1] != final_start:
        starts = np.append(starts, final_start)
    if max_windows is not None:
        starts = starts[: int(max_windows)]
    return starts


def aggregate_windows_to_points(
    values: np.ndarray,
    starts: np.ndarray,
    length: int,
    context_length: int,
    method: str = "mean",
) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    squeeze = False
    if values.ndim == 1:
        values = values[:, None]
        squeeze = True
    output = np.full((length, values.shape[1]), np.nan, dtype=np.float64)
    if len(starts) == 0:
        return output[:, 0] if squeeze else output
    if method == "max":
        output[:] = -np.inf
        covered = np.zeros(length, dtype=bool)
        for start, value in zip(starts, values):
            end = int(start) + context_length
            output[int(start) : end] = np.maximum(output[int(start) : end], value)
            covered[int(start) : end] = True
        output[~covered] = np.nan
    elif method == "window_end":
        for start, value in zip(starts, values):
            output[int(start) + context_length - 1] = value
    else:
        sums = np.zeros_like(output)
        counts = np.zeros(length, dtype=np.float64)
        for start, value in zip(starts, values):
            end = int(start) + context_length
            sums[int(start) : end] += value
            counts[int(start) : end] += 1.0
        covered = counts > 0
        output[covered] = sums[covered] / counts[covered, None]
    return output[:, 0] if squeeze else output
