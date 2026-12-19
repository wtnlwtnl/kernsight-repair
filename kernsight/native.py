"""Interface to the original KernSight-Clean and KernSight-Robust 15s layout.

The original strict whitelist and root-to-sensor map define candidate groups.
History is isolated by host, native split and sample continuity. No target
label is used to mark a row as a candidate at inference.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import continuous, dejavu

SPLITS = {"native_train": 0, "native_val": 1, "native_test": 2, "v3_mixed_holdout_stress": 3}
DENIED = {
    "event_duration_sec",
    "event_id",
    "event_quality",
    "evidence_metrics",
    "expected_symptoms",
    "is_anomaly",
    "is_event_boundary_window",
    "label_quality",
    "label_window_overlap_sec",
    "notes",
    "returncode",
    "root_metric",
    "root_type",
    "scenario_name",
    "strict_train_usable",
    "success_flag",
    "hit_at_1",
    "hit_at_3",
    "hit_at_5",
    "rank_of_root_metric",
    "evaluation_truth",
    "split",
    "node_id",
    "host_id",
    "platform",
    "role",
    "timestamp_iso",
    "timestamp",
    "t_window",
    "native_split",
    "row_id",
}


def whitelist(path):
    raw = [n.strip() for n in path.read_text(encoding="utf-8-sig").splitlines() if n.strip()]
    if not raw or len(raw) != len(set(raw)):
        raise ValueError("Empty or ambiguous whitelist")
    for n in raw:
        if n.lower() in DENIED or re.search(
            r"(^|_)(label|event|fault|oracle|split|target|root|anomaly|z|zscore|truth|purge|usable)(_|$)",
            n,
            re.IGNORECASE,
        ):
            raise ValueError(f"Untrusted derived/label feature: {n}")
    return raw


def candidates(folder, features):
    source = pd.read_csv(folder / "root_metric_feature_map.csv", dtype=str).fillna("")
    index = {f: i for i, f in enumerate(features)}
    graph = {}
    for row in source.to_dict(orient="records"):
        name = row["root_metric"].strip()
        fields = [
            row.get("primary_clean_feature", ""),
            *row.get("alternate_clean_features", "").split("|"),
        ]
        if not name:
            raise ValueError("Missing root name")
        ids = [index[k.strip()] for k in fields if k.strip() in index]
        graph[name] = list(dict.fromkeys(graph.get(name, []) + ids))
    if not graph:
        raise ValueError("Empty root-to-sensor table")
    return graph


def load(folder: Path):
    sensors = whitelist(folder / "model_feature_columns_strict.txt")
    graph = candidates(folder, sensors)
    # An empty group remains a candidate, represented by a permanently missing sensor.
    if not any(graph.values()):
        raise ValueError("No usable mapping in native feature map")
    rows = pd.read_csv(
        folder / "multiview_metrics_15s.csv.gz",
        usecols=["host_id", "t_window", *sensors],
        dtype={"host_id": str, **dict.fromkeys(sensors, "float32")},
    )
    assignments = pd.read_csv(
        folder / "row_split_v3_native.csv",
        usecols=["row_id", "native_split", "usable_for_first_module_train"],
    )
    if not np.array_equal(np.sort(assignments.row_id.to_numpy()), np.arange(len(rows))):
        raise ValueError("Missing, extra or repeated row assignments")
    rows = rows.join(assignments.set_index("row_id"), validate="one_to_one")
    if (
        rows[["host_id", "t_window", "native_split"]].isna().any().any()
        or rows.duplicated(["host_id", "t_window"]).any()
    ):
        raise ValueError("Ambiguous native telemetry identifiers")
    rows = rows.sort_values(["host_id", "t_window"]).reset_index(drop=True)
    split = rows.native_split.map(SPLITS).fillna(-1).to_numpy(int)
    fit = pd.to_numeric(rows.usable_for_first_module_train, errors="raise").to_numpy()
    if np.any((fit == 1) & (split != 0)) or not np.isin(fit, [0, 1]).all():
        raise ValueError("Invalid native training flag")
    if not {0, 1, 2} <= set(split):
        raise ValueError("Requires all development and main test splits")
    time = rows.t_window.to_numpy(np.int64)
    if (time < 0).any() or not np.array_equal(time, rows.t_window.to_numpy()):
        raise ValueError("Expected nonnegative integer time coordinates")
    hosts, names = pd.factorize(rows.host_id, sort=True)
    step = int(time.max()) + 86400
    key = hosts * step + time
    segments = np.cumsum(np.r_[True, (np.diff(key) != 15) | (np.diff(split) != 0)])
    split[(split == 0) & (fit != 1)] = -1
    x = rows[sensors].to_numpy(np.float32)
    missing = [k for k, v in graph.items() if not v]
    if missing:
        x = np.column_stack((x, np.full(len(x), np.nan, dtype=np.float32)))
        for k in missing:
            graph[k] = [len(sensors)]
    # Extract everything before loading event labels.
    feats = dejavu.matrix(x, graph, segments)
    events = pd.read_csv(
        folder / "event_split_v3_native.csv", dtype={"host_id": str, "event_id": str}
    )
    if "root_metric" not in events:
        info = pd.read_csv(
            folder / "event_catalog.csv",
            usecols=["event_id", "root_metric"],
            dtype={"event_id": str},
        )
        events = events.merge(info, on="event_id", validate="one_to_one", how="left")
    events = events.loc[
        (pd.to_numeric(events.strict_event_usable, errors="raise") == 1)
        & events.native_split.isin(SPLITS)
    ].copy()
    events = events.sort_values(["host_id", "start_time"]).reset_index(drop=True)
    if (
        events.event_id.duplicated().any()
        or events[["root_metric", "start_time", "end_time"]].isna().any().any()
    ):
        raise ValueError("Ambiguous native events")
    host = names.get_indexer(events.host_id)
    a = events.start_time.to_numpy(np.int64)
    b = events.end_time.to_numpy(np.int64)
    if (host < 0).any() or (a < 0).any() or (b >= step).any():
        raise ValueError("Event is outside the native timeline")
    start = a + host * step
    root = tuple((str(k),) for k in events.root_metric)
    # Unknown test roots remain in the denominator with zero credit.
    if set(events[events.native_split == "native_train"].root_metric) - set(graph):
        raise ValueError("Training target is absent from the feature map")
    events_split = events.native_split.map(SPLITS).to_numpy(int)
    observed = continuous.Labels(start, b + host * step, root)
    pos = np.searchsorted(key, start)
    if np.any(pos == len(rows)) or np.any(hosts[pos] != host) or np.any(key[pos] > observed.end):
        raise ValueError("An event does not contain any host sample")
    if np.any(rows.native_split.to_numpy()[pos] != events.native_split.to_numpy()):
        raise ValueError("Split mismatch at event start")
    st = dejavu.Bundle(key, tuple(graph), feats, segments, observed, split, events_split)
    audit = {
        "features": sensors,
        "rows": len(rows),
        "hosts": len(names),
        "unmapped": missing,
        "candidates": list(graph),
        "splits": {
            name: {"rows": int((split == i).sum()), "events": int((events_split == i).sum())}
            for name, i in SPLITS.items()
        },
    }
    return st, audit, rows, events


def run(folder: Path, out: Path):
    st, info, rows, _events = load(folder)
    methods = dejavu.train_scores(st)
    records = []
    out.mkdir(parents=True, exist_ok=True)
    info["methods"] = {}
    for name, values in methods.items():
        th = continuous.choose_threshold(
            st.times, values, dejavu.subset(st, 1), st.split == 1, segments=st.segment
        )
        info["methods"][name] = {}
        for split in ("native_test", "v3_mixed_holdout_stress"):
            index = SPLITS[split]
            mask = st.split == index
            if not mask.any():
                continue
            truth = dejavu.subset(st, index)
            counts, _ = continuous.evaluate(
                st.times, st.roots, values, truth, th, mask, segments=st.segment
            )
            info["methods"][name][split] = counts
            for a in continuous.alerts(values, th, mask, segments=st.segment):
                order = np.argsort(-values[a], kind="stable")
                records.append(
                    {
                        "method": name,
                        "native_split": split,
                        "host_id": rows.host_id.iat[a],
                        "t_window": int(rows.t_window.iat[a]),
                        "score": float(values[a, order[0]]),
                        "top3": [st.roots[i] for i in order[:3]],
                        "tied_top": int((values[a] == values[a].max()).sum()),
                    }
                )
    (out / "native.json").write_text(
        json.dumps(info, indent=2, allow_nan=False, ensure_ascii=False) + "\n"
    )
    (out / "alarms.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records)
    )
    print(json.dumps(info["methods"]["multi"], indent=2))
    return info
