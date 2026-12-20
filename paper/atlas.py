"""Embed three recorded conditional rollbacks in an offline, bilingual explanation."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from kernsight import deadlines, jobs, minimal, monitor, pilot

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXAMPLES = (4, 147, 446)


def collect():
    manifest = json.loads((ROOT / "manifests/functions.json").read_text())
    with gzip.open(ROOT / "results/deadlines/discovery.json.gz", "rt") as f:
        scores = {v["index"]: v for v in json.load(f) if v["index"] in EXAMPLES}
    with gzip.open(ROOT / "results/mixed/mixed.jsonl.gz", "rt") as f:
        raw = {v["spec"]["index"]: v for v in map(json.loads, f) if v["spec"]["index"] in EXAMPLES}
    return [instance(raw[i], scores[i], manifest) for i in EXAMPLES]


def rows(data):
    return [
        pilot.Block(
            token, tuple(order), dict(enumerate(map(tuple, elapsed))), dict(enumerate(good))
        )
        for token, order, elapsed, good in data
    ]


def instance(doc, record, manifest):
    spec = doc["spec"]
    trace = [jobs.Observation(tuple(x), tuple(spec["counts"])) for x in doc["trace"]]
    chart = monitor.Stream.from_records(trace)
    t = chart.first("combined", "contract", 1)
    assert t >= spec["change"] and record["group"] == "standard"
    rank = chart.rank(t)
    limits = tuple(1.5 * chart.expected[t])
    first, _, last, held = map(rows, doc["trials"])
    choice = deadlines.plan(first[:3], minimal.Target(limits, rank[:2]), rank)
    assert choice.design.n == 13 and choice.rule.default == record["mask"]
    assert [list(x) for x in choice.rule.cases] == record["cases"]
    boundary = {}
    timings = {}
    for part, data, k in (("confirm", first[-3:] + last, 10), ("held", held, 11)):
        panel = deadlines.Panel(choice, data, dict.fromkeys(choice.arms, True))
        assert panel.level(k) == record["level" if part == "confirm" else "held_level"]
        assert all(panel.good.values())
        timings[part] = [
            {"id": str(r.token), "elapsed": {str(a): r.elapsed[a] for a in choice.arms}}
            for r in data
        ]
        assert max(sum(q) for r in data for q in r.elapsed.values()) * 40000 < 2**53
        boundary[part] = []
        for mask in range(8):
            a = choice.rule.lookup(mask)

            def ok(r, a=a, m=mask, p=panel, k=k):
                return p.hits(a, m, r) >= k and all(
                    p.misses(b, m, r) >= k for b in pilot.subsets(a) if b != a
                )

            low, high = -1, 2001
            while high - low > 1:
                mid = (high + low) // 2
                if ok(mid):
                    low = mid
                else:
                    high = mid
            boundary[part].append(low)
        assert min(boundary[part]) == panel.level(k) - 1
    b2 = [float(x) * 2 for x in chart.expected[t]]
    assert all(x.is_integer() for x in b2)
    assert sum(b2) * 20000 < 2**53
    return {
        "index": spec["index"],
        "switch": spec["change"] + 1,
        "alarm": t + 1,
        "rank": ["ABC"[i] for i in rank],
        "tasks": [manifest[k]["api"] for k in spec["keys"]],
        "base2": list(map(int, b2)),
        "votes": timings,
        "ends": boundary,
        "map": [choice.rule.lookup(m) for m in range(8)],
        "radius": record["level"] - 1,
    }


def render():
    data = json.dumps(collect(), separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    template = (HERE / "deadlines.template.html").read_text(encoding="utf8")
    if template.count("/*EMBED*/") != 1:
        raise ValueError("Missing template marker")
    return template.replace("/*EMBED*/", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    path = HERE / "deadlines.html"
    page = render()
    if args.verify:
        if path.read_text(encoding="utf8") != page:
            raise ValueError("Page differs from archived evidence")
        print("Verified both vote tables at all assignments for three releases")
    else:
        path.write_text(page, encoding="utf8")


if __name__ == "__main__":
    main()
