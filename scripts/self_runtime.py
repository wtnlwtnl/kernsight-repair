"""A matched-batch workload using the original AMTrace ranking implementations.

The operational pipeline stays untouched. This driver passes only the fields
consumed by the next kernel. All derived scores are created inside a call.
"""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from importlib.metadata import version

import legacy_pairs as pairs
import pandas as pd

speed = pairs.speed
SPLITS = ("val", "test")


def projection(row, answer):
    """Produce exactly the candidate and score fields required by both later kernels."""

    def metrics(name):
        return "|".join(answer.get(name, ()))

    def score(name):
        return json.dumps(answer.get(name, {}), ensure_ascii=False)

    return {
        "event_id": row.event_id,
        "node_id": row.node_id,
        "start_time": row.start_time,
        "end_time": row.end_time,
        "split": row.split,
        "model_name": row.model_name,
        "root_type": row.root_type,
        "root_metric": row.root_metric,
        "pyrca_top_metrics": metrics("top_metrics"),
        "pyrca_scores_json": score("scores"),
        "pyrca_raw_top_metrics": metrics("raw_top_metrics"),
        "pyrca_raw_scores_json": score("raw_scores"),
        "candidate_metrics": metrics("candidate_metrics"),
        "features_used": metrics("features"),
        "deviation_scores_json": score("deviation_scores"),
        "directional_deviation_scores_json": score("directional_deviation_scores"),
        "onset_scores_json": score("onset_scores"),
        "hgb_root_candidate_scores_json": score("hgb_candidate_scores"),
        "status": answer["status"],
        "skip_reason": answer.get("skip_reason", ""),
    }


def check_records(fresh, archived):
    """Match the production CSV after parsing, including all fallback tie-breakers."""
    keys = (
        "status",
        "skip_reason",
        "root_metric",
        "root_type",
        "candidates",
        "signal_scores",
        "fallback_rank",
    )
    for a, b in zip(fresh, archived, strict=True):
        if a["row"]["event_id"] != b["row"]["event_id"]:
            raise ValueError("Alert order changed")
        for key in keys:
            if a[key] != b[key]:
                raise ValueError(f"Different field crossing the first boundary: {key}")


def measured(function, *args):
    clock = time.perf_counter_ns()
    cpu = time.process_time_ns()
    value = function(*args)
    return value, time.perf_counter_ns() - clock, time.process_time_ns() - cpu


class Update:
    def __init__(self, base):
        if os.getcwd() != str(speed.RUNTIME):
            raise ValueError("Use relative paths from the original runtime folder")
        plan = speed.commands()
        self.rank, self.flags = pairs.load_module(speed.SOURCES[0], plan[speed.PHASES[0]])
        _, test_flags = pairs.load_module(speed.SOURCES[0], plan[speed.PHASES[1]])
        self.tune, self.grid = pairs.load_module(speed.SOURCES[1], plan[speed.PHASES[2]])
        self.lag, self.fit = pairs.load_module(speed.SOURCES[2], plan[speed.PHASES[3]])
        self.rank._set_amtrace_paths(self.flags)
        if (
            self.flags.candidate_policy != "root_plus_deviation"
            or self.flags.use_domain_graph
            or self.fit.candidate_source != "pyrca"
            or self.grid.grid_step != 0.1
            or self.grid.top_k != 5
            or self.fit.normal_before_seconds != self.flags.normal_before_seconds
            or self.flags.split != "val"
            or test_flags.split != "test"
            or self.fit.split != "test"
            or self.fit.eval_split_filter
            or any(
                getattr(test_flags, k) != v
                for k, v in vars(self.flags).items()
                if k not in ("split", "output_dir")
            )
        ):
            raise ValueError("Unexpected original settings")
        self.available = set(self.rank._available_feature_columns(self.rank._metrics_header()))
        self.root = set(self.rank.ROOT_CAUSE_METRIC_SET) & self.available
        if (
            self.available != set(self.lag._available_feature_columns(self.lag._metrics_header()))
            or len(self.root) != 8
        ):
            raise ValueError("Feature universe changed")
        self.edges = pd.DataFrame(
            columns=["event_id", "src_metric", "dst_metric", "edge_confidence_v2"]
        )
        self.baselines = {}
        self.events = {}
        self.nodes = {}
        self.times = {}
        self.meta = {
            "versions": {k: version(k) for k in base["versions"]},
            "inputs": {},
            "roles": {},
        }
        for f in (self.flags.input_file, *self.rank.METRICS_PARTS):
            if (entry := speed.describe(f)) != base["inputs"][f.name]:
                raise ValueError("Unrecognized ranking input")
            self.meta["inputs"][f.name] = entry
        keys = set()
        for split, flags, saved in zip(
            SPLITS,
            (self.flags, test_flags),
            (self.grid.val_input, self.grid.test_input),
            strict=True,
        ):
            events = self.rank._select_events(flags)
            ids = events["event_id"].tolist()
            expected = base["phases"]["second-base-" + split]["csv"][saved.name]
            if speed.describe(saved) != expected["current"] or len(ids) != expected["rows"]:
                raise ValueError("Production record inventory differs")
            self.baselines[split] = self.tune._read_input(saved)
            if (
                ids != self.baselines[split]["event_id"].tolist()
                or len(set(ids)) != len(ids)
                or keys.intersection(ids)
            ):
                raise ValueError("Selected events are repeated or out of order")
            keys.update(ids)
            self.events[split] = list(events.itertuples(index=False))
            table = self.rank._read_metrics_subset(
                events, sorted(self.root), flags.normal_before_seconds, flags.chunksize
            )
            self.nodes[split] = {str(k): g for k, g in table.groupby("node_id", sort=False)}
            self.times[split] = {
                k: self.rank.ordered_times(g) for k, g in self.nodes[split].items()
            }
            self.meta["roles"][split] = {
                "count": len(ids),
                "alerts": pairs.digest(ids),
                "nodes": len(self.nodes[split]),
                "sensor_rows": len(table),
            }
            if split == "test":
                self.lagged = self.lag._build_node_metric_index(table)
                self.time_index = {k: self.lag.ordered_times(g) for k, g in self.lagged.items()}
            self.empty = table.iloc[:0]
            print("Indexed", split, len(ids), len(table), flush=True)

    def first(self, positions, old):
        result = {}
        for split in SPLITS:
            rows = []
            for i in positions[split]:
                e = self.events[split][i]
                node = str(e.node_id)
                answer = self.rank._rank_metrics_for_event(
                    e,
                    self.nodes[split].get(node, self.empty),
                    self.edges,
                    self.available,
                    self.flags,
                    times=None if old else self.times[split].get(node),
                    reference=old,
                )
                rows.append((answer, projection(e, answer)))
            result[split] = rows
        return result

    def second(self, ranked, old):
        frames = {k: pd.DataFrame([v for _, v in ranked[k]]) for k in SPLITS}
        records = {k: self.tune._prepare_records(frames[k]) for k in SPLITS}
        best, grid = self.tune._tune_weights(
            records["val"], self.grid.grid_step, self.grid.top_k, reference=old
        )
        annotated = {
            k: self.tune._annotate_dataframe(
                frames[k], records[k], best["weights"], self.grid.top_k, self.grid.policy_name
            )
            for k in SPLITS
        }
        return records, best, grid, annotated

    def third(self, annotated, old):
        output = []
        for r in annotated["test"].itertuples(index=False):
            if not set(self.lag._candidate_metrics(r, self.available, self.fit)).issubset(
                self.root
            ):
                raise ValueError("Unprepared lagged metric")
            val = self.lag._rank_event(
                r,
                self.lagged,
                self.available,
                self.fit,
                times=None if old else self.time_index.get(str(r.node_id)),
                reference=old,
            )
            output.append(val)
        return output

    def execute(self, positions, slow, *, inspect=False):
        if type(slow) is not int or not 0 <= slow < 8:
            raise ValueError("Unknown execution mode")
        x, wa, ca = measured(self.first, positions, bool(slow & 1))
        (records, best, sweep, frames), wb, cb = measured(self.second, x, bool(slow & 2))
        z, wc, cc = measured(self.third, frames, bool(slow & 4))
        if inspect:
            for k in SPLITS:
                check_records(
                    records[k], self.tune._prepare_records(self.baselines[k].iloc[positions[k]])
                )
        if len(sweep) != 1001:
            raise ValueError("Incomplete validation sweep")
        detail = {k: frames[k].to_dict(orient="records") for k in SPLITS}
        return {
            "output": [pairs.digest(x), pairs.digest((best, sweep, detail)), pairs.digest(z)],
            "weights": pairs.digest(best["weights"]),
            "status": {
                **{k: dict(Counter(r["status"] for r, _ in x[k])) for k in SPLITS},
                "lagged": dict(Counter(r["status"] for r in z)),
            },
            "wall": [wa, wb, wc],
            "cpu": [ca, cb, cc],
        }
