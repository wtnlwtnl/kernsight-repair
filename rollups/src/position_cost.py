"""Compare execution counts at every instruction in every candidate loop."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from blob_inputs import HERE, original
from fragment_cost import FORECAST
from loop_cost import loops, verify_code
from merge_blob import CI, COMMON, earlier
from records import check

TRIALS = {163111: ["b15-t0", "b30-t0", "b0-t15", "b0-t30"], 166613: ["b0-t0", "b0-t30", "b0-t15"]}
FLAGS = [
    "--tool=callgrind",
    "--dump-line=no",
    "--dump-instr=yes",
    "--compress-strings=no",
    "--compress-pos=no",
]


def reference(n, k, bridge=CI):
    check((n, k) in FORECAST, "unknown compiler")
    d = original(k) if n == 163111 else earlier("ci", k, bridge)[1]
    return {f: d[f] for f in ("sha", "archives", "compiler", "source", *COMMON)}


def inventory(n, k):
    def load(name):
        return json.loads((HERE / name).read_bytes())

    parts = load(f"fragments/{n}-{k}.json")
    byte = load(f"loops/{n}-ci-{k}.json")
    check(
        parts["driver"] == byte["driver"] and parts["event"] == n and parts["role"] == k, "compiler"
    )
    functions = []
    if n == 163111:
        functions.extend(("byte", x["name"], x) for x in byte["functions"])
    tag = "resize" if n == 163111 else "text"
    functions.extend((tag, f["symbol"], f) for f in parts["fragments"])
    return parts["driver"], functions


def targets(n, k):
    _, functions = inventory(n, k)
    result = {}
    for i, (name, _, fn) in enumerate(functions):
        verify_code(fn["code"], fn["bytes"])
        for branch in loops(fn["code"]):
            if branch["candidate"]:
                offsets = [
                    r["pc"] for r in fn["code"] if branch["start"] <= r["pc"] <= branch["last"]
                ]
                check(len(offsets) == branch["static"], "loop offsets")
                result[f"{name}-{i}-{branch['start']}"] = dict(
                    label=name, piece=i, offsets=offsets, body=branch["body"]
                )
    return result


def parse(source, driver, positions):
    """Read uncompressed instruction positions. Calls have an inclusive cost row."""
    active = skip = False
    total = covered = 0
    selected = Counter()
    summary = totals = None
    headers = set()
    for line in source:
        line = line.rstrip()
        if skip:
            check(line.startswith("0x"), "missing cost after a call")
            skip = False
        elif line.startswith("calls="):
            skip = True
        elif line.startswith("ob="):
            active = Path(line[3:]).name == driver
        elif line.startswith(("positions:", "events:")):
            headers.add(line)
        elif line.startswith("summary:"):
            check(summary is None, "multiple parts")
            summary = int(line.split()[1])
        elif line.startswith("totals:"):
            totals = int(line.split()[1])
        elif line.startswith("0x"):
            offset, hits = line.split()
            x = int(hits)
            total += x
            if active:
                covered += x
                base = int(offset, 16)
                if base in positions:
                    selected[base] += x
    check(headers == {"positions: instr", "events: Ir"} and not skip, "format")
    check(total == summary == totals and total >= covered > 0, "instruction totals")
    return total, covered, selected


def offsets(row, spec, before, after, expected):
    left, right = before["counts"][row], after["counts"][row]
    deltas = [y - x for x, y in zip(left, right, strict=True)]
    return dict(
        candidate=row,
        body=spec["body"],
        length=len(spec["offsets"]),
        minimum=min(deltas),
        maximum=max(deltas),
        total_change=sum(deltas),
        all_equal=int(len(set(deltas)) == 1),
        worst_error=max(abs(d - expected) for d in deltas),
        exact=int(all(d == expected for d in deltas)),
    )


def assess(event, role, catalog, before, after):
    from blob_inputs import SETTINGS, UNIT

    first, last = (q["setting"] for q in (before, after))
    b, t, _ = SETTINGS[first]
    u, v, _ = SETTINGS[last]
    check((u > b and v == t) or (v > t and u == b), "one-file intervention")
    axis = "binary" if u > b else "text"
    blocks = ((u - b) + (v - t)) * UNIT // 16
    labels = ["byte", "resize"] if event == 163111 else ["text"]
    for label in labels:
        control = label == "byte" and axis == "text"
        expected = 0 if control else blocks
        forecast = (12 if role == "m163108" else 10) if label == "byte" else FORECAST[event, role]
        key = dict(
            event=event, role=role, label=label, axis=axis, before=first, after=last, step=expected
        )
        rows = [
            dict(**key, **offsets(row, spec, before, after, expected))
            for row, spec in catalog.items()
            if spec["label"] == label
        ]
        hits = [q for q in rows if q["exact"]]
        hit = hits[0] if len(hits) == 1 else None
        yield (
            rows,
            dict(
                **key,
                candidates=len(rows),
                exact=len(hits),
                forecast=forecast if not control else "",
                unique_length=hit["length"] if hit and not control else "",
                agrees=int(hit["length"] == forecast) if hit and not control else "",
                nearest=min((q["worst_error"] for q in rows), default=""),
            ),
        )


def report(directory, bridge=CI):
    from blob_inputs import hashes
    from transfer_results import hex64

    trials, measures, totals = [], [], []
    names = {f"{n}-{k}.json" for n, k in FORECAST}
    check({p.name for p in directory.glob("*.json")} == names, "profile roster")
    inputs = hashes()
    for n, k in FORECAST:
        path = directory / f"{n}-{k}.json"
        doc = json.loads(path.read_bytes())
        check(
            doc["event"] == n
            and doc["role"] == k
            and doc["source"] == reference(n, k, bridge)
            and doc["driver"] == inventory(n, k)[0]
            and doc["flags"] == FLAGS
            and doc["hashes"] == inputs,
            "command or program",
        )
        catalog = targets(n, k)
        rows = doc["runs"]
        check([q["setting"] for q in rows] == TRIALS[n] and len(doc["cpu"]) == 1, "schedule")
        for q in rows:
            counts = q["counts"]
            check(
                counts.keys() == catalog.keys()
                and q["started"] <= q["finished"]
                and hex64(q["trace"])
                and 0 < q["driver_total"] <= q["total"],
                "run",
            )
            for tag, values in counts.items():
                check(
                    len(values) == len(catalog[tag]["offsets"])
                    and all(type(v) is int and 0 <= v <= q["driver_total"] for v in values),
                    "positions",
                )
            trials.append(
                dict(
                    event=n,
                    role=k,
                    cpu=doc["cpu"][0],
                    **{
                        f: q[f]
                        for f in ("setting", "started", "finished", "total", "driver_total", "trace")
                    },
                )
            )
        pairs = ((0, 1), (2, 3)) if n == 163111 else ((0, 1), (2, 1))
        for i, j in pairs:
            before, after = rows[i], rows[j]
            for effects, summary in assess(n, k, catalog, before, after):
                measures.extend(effects)
                totals.append(summary)
    return dict(trials=trials, candidates=measures, summary=totals)


if __name__ == "__main__":
    import argparse

    from records import ROOT
    from score import write

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory", type=Path, default=HERE / "positions")
    p.add_argument("--bridge", type=Path, default=CI)
    p.add_argument("--output", type=Path, default=ROOT / "replication/results")
    a = p.parse_args()
    result = report(a.directory, a.bridge)
    for k, table in result.items():
        write(a.output / ("position_" + k + ".csv"), table)
    print(
        len(result["trials"]), "instruction traces,", len(result["candidates"]), "candidate contrasts"
    )
