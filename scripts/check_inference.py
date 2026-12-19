"""Compare the public, label-free diagnosis API to the research runners.

Requires trusted local --save-models outputs and raw data. The output contains
only counts. Scoring labels and metadata enter after prediction.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from kernsight import amtrace as am
from kernsight import operate
from kernsight import rcaeval as re


def host_check(root, runs):
    clock = am.load(root)
    test = clock.rows.loc[clock.rows.split == "test", am.ID + am.RAW]
    for name, which in (("amtrace", "full"), ("persistent", "0.1"), ("budget", "10")):
        p = runs / name
        idx = []
        order = []
        primary = 0
        extra = 0
        for _, group in test.groupby("node_id", sort=False):
            observed = group.reset_index(drop=True)
            a = operate.host_profile(observed, p / f"{name}.joblib", all_alarms=True)
            times = observed.t_window.to_numpy()
            log = a["notifications"]
            issued = [q["alarm"] for q in log]
            if (
                not np.all(np.diff(issued) > 0)
                or len(issued) != a["primary_count"] + a["extra_count"]
            ):
                raise ValueError("Duplicated or missing notification")
            rows = np.searchsorted(times, issued)
            if not np.array_equal(times[rows], issued):
                raise ValueError("Off-clock alarm")
            idx.extend(group.index[rows])
            order.extend([[q["metric"] for q in rec["candidates"]] for rec in log])
            primary += a["primary_count"]
            extra += a["extra_count"]
            if name == "budget":
                used = np.cumsum([rec["evidence"] == "persistent" for rec in log])
                if np.any(used * 10 > np.arange(1, len(used) + 1) - used):
                    raise ValueError("Broken host allowance")
        doc = json.loads((p / f"{name}.json").read_text())["methods"][which]
        metrics, events = am.score(clock, np.asarray(idx, int), np.asarray(order))
        for metric in ("events", "alarms", "matched", "yield1", "yield3"):
            if not np.isclose(metrics[metric], doc[metric], rtol=0, atol=1.0e-12):
                raise ValueError(f"Host-level results differ for {name} {metric}")
        if name == "amtrace":
            alarms = pd.read_csv(p / "amtrace-alarms.csv", dtype={"node_id": str})
            if not clock.rows.loc[idx, am.ID].reset_index(drop=True).equals(
                alarms[am.ID]
            ) or not np.array_equal(
                np.asarray(order), np.array([s.split("|")[:3] for s in alarms.roots])
            ):
                raise ValueError("Changed timestamp or top three for an onset alert")
        else:
            logged = pd.read_csv(p / f"{name}.csv.gz", dtype={"method": str})
            cols = ["detected", "delay", "right1", "right3"]
            pd.testing.assert_frame_equal(
                events[cols], logged.loc[logged.method == which, cols].reset_index(drop=True)
            )
        print(
            name,
            test.node_id.nunique(),
            "hosts",
            primary,
            "primary",
            extra,
            "extra",
            len(events),
            "events",
            int(events.right1.sum()),
            "correct",
            flush=True,
        )


def service_check(root, runs):
    p = runs / "shift"
    ids = re.get_index(root)
    logs = pd.read_csv(p / "shift-events.csv")
    target = logs.loc[(logs.alpha == 0.1) & ~logs.local & (logs.method == "relative")]
    if set(target.case) != set(ids.case) or target.case.duplicated().any():
        raise ValueError("Missing service decisions")
    aligned = target.set_index("case")
    alarms = 0
    ties = [0, 0]
    for row in ids.itertuples():
        frame = re.read(root / (row.case + ".parquet"))
        output = operate.services_profile(frame, p / (row.system + ".joblib"))
        ref = aligned.loc[row.case]
        if pd.isna(ref.alarm):
            if output["status"] != "no_alarm" or output["alarm"] is not None:
                raise ValueError("Unexpected alarm")
            continue
        alarms += 1
        t = frame.time.iloc[(int(ref.alarm) + 1) * re.BLOCK - 1]
        if output["alarm"] != t or not np.isclose(ref.threshold, output["threshold"]):
            raise ValueError("Service alarm differs from the research runner")
        names = [q["service"] for q in output["candidates"]]
        for j, k in enumerate((1, 3)):
            value = ref["yield" + str(k)]
            predicted = (
                0 <= t - row.inject_time <= re.BUDGET and row.root_cause_service in names[:k]
            )
            if 0 < value < 1:
                # The interface returns a list, the research runner averages ties.
                ties[j] += 1
            elif int(predicted) != value:
                raise ValueError(f"Mismatch in top {k} at {row.case}")
    print(
        "relative",
        len(ids),
        "cases",
        alarms,
        "alerts. Fractional top-1 and top-3 credits",
        ties,
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument(
        "--trusted-runs", required=True, type=Path, help="Local, trusted model directory"
    )
    parser.add_argument("--only", choices=("hosts", "services"))
    args = parser.parse_args()
    if args.only != "services":
        host_check(args.data / "amtrace", args.trusted_runs)
    if args.only != "hosts":
        service_check(args.data / "rcaeval", args.trusted_runs)


if __name__ == "__main__":
    main()
