"""Post-hoc decomposition on Nezha. Window boundaries are known to this diagnostic only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from kernsight import nezha, rcaeval, shift
from kernsight.continuous import hit_credit


def inspect(directory, app, model):
    st, _ = nezha.from_day(directory)
    labels, _ = nezha.labels(directory)
    items = json.loads((directory / (directory.name + "-fault_list.json")).read_text())
    events = sorted(
        [v for values in items.values() for v in values], key=lambda e: e["inject_time"]
    )
    fitted, threshold = joblib.load(model / (app + ".joblib"))
    score = shift.infer(st, fitted)["envelope"]
    examples = []
    for t, root, row in zip(labels.start, labels.roots, events):
        truth = st.services.index(root[0])
        ids = np.flatnonzero(
            (st.times >= t) & (st.times < t + 180) & (np.arange(len(st.times)) > rcaeval.WARM)
        )
        item = {
            "app": app,
            "kind": row["inject_type"],
            "start": t,
            "covered": int(len(ids) > 0),
            "top1": 0.0,
            "top3": 0.0,
            "above_source": 0,
            "active_server_latency": 0,
            "cpu_increase": 0,
        }
        if len(ids):
            values = score[ids].max(0)
            for k in (1, 3):
                item["top" + str(k)] = hit_credit(st.services, values, root, k)
            item["above_source"] = int(values[truth] > threshold["envelope"])
            for key, name in [("latency-90", "active_server_latency"), ("cpu", "cpu_increase")]:
                m = rcaeval.TYPES.index(key)
                baseline = st.values[ids[0] - 6 : ids[0], truth, m]
                item[name] = int(st.values[ids, truth, m].max() > baseline.max())
        examples.append(item)
    return examples


def run(args):
    rows = []
    for app, (_, test) in nezha.DAYS.items():
        rows.extend(inspect(args.data / "rca_data" / test, app, args.models))
    table = pd.DataFrame(rows)
    table["n"] = 1
    by_type = table.drop(columns=["start"]).groupby(["app", "kind"]).sum()
    stats = [dict(app=k[0], kind=k[1], **r.to_dict()) for k, r in by_type.iterrows()]
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "nezha-diagnostic.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(by_type.to_string())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/nezha"))
    cli.add_argument(
        "--models",
        type=Path,
        default=Path("runs/shift"),
        help="Trusted locally trained artifacts only",
    )
    cli.add_argument("--out", type=Path, default=Path("runs/nezha"))
    with threadpool_limits(limits=1):
        run(cli.parse_args())
