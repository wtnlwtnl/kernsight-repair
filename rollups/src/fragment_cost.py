"""Check two additional labels across all code fragments belonging to each symbol."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from statistics import median

from blob_results import funcs
from loop_cost import HERE, RESIZE, STRING, UNIT, loops, verify_code
from records import ROOT, check
from score import write

FORECAST = {
    (163111, "p"): 10,
    (163111, "m163108"): 10,
    (163111, "w"): 11,
    (166613, "p"): 10,
    (166613, "w"): 12,
}


def select(fragments, label):
    groups = set()
    bodies = []
    for i, part in enumerate(fragments):
        name = part["symbol"]
        check(label == part["name"] and part["cold"] == name.endswith(".cold"), "function name")
        groups.add(name.removesuffix(".cold"))
        verify_code(part["code"], part["bytes"])
        bodies.extend(dict(piece=i, cold=int(part["cold"]), **r) for r in loops(part["code"]))
    main = sum(not f["cold"] for f in fragments)
    options = [r for r in bodies if r["candidate"]]
    choice = options[0] if len(groups) == main == len(options) == 1 else None
    return bodies, choice


def slopes(n, trace, label, body):
    positions = {}
    for i, r in enumerate(trace["runs"]):
        totals = funcs(trace["counts"], i)
        check(sum(totals.values()) == r["instructions"], "profile total")
        if label in totals:
            positions.setdefault(r["name"], []).append(totals[label])
    low = 15 if n == 163111 else 0
    high = 30
    blocks = (high - low) * UNIT // 16
    for axis in ("binary", "text") if n == 163111 else ("text",):
        for other in (0, 15, 30) if n == 163111 else (0, 30):

            def key(i, axis=axis, other=other):
                return f"b{i}-t{other}" if axis == "binary" else f"b{other}-t{i}"

            a, b = (positions.get(key(i), []) for i in (low, high))
            ready = len(a) == len(b) == 3
            fit = ready and body is not None
            prediction = body["static"] * blocks if body else ""
            diff = median(b) - median(a) if ready else ""
            yield dict(
                axis=axis,
                other_mib=other,
                small=key(low),
                large=key(high),
                blocks=blocks,
                measured=diff,
                predicted=prediction,
                error=diff - prediction if fit else "",
                low=min(b) - max(a) - prediction if fit else "",
                high=max(b) - min(a) - prediction if fit else "",
            )


def report(directory, first, later):
    tests, candidates, measurements = [], [], []
    names = {f"{n}-{k}.json" for n, k in FORECAST}
    check({p.name for p in directory.glob("*.json")} == names, "record roster")
    for (n, k), forecast in FORECAST.items():
        prime = json.loads((HERE / "loops" / f"{n}-ci-{k}.json").read_bytes())
        record = json.loads((directory / f"{n}-{k}.json").read_bytes())
        label = RESIZE if n == 163111 else STRING
        check(
            record["event"] == n
            and record["role"] == k
            and record["label"] == label
            and all(prime[f] == record[f] for f in ("driver", "nm", "objdump")),
            "compiler identity",
        )
        pieces = record["fragments"]
        rows, body = select(pieces, label)
        path = first / (k + ".json.gz") if n == 163111 else later / ("ci-" + k + ".json.gz")
        trace = json.loads(gzip.decompress(path.read_bytes()))
        check(
            trace["role"] == k
            and trace["archives"]["rustc"]["sha256"] == prime["source"]["artifact"],
            "trace",
        )
        steps = list(slopes(n, trace, label, body))
        usable = [row for row in steps if row["error"] != ""]
        key = dict(event=n, role=k, operation="resize" if n == 163111 else "text")
        candidates.extend(dict(**key, **r) for r in rows)
        measurements.extend(dict(**key, **r) for r in steps)
        tests.append(
            dict(
                **key,
                fragments=len(pieces),
                branches=len(rows),
                candidates=sum(r["candidate"] for r in rows),
                forecast=forecast,
                observed=body["static"] if body else "",
                agrees=int(forecast == body["static"]) if body else "",
                comparisons=len(steps),
                available=len(usable),
                exact=sum(r["error"] == 0 for r in usable),
                always_exact=sum(r["low"] == r["high"] == 0 for r in usable),
                worst=max((max(abs(r["low"]), abs(r["high"])) for r in usable), default=""),
            )
        )
    return dict(checks=tests, branches=candidates, slopes=measurements)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key, path in [
        ("records", HERE / "fragments"),
        ("first", HERE / "observations"),
        ("later", HERE / "merge"),
        ("output", ROOT / "replication/results"),
    ]:
        p.add_argument("--" + key, type=Path, default=path)
    a = p.parse_args()
    result = report(a.records, a.first, a.later)
    for name, table in result.items():
        if table:
            write(a.output / ("fragment_" + name + ".csv"), table)
    print(len(result["checks"]), "symbol groups,", len(result["slopes"]), "size contrasts")
