"""Count the original reports under both overlap and one-credit protocols."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .metrics import first_hits, harmonic, paired_bootstrap


def run(path: Path, legacy: Path, out: Path, new_cases: Path | None = None):
    out.mkdir(exist_ok=True, parents=True)
    first = legacy / "FirstModule/hgb_detector/outputs/final_round2_eventop"
    source = legacy / "SecondModule/pyrca_rca/outputs/inputs/nooracle_segment_round2"
    last = (
        legacy
        / "FifthModule/foundroot_14b_reporter/outputs/diagnostics/nooracle_segment_round2_clean_report_current_policy"
    )

    def split(p):
        return pd.read_csv(p, dtype={"node_id": str}).query('split == "test"').copy()

    cases = split(path / "amtrace_kernel_events_audited.csv")
    segments = split(first / "predicted_segments.csv")
    join = split(source / "unified_event_inputs.csv")
    report = pd.read_csv(last / "report_quality_rows.csv")
    links = report.merge(
        join, left_on="incident_id", right_on="event_id", how="left", validate="1:1"
    )
    if not links.matched_event_id.notna().all():
        raise ValueError("Report lacks an incident reference")
    links = links.rename(columns={"start_time": "start_t_window", "end_time": "end_t_window"})
    cols = ["node_id", "start_t_window", "end_t_window"]
    seg = segments.merge(
        links[cols + ["incident_id", "selected_root_metric", "matched_event_id"]],
        on=cols,
        how="left",
        validate="1:1",
    )
    seg = seg.sort_values(cols).reset_index(drop=True)
    events = cases.sort_values(cols).reset_index(drop=True)
    events["first_hit"] = False
    events["first_correct"] = False
    events["reported_before_end"] = False
    events["report"] = None
    events["overlap"] = False
    events["overlap_one"] = False
    matched_segments = 0
    changed_assignments = 0
    for host, ev in events.groupby("node_id"):
        pred = seg[seg.node_id == host]
        a, b = ev.start_t_window.to_numpy(), ev.end_t_window.to_numpy()
        t, u = pred.start_t_window.to_numpy(), pred.end_t_window.to_numpy()
        overlaps = (t[:, None] <= b) & (u[:, None] >= a)
        events.loc[ev.index, "overlap"] = overlaps.any(axis=0)
        matched_segments += int(overlaps.any(axis=1).sum())
        # Greedy maximum cardinality pairing of disjoint, ordered interval sets.
        i = j = 0
        while i < len(a) and j < len(t):
            if b[i] < t[j]:
                i += 1
            elif u[j] < a[i]:
                j += 1
            else:
                events.loc[ev.index[i], "overlap_one"] = True
                i += 1
                j += 1
        ii, jj = first_hits(a, b, t)
        mapped = ev.index[ii]
        selected = pred.iloc[jj]
        correct = ev.root_metric.to_numpy()[ii] == selected.selected_root_metric.to_numpy()
        events.loc[mapped, "first_hit"] = True
        events.loc[mapped, "first_correct"] = correct
        events.loc[mapped, "report"] = selected.incident_id.to_numpy()
        events.loc[mapped, "reported_before_end"] = correct & (u[jj] <= b[ii])
        changed_assignments += int(
            (
                (ev.event_id.to_numpy()[ii] != selected.matched_event_id.to_numpy())
                & selected.incident_id.notna().to_numpy()
            ).sum()
        )
    correct = links.selected_root_metric == links.true_root_canonical

    def row(hits, ts):
        return {
            "hit_events": int(hits),
            "hit_segments": int(ts),
            "p": float(ts / len(seg)),
            "r": float(hits / len(events)),
            "f1": float(harmonic(ts / len(seg), hits / len(events))),
        }

    summary = {
        "events": len(events),
        "alarms": len(seg),
        "overlap": row(events.overlap.sum(), matched_segments),
        "overlap_one": row(events.overlap_one.sum(), events.overlap_one.sum()),
        "strict": row(events.first_hit.sum(), events.first_hit.sum()),
        "rows_sent_to_ranking": len(join),
        "reports": len(report),
        "correct_reports": int(correct.sum()),
        "conditional_report_hit1": float(correct.mean()),
        "events_with_report_by_upstream_match": int(links.matched_event_id.nunique()),
        "events_with_any_correct_report_by_upstream_match": int(
            links[correct].matched_event_id.nunique()
        ),
        "strict_changed_assignments": changed_assignments,
        "strict_correct": int(events.first_correct.sum()),
        "strict_yield1": float(events.first_correct.mean()),
        "correct_if_segment_finishes_within_event": int(events.reported_before_end.sum()),
    }
    if new_cases:
        full = pd.read_csv(new_cases).query('method=="full"')
        joint = events.merge(
            full[["event_id", "right1", "detected"]], on="event_id", validate="1:1"
        )
        if len(joint) != len(events):
            raise ValueError("Incomplete paired results")
        summary["paired_full_minus_legacy"] = paired_bootstrap(
            joint.right1, joint.first_correct, joint.node_id
        )
    (out / "legacy.json").write_text(json.dumps(summary, indent=2) + "\n")
    events[
        [
            "event_id",
            "node_id",
            "overlap",
            "overlap_one",
            "first_hit",
            "report",
            "first_correct",
            "reported_before_end",
        ]
    ].to_csv(out / "legacy-events.csv", index=False)
    print(json.dumps(summary, indent=2))
    return summary
