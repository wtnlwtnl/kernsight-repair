"""Reproduce the manuscript's paired uncertainty intervals and alternate endpoints.

Use --export on your own fresh run directories to regenerate the de-identified
per-event tables. Without it this reads only checked-in observations.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
from check_evidence import KNOWN, ROOT, lines, more_policies
from live_pruning import totals

from kernsight.metrics import paired_bootstrap
from kernsight.verification import Evidence, Pair, check, screen


def dump(table, file):
    with gzip.GzipFile(filename=str(file), mode="wb", mtime=0) as dest:
        table.to_csv(dest, index=False, lineterminator="\n")


def export(runs, folder):
    folder.mkdir(exist_ok=True, parents=True)

    def read(dataset, name=None):
        return pd.read_csv(runs / dataset / ((name or dataset) + "-events.csv"))

    a = read("amtrace")
    a["length"] = 1 + (a.end_t_window - a.start_t_window) // 60
    original = read("audit", "legacy")
    merged = a.merge(
        original.drop(columns="node_id"), on="event_id", how="left", validate="many_to_one"
    )
    merged["host"] = pd.factorize(merged.node_id)[0]
    merged["event"] = pd.factorize(merged.event_id)[0]
    dump(
        merged.drop(columns=["node_id", "event_id", "split", "start_t_window", "end_t_window"]),
        folder / "amtrace.csv.gz",
    )
    b = read("rcaeval")
    c = read("shift")
    c = c[c.alpha == 0.1].copy()
    c["method"] = np.where(c.local, "local/", "source/") + c.method
    d = read("bayes")
    combined = pd.concat([b, c, d], ignore_index=True)
    combined["recording"] = pd.factorize(combined.case)[0]
    combined["family"] = pd.factorize(combined.family)[0]
    dump(
        combined[
            [
                "recording",
                "family",
                "system",
                "suite",
                "dataset",
                "fault",
                "method",
                "early",
                "detected",
                "delay",
                "yield1",
                "yield3",
            ]
        ],
        folder / "rcaeval.csv.gz",
    )
    for ds in ("nezha", "traces", "dejavu"):
        follow = read(ds)
        cols = ["day", "start"] if ds != "dejavu" else ["dataset", "start"]
        # All IDs are internal case numbers. Keep the season, never absolute timestamps.
        follow["event"] = pd.factorize(pd.MultiIndex.from_frame(follow[cols]))[0]
        if "alarm" in follow:
            follow["detected"] = follow.alarm.notna()
            follow = follow.drop(columns="alarm")
        dump(follow.drop(columns="start"), folder / (ds + ".csv.gz"))


def breakdown(a):
    full = a[a.method == "full"].copy()

    def row(t):
        return {
            "n": len(t),
            "correct": int(t.right1.sum()),
            "upstream_correct": int(t.first_correct.sum()),
            "overlap": int(t.overlap.sum()),
            "upstream_detected": int(t.first_hit.sum()),
            "detected": int(t.detected.sum()),
            "correct_at_start": int(((t.delay == 0) & t.right1).sum()),
            "detected_at_start": int((t.delay == 0).sum()),
        }

    full["duration"] = pd.cut(
        full.length, [0, 1, 5, 15, np.inf], labels=["one", "2-5", "6-15", "16+"]
    )
    return {
        **{
            col: {k: row(g) for k, g in full.groupby(col, observed=True)}
            for col in ["duration", "root_metric", "label_benchmark_recommendation"]
        },
        "all": row(full),
    }


def rca_stats(t):
    wide = t.pivot(index=["family", "recording"], columns="method", values="yield1")
    compare = [
        ("peer", "multi"),
        ("peer", "bayes-map"),
        ("source/relative", "peer"),
        ("source/relative", "source/relative-one"),
        ("source/relative", "source/envelope"),
        ("source/envelope", "bayes-map"),
        ("local/envelope", "source/envelope"),
        ("local/envelope", "local/relative"),
        ("local/envelope", "local/scaled-peak"),
    ]
    deltas = {
        f"{a} minus {b}": paired_bootstrap(wide[a], wide[b], wide.index.get_level_values("family"))
        for a, b in compare
    }
    return deltas


def alternative_repair(root):
    # A held-out audit scored by target identity and semantics, with no win-count requirement.
    policies = {}
    for part in (1, 2):
        for r in lines(root / f"replay-{part}", "traces.jsonl"):
            wanted = KNOWN[r["scenario"]].targets
            probes = r["probes"]
            base = np.median([v["elapsed"] for v in r["trace"][-2:]])
            decisions = dict(r["decisions"])
            for name in ("median-arms", "median-pairs", "only-gain", "before-after"):
                decisions[name] = more_policies(
                    name, [Evidence(**p["probe"]) for p in probes], base
                )
            for name, i in decisions.items():
                stats = policies.setdefault(
                    name,
                    {
                        "identity": 0,
                        "identity_output": 0,
                        "median20": 0,
                        "median10": 0,
                        "median30": 0,
                        "fixed": 0,
                        "admissions": 0,
                        "non_single": 0,
                    },
                )
                if i is None:
                    continue
                stats["admissions"] += 1
                stats["non_single"] += int(not wanted)
                probe = probes[i]
                if probe["action"] not in wanted:
                    continue
                stats["identity"] += 1
                audit = probe["audit"]
                if not audit["valid"]:
                    continue
                stats["identity_output"] += 1
                for c in (10, 20, 30):
                    stats[f"median{c}"] += int(audit["healthy"] and audit["median_gain"] > c / 100)
                stats["fixed"] += int(audit["healthy"] and audit["improvement"])
    return policies


def pruning(root):
    rows = []
    for r in lines(root / "pruning", "timed.jsonl"):
        for mode in ("full", "lazy"):
            chosen = None
            for i, batch in enumerate(r[mode]["pairs"]):
                v = [Pair(**p) for p in batch]
                if mode == "full":
                    decision = check(v, r["limit_ns"])
                else:
                    decision = screen(v, r["limit_ns"])
                    if decision.count != len(v):
                        raise ValueError("Calls logged after a decisive prefix")
                if decision.accepted:
                    chosen = r["candidates"][i]
                    if i + 1 != len(r[mode]["pairs"]):
                        raise ValueError("Additional calls after acceptance")
                    break
            if r[mode]["action"] != chosen or (
                not chosen and len(r[mode]["pairs"]) != len(r["candidates"])
            ):
                raise ValueError("Futility record does not replay")
        rows.append(r)
    archived = json.loads((root / "pruning/timed.json").read_text())
    archived.pop("seed")
    if archived != totals(rows):
        raise ValueError("Prospective pruning time mismatch")
    frame = pd.DataFrame(
        [
            {"scenario": r["scenario"], "full": r["full"]["ns"], "lazy": r["lazy"]["ns"]}
            for r in rows
        ]
    )
    clustered = frame.groupby("scenario")[["full", "lazy"]].sum().to_numpy()
    idx = np.random.default_rng(782).integers(len(clustered), size=(5000, len(clustered)))
    sums = clustered[idx].sum(1)
    ci = np.quantile(1 - sums[:, 1] / sums[:, 0], [0.025, 0.975])
    return {
        "saved_fraction": archived["wall_saved"],
        "scenario_resampled_ci95": ci.tolist(),
        "scenarios_with_probes": len(clustered),
        "disagreements": archived["different_actions"],
    }


def check_aggregates(results, folder):
    a = pd.read_csv(folder / "amtrace.csv.gz")
    r = pd.read_csv(folder / "rcaeval.csv.gz")
    am = json.loads((results / "amtrace.json").read_text())["methods"]
    for name, t in a.groupby("method"):
        if (
            len(t) != am[name]["events"]
            or t.detected.sum() != am[name]["matched"]
            or not np.isclose(t.right1.mean(), am[name]["yield1"])
        ):
            raise ValueError(f"AMTrace rows do not agree for {name}")
    docs = [
        json.loads((results / (name + ".json")).read_text())
        for name in ("rcaeval", "bayes", "shift")
    ]
    for name, t in r.groupby("method"):
        if "/" in name:
            profile, key = name.split("/")
            info = docs[2][profile + "-0.1"]["overall"][key]
        else:
            info = next(doc["overall"][name] for doc in docs[:2] if name in doc["overall"])
        if (
            len(t) != 735
            or t.early.sum() != info["early"]
            or t.detected.sum() != info["detected"]
            or not np.isclose(t.yield1.mean(), info["yield1"])
        ):
            raise ValueError(f"RCAEval rows do not agree for {name}")
    return a, r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument(
        "--export",
        action="store_true",
        help="Recreate units/*.csv.gz from a complete set of experiment runs",
    )
    parser.add_argument(
        "--write", action="store_true", help="Rebuild study.json from unit and treatment logs"
    )
    args = parser.parse_args()
    units = args.results / "units"
    if args.export:
        export(args.runs, units)
    a, r = check_aggregates(args.results, units)
    output = {
        "amtrace": breakdown(a),
        "rcaeval_paired": rca_stats(r),
        "repair_sensitivity": alternative_repair(args.results),
        "pruning": pruning(args.results),
    }
    dest = args.results / "study.json"
    if args.write:
        dest.write_text(json.dumps(output, indent=2, sort_keys=True, allow_nan=False) + "\n")
    else:
        if output != json.loads(dest.read_text()):
            raise ValueError("Changed summary")
    print(
        "Verified",
        a.event.nunique(),
        "AMTrace events and",
        r.recording.nunique(),
        "RCAEval recordings.",
    )
    print("Pruning", output["pruning"])


if __name__ == "__main__":
    main()
