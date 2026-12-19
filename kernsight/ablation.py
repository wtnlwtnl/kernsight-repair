"""Post-hoc AMTrace ablations with the original experiment's locked splits."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import amtrace as am
from .metrics import paired_bootstrap


def run(path: Path, out: Path):
    out.mkdir(exist_ok=True, parents=True)
    clock = am.load(path)
    x = am.build_features(clock)
    e = clock.events
    train, val, test = [clock.rows.split.to_numpy() == s for s in ("train", "val", "test")]
    y = np.zeros(len(x), dtype=np.uint8)
    train_idx = clock.index[e.split.to_numpy() == "train"]
    y[train_idx] = 1
    labels = e.root_metric.to_numpy()[e.split.to_numpy() == "train"]
    m = len(am.SENSORS)
    n = len(am.RAW)
    variants = {
        "raw+long": list(range(n)) + list(range(x.shape[1] - m, x.shape[1])),
        "raw+shorts": list(range(n + 3 * m)),
        "without-long": list(range(x.shape[1] - m)),
        "without-margin": list(range(n + 3 * m)) + list(range(x.shape[1] - m, x.shape[1])),
        "full": list(range(x.shape[1])),
    }
    tables = {}
    report = {}
    for k, cols in variants.items():
        f = x[:, cols]
        alarms, choice, _ = am.fit_detector(clock, f, y, train, val, test)
        learner = am.model(root=True).fit(f[train_idx], labels)
        ranks = learner.classes_[np.argsort(-learner.predict_proba(f[alarms]), axis=1)]
        stats, tab = am.score(clock, alarms, ranks)
        tables[k] = tab
        report[k] = {**stats, "selection": choice}
        print(k, stats["f1"], stats["yield1"], flush=True)
    b = tables["full"]
    for k, tab in tables.items():
        if k != "full":
            report[k]["paired_full_minus"] = paired_bootstrap(b.right1, tab.right1, b.node_id)
    (out / "ablation.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report
