"""Resource accounting for the studies using the same timed rustc-perf runner.

Elapsed intervals from concurrent profilers are not CPU time. Native
latencies, source builds, tool setup and separate diagnostic programs
are deliberately outside the accounting boundary.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median

from records import ROOT, check
from score import write

# Relative path, fixed event for source builds, required complete triplicates.
PANELS = {
    "first": ("replication/observations", None, 154),
    "controlled": ("replication/controlled", None, 154),
    "installation": ("replication/installation/observations", None, 5),
    "tests_only": ("replication/tests_only/observations", None, 34),
    "small": ("replication/small/observations", None, 242),
    "bridge": ("replication/bridge/observations", None, 132),
    "tools_cross": ("repair/components/observations", 165760, 9),
    "components": ("replication/tests_only/exchange", None, 16),
    "review": ("confirmation/observations", None, 68),
    "edits": ("repair/transfer/observations", 165760, 155),
    "fusion": ("repair/fusion/observations", 165760, 139),
    "indexed": ("repair/indexed/extension/observations", 166613, 62),
    "field_sites": ("repair/sites/observations", 166613, 39),
    "field_revisit": ("repair/sites/early/observations", 165760, 58),
    "threshold": ("repair/sites/early/threshold/original", 165760, 9),
    "threshold_rebuilt": ("repair/sites/early/threshold/rebuilt", 165760, 3),
    "removals": ("repair/removals/observations", 165760, 155),
    "reexports": ("repair/reexports/observations", 162859, 30),
    "quartet_1": ("powerset/observations", 162859, 306),
    "quartet_2": ("controls/164224/observations", 164224, 68),
    "quartet_3": ("controls/166613/observations", 166613, 68),
}


@dataclass(frozen=True)
class Trial:
    event: int
    key: int
    label: str
    started: int
    prepared: int
    finished: int
    instructions: int
    archives: tuple


def epoch(stamp):
    d = datetime.fromisoformat(stamp)
    check(d.utcoffset() is not None and d.microsecond == 0, "expected whole seconds and zone")
    return int(d.timestamp())


def trials(folder, fixed, required):
    files = sorted(folder.glob("*.json"))
    check(len(files) == required, f"expected {required} profile records in {folder}")
    ids = set()
    for path in files:
        obj = json.loads(path.read_bytes())
        if fixed is None and "packages" in obj:
            event, label = int(obj["event"]), obj["label"]
            if obj["status"] == "incompatible":
                check(label in ("tp", "pt") and not obj["runs"], "profiles for incompatible pair")
                continue
            check(obj["status"] == "accepted", "unknown preflight")
            archives = tuple(
                (x["sha256"], x["bytes"])
                for package in obj["packages"].values()
                for x in package.values()
            )
        elif fixed is None:
            event, label = int(obj["event"]), obj["role"]
            archives = tuple((x["sha256"], x["bytes"]) for x in obj["archives"].values())
        else:
            event, label = fixed, obj["label"]
            archives = ()
        k = int(obj["cell"])
        key = (event, k, label)
        check(key not in ids, "duplicate task")
        ids.add(key)
        check(sorted(x["repeat"] for x in obj["runs"]) == [1, 2, 3], "not a triplicate")
        for r in obj["runs"]:
            a, b, c = (epoch(r[t]) for t in ("started", "prepared", "finished"))
            check(a <= b <= c and r["instructions"] > 0, "invalid record")
            yield Trial(event, k, label, a, b, c, r["instructions"], archives)


def occupied(intervals):
    """Number of seconds covered by at least one interval."""
    right = None
    total = 0
    for a, b in sorted(intervals):
        check(a <= b, "invalid interval")
        if right is None or right < a:
            right = a
        if right < b:
            total += b - right
            right = b
    return total


def summarize(scope, values):
    inv = {}
    for r in values:
        for digest, n in r.archives:
            check(n > 0 and inv.setdefault(digest, n) == n, "inconsistent archive size")
    durations = [r.finished - r.prepared for r in values]
    check(values and len(values) % 3 == 0, "incomplete triplicates")
    return dict(
        scope=scope,
        events=len({r.event for r in values}),
        event_keys=len({(r.event, r.key) for r in values}),
        triples=len(values) // 3,
        runs=len(values),
        prepare_s=sum(r.prepared - r.started for r in values),
        profile_s=sum(durations),
        covered_s=occupied((r.prepared, r.finished) for r in values),
        median_s=median(durations),
        max_s=max(durations),
        distinct_ci_archives=len(inv),
        distinct_ci_bytes=sum(inv.values()),
        instructions=sum(r.instructions for r in values),
    )


def report(root):
    all_runs = []
    for name, (path, ev, n) in PANELS.items():
        runs = list(trials(root / path, ev, n))
        yield summarize(name, runs)
        all_runs.extend(runs)
    yield summarize("combined", all_runs)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "replication/results/workload_cost.csv")
    a = p.parse_args()
    totals = list(report(ROOT))
    write(a.output, totals)
    print(totals[-1])
