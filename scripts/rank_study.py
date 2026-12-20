"""Compare first alarms, preserving the pilot and confirmation of the earlier study."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path

import alarm_rules as scoring
import numpy as np
import otava_trial as history

from kernsight import rank_alarm as ra


def first_signals(st):
    channels = history.channels(st)
    ref = channels[: ra.WARM]
    dev = np.median(np.abs(ref - np.median(ref, axis=0)), axis=0)
    gate = np.maximum([1.25] + [1.50] * (channels.shape[1] - 1), 1 + 4 * 1.4826 * dev)
    measurements = np.column_stack((st.times.sum(axis=1), st.times))
    watcher = ra.Monitor(measurements[: ra.WARM])
    answers = dict.fromkeys(ra.SIGNALS)
    for i in range(ra.WARM, len(measurements)):
        fired = watcher.add(measurements[i], (channels[i] / gate > 1).tolist())
        for key in fired:
            if answers[key] is None:
                answers[key] = i
    if answers["two"] != st.first("combined", "contract", 1):
        raise ValueError("Reference threshold path disagrees")
    return answers


def score(spec, st, extra, old, *, database):
    if spec["index"] != old["index"] or spec["change"] != old["switch"]:
        raise ValueError("Changed deployment")
    if database:
        _, _, guards, (chart, _, blocks, held, _) = extra
        limits = chart.limits
    else:
        _, blocks, held = extra
        guards = dict.fromkeys(range(8), True)
        limits = tuple((1.5 * st.expected[0]).tolist())
    records = {}
    reuse = {}
    for name, t in first_signals(st).items():
        rank = ()
        if t is not None and t >= spec["change"]:
            rank = chart.propose(t, spec["edit"]).orders["plan"][:3] if database else st.rank(t)
            if rank not in reuse:
                reuse[rank] = scoring.decision(blocks, held, guards, rank, limits, not database)
        records[name] = {"at": t, "rank": list(rank), **reuse.get(rank, {})}
    prior = old["algorithms"]
    if records["two"] != prior["time"]:
        raise ValueError("Changed nomination, clock or support under the original detector")
    for name in ("bayes", "aligned", "cusum", "hunter"):
        if name in prior:
            records[name] = prior[name]
    return {k: old[k] for k in ("index", "group", "switch")} | {"algorithms": records}


def episode_groups(root, source):
    panel = history.stream(root, root / "otava", source)
    with gzip.open(root / "alarm-rules" / (source + ".jsonl.gz"), "rt") as f:
        for (spec, st, extra, _, _), old in zip(panel, map(json.loads, f), strict=True):
            yield score(spec, st, extra, old, database=source == "paths")


def paired(group, name):
    result = scoring.compare(group, "two")
    for key, v in result.items():
        for rival in ("three", "bayes"):
            wins = sum(
                scoring.success(row["algorithms"][key])
                and not scoring.success(row["algorithms"][rival])
                for row in group
            )
            losses = sum(
                scoring.success(row["algorithms"][rival])
                and not scoring.success(row["algorithms"][key])
                for row in group
            )
            if result[rival]["boundary"] + wins - losses != v["boundary"]:
                raise ValueError("Broken paired contrast")
            v["vs_" + rival] = [wins, losses]
        before = after = 0
        for row in group:
            reference = row["algorithms"]["two"]
            new = row["algorithms"][key]
            if scoring.success(new) and not scoring.success(reference):
                before += int(reference["at"] is not None and reference["at"] < row["switch"])
            if scoring.success(reference) and not scoring.success(new):
                after += int(new["at"] is None)
        v["gain_from_early"] = before
        v["loss_to_silence"] = after
    if result["two"]["n"] != len(group) or result["rank"]["early"] > result["two"]["early"]:
        raise ValueError(f"Impossible episode accounting in {name}")
    return result


def evaluate(root, out, source, verify):
    rows = list(episode_groups(root, source))
    if len(rows) != history.COUNTS[source] or len(rows) != len({row["index"] for row in rows}):
        raise ValueError("Lost or duplicated a release")
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)
    table = {k: paired(v, k) for k, v in sorted(groups.items())}
    data = out / (source + ".jsonl.gz")
    result = out / (source + ".json")
    if verify:
        with gzip.open(data, "rt") as f:
            if list(map(json.loads, f)) != rows:
                raise ValueError("Changed rank decisions")
        if json.loads(result.read_text()) != table:
            raise ValueError("Changed count")
    else:
        text = "".join(json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n" for r in rows)
        with data.open("xb") as f:
            f.write(gzip.compress(text.encode(), mtime=0))
        with result.open("x") as f:
            json.dump(table, f, allow_nan=False, indent=2)
            f.write("\n")
    print(source, {k: v["boundary"] for k, v in table["standard"].items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/rank"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--source", action="append", choices=scoring.SOURCES)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    for key in args.source or scoring.SOURCES:
        evaluate(args.root, args.out, key, args.verify)
