"""A held-out transfer check on the continuous minute traces bundled with Nezha."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import continuous as stream
from . import rcaeval as re
from . import shift

DAYS = {"ob": ("2022-08-22", "2022-08-23"), "tt": ("2023-01-29", "2023-01-30")}
SENSORS = {
    "CpuUsage(m)": "cpu",
    "MemoryUsage(Mi)": "mem",
    "PodServerLatencyP90(s)": "latency-90",
    "PodWorkload(Ops)": "workload",
}


def utc(values):
    return pd.to_datetime(values, format="mixed", utc=True).astype("int64").to_numpy() / 1e9


def from_day(directory: Path):
    arrays = {}
    times = []
    mismatched = 0
    for file in sorted((directory / "metric").glob("*_metric.csv")):
        frame = pd.read_csv(file, usecols=["Time", "TimeStamp", "PodName", *SENSORS])
        pod = file.name.removesuffix("_metric.csv")
        if not (frame.PodName == pod).all() or not frame.Time.str.contains(r"\+0000 UTC").all():
            raise ValueError(f"Invalid pod name or UTC clock in {file}")
        t = utc(frame.Time.str.split(" +0000", regex=False).str[0])
        if not np.all((np.diff(t) > 55) & (np.diff(t) < 65)):
            raise ValueError(f"Invalid sample order in {file}")
        times.append(t)
        mismatched += int((np.abs(np.floor(t) - frame.TimeStamp) > 2).sum())
        channel = np.zeros((len(frame), len(re.TYPES)))
        for src, dest in SENSORS.items():
            x = (
                pd.to_numeric(frame[src], errors="coerce")
                .replace([np.inf, -np.inf], np.nan)
                .ffill()
                .fillna(0)
            )
            channel[:, re.TYPES.index(dest)] = x.to_numpy()
        arrays[pod] = channel
    if not arrays or np.ptp(times, axis=0).max() > 5:
        raise ValueError("Missing or asynchronous samples")
    st = re.Stream(
        np.max(times, axis=0),
        tuple(arrays),
        np.stack(list(arrays.values()), axis=1),
        np.empty(0),
        {},
    )
    return shift.scaled(st), mismatched


def labels(directory, numeric=False):
    j = json.loads((directory / (directory.name + "-fault_list.json")).read_text())
    events = pd.DataFrame(item for block in j.values() for item in block)
    text = utc(events.inject_time)
    epoch = events.inject_timestamp.to_numpy(float)
    t = epoch if numeric else text
    order = np.argsort(t)
    roots = tuple((p,) for p in events.inject_pod.to_numpy()[order])
    return stream.Labels(t[order], np.nextafter(t[order] + 180.0, -np.inf), roots), int(
        (text != epoch).sum()
    )


def run(data: Path, out: Path, models: Path):
    out.mkdir(exist_ok=True, parents=True)
    results = {}
    rows = []
    for held, (dev, test) in DAYS.items():
        # This path must refer to the user's own output of 'shift --save-models'.
        fitted, original = joblib.load(models / (held + ".joblib"))
        if set(fitted) != set(shift.VIEWS):
            raise ValueError("Expected the shift models, not raw RCAEval estimators")
        byday = {}
        scores = []
        for day in (dev, test):
            folder = data / "rca_data" / day
            st, bad = from_day(folder)
            truth, mismatch = labels(folder)
            if {k[0] for k in truth.roots} - set(st.services):
                raise ValueError("Missing candidate pod")
            scores.append((st, truth, shift.infer(st, fitted)))
            byday[day] = {
                "timesteps": len(st.times),
                "pods": len(st.services),
                "events": len(truth.start),
                "timestamp_conflicts": bad,
                "injection_conflicts": mismatch,
                "startup_events": int((truth.start < st.times[re.WARM]).sum()),
            }
        init, train_y, train = scores[0]
        final, test_y, values = scores[1]
        alt, _ = labels(data / "rca_data" / test, numeric=True)
        report = {k: {} for k in ("source", "dev", "dev_numeric")}
        for method, score in values.items():
            threshold = stream.choose_threshold(init.times, train[method], train_y)
            for tag, th, y in [
                ("source", original[method], test_y),
                ("dev", threshold, test_y),
                ("dev_numeric", threshold, alt),
            ]:
                record, cases = stream.evaluate(final.times, final.services, score, y, th)
                report[tag][method] = record
                for case in cases:
                    rows.append(dict(day=test, system=held, clock=tag, method=method, **case))
        results[held] = {"days": byday, **report}
        print(
            held,
            pd.DataFrame(report["dev"])
            .T[["events", "alarms", "hits", "f1", "yield1"]]
            .round(4)
            .to_string(),
        )
    pd.DataFrame(rows).to_csv(out / "nezha-events.csv", index=False)
    (out / "nezha.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    return results
