"""Replay the public-thread-only reader from byte-checked raw replies or their released projection."""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

from display_extract import comments
from records import DIMS, ROOT, X86, Reader, check, rows
from rust_reader import decode, key_name, report, summaries
from score import write

RUNS = (("gain", "verified"), ("amount", "verified"), ("union", "verified"), ("gain", "one-row"))
PROJECTION = ROOT / "context/thread_menu.csv"


def projection(path):
    data = collections.defaultdict(list)
    for r in rows(path):
        g = r.pop("window"), int(r.pop("event"))
        for k in ("member", "table", "comment", "primary", "secondary", "bytes"):
            r[k] = int(r[k]) if r[k] else None
        data[g].append(r)
    return data


def extract(e, cache):
    roster = [m.number for m in e.meta]
    base = e.row["base"]
    headers = summaries(base, roster, comments(cache, e.pr))
    full = dict(
        member=e.pr,
        version=e.row["version"],
        table=None,
        comment=None,
        status="whole",
        primary=None,
        secondary=None,
    )
    out = []
    for h in [full, *headers]:
        file = cache / "perf/instructions-u" / (base + "-" + h["version"] + ".mpack")
        binary = file.read_bytes()
        out.append({**h, "bytes": len(binary), "sha256": hashlib.sha256(binary).hexdigest()})
    return out


def project(e, data):
    return {
        key_name([e.cells[i][k] for k in DIMS]): (e.cells[i]["category"], v.a, v.hit())
        for i, v in data.items()
        if e.cells[i]["target"] == X86
    }


def evaluate(e, window, reader, menu, cache):
    base = e.row["base"]
    records = {e.pr: e.whole, **{m.number: d for m, d in zip(e.meta, e.data, strict=True)}}
    check(list(records) == [r["member"] for r in menu], "member order")
    by_member = {r["member"]: r for r in menu}
    for row in menu:
        ref = reader.variants[e.pr, row["member"]]
        check(
            ref["status"] == "ok"
            and ref["version"] == row["version"]
            and ref["sha256"] == row["sha256"]
            and row["bytes"] > 0,
            "comparison lineage",
        )
    whole = menu[0]
    listing = menu[1:]
    check(whole["status"] == "whole" and all(r["table"] for r in listing), "missing table")

    def get(member, version):
        h = by_member[member]
        check(version == h["version"], "unexpected end")
        if cache is not None:
            f = cache / "perf/instructions-u" / (base + "-" + version + ".mpack")
            raw = f.read_bytes()
            check(
                len(raw) == h["bytes"] and hashlib.sha256(raw).hexdigest() == h["sha256"], "raw drift"
            )
            return decode(raw, member, base, version, member == e.pr)
        return project(e, records[member])

    target = get(e.pr, whole["version"])
    complete = project(e, e.whole)
    check(target == complete, "target drift")
    # Ground truth is used solely for evaluation. Its keys never enter the policy.
    keys = {k for k, v in complete.items() if v[-1]}
    hits = []
    for h in listing:
        values = project(e, records[h["member"]])
        check(all(k in values and values[k][:2] == complete[k][:2] for k in keys), "support")
        hits.append({k for k in keys if values[k][-1]})
    union = set().union(*hits)
    gain = len(union) - max(map(len, hits))

    for goal, trust in RUNS:
        requests = []

        def query(n, version, requests=requests):
            check(n not in requests and n != e.pr, "duplicate lookup")
            requests.append(n)
            return get(n, version)

        reply = report(target, listing, query, goal, trust, len(listing))
        if e.pr == 165760 and trust == "verified" and goal in {"gain", "union"}:
            example = json.loads((ROOT / "context/reader_live" / (goal + ".json")).read_bytes())
            check(
                example["event"] == e.pr
                and example["base"] == base
                and example["merge"] == whole["version"],
                "wrong live example",
            )
            check(
                all(example[k] == v for k, v in reply.items()), "new public read differs from archive"
            )
            check(
                all(
                    {k: h[k] for k in a} == a
                    for h, a in zip(listing, example["headers"], strict=True)
                ),
                "different summaries",
            )
            calls = example["requests"]
            check(
                len(calls) == 3 + 1 + len(requests)
                and all(
                    x["payload"] is None
                    and x["url"].startswith("https://api.github.com/repos/rust-lang/rust/")
                    for x in calls[:3]
                ),
                "request count",
            )
            for call, member in zip(calls[3:], [e.pr, *requests], strict=True):
                check(
                    call["payload"]
                    == dict(start=base, end=by_member[member]["version"], stat="instructions:u")
                    and call["url"] == "https://perf.rust-lang.org/perf/get"
                    and re.fullmatch("[a-f0-9]{64}", call["sha256"])
                    and call["bytes"] == by_member[member]["bytes"],
                    "reply metadata",
                )
        result = reply["advice"]
        resolved = reply["problem"] is None and result["stop"]
        check(not resolved or requests == reply["visited"], "record of calls")
        if goal == "gain":
            right = result["additional_exists"] == (gain > 0)
        elif goal == "amount":
            right = result["additional_bounds"] == [gain, gain]
        else:
            right = set(result["matched_keys"]) == union
        yield dict(
            window=window,
            event=e.pr,
            goal=goal,
            trust=trust,
            members=len(listing),
            missing=sum(h["primary"] is None for h in listing),
            targets=len(keys),
            union=len(union),
            gain=gain,
            opened=len(requests),
            order=" ".join(map(str, requests)),
            whole_bytes=whole["bytes"],
            available_bytes=sum(r["bytes"] for r in listing),
            read_bytes=sum(by_member[n]["bytes"] for n in requests),
            low=result["additional_bounds"][0],
            high=result["additional_bounds"][1],
            resolved=int(resolved),
            correct=int(right) if resolved else None,
        )


def total(data):
    for window in ("main", "later"):
        for goal, trust in RUNS:
            values = [
                r for r in data if (r["window"], r["goal"], r["trust"]) == (window, goal, trust)
            ]
            fields = "members missing opened whole_bytes available_bytes read_bytes resolved".split()
            yield dict(
                window=window,
                goal=goal,
                trust=trust,
                panels=len(values),
                **{k: sum(r[k] for r in values) for k in fields},
                wrong=sum(r["correct"] == 0 for r in values),
            )


def run(caches):
    original = projection(PROJECTION) if not caches else {}
    export = []
    results = []
    for idx, (window, folder) in enumerate([("main", ROOT), ("later", ROOT / "later")]):
        cache = caches[idx] if caches else None
        reader = Reader(folder / "archive")
        for e in reader.cohort():
            if not e.flags() or len(e.flags()) != len(e.common(e.flags())):
                continue
            menu = extract(e, cache) if cache else original.pop((window, e.pr))
            export.extend(dict(window=window, event=e.pr, **r) for r in menu)
            results.extend(evaluate(e, window, reader, menu, cache))
    check(not original, "unexpected event")
    return export, results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path, nargs=2, metavar=("MAIN", "LATER"))
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    if args.capture and args.output.resolve() == (ROOT / "results").resolve():
        p.error("extract to separate directory")
    export, results = run(args.capture)
    if args.capture:
        write(args.output / "thread_menu.csv", export)
    write(args.output / "thread_panels.csv", results)
    summary = list(total(results))
    write(args.output / "thread_summary.csv", summary)
    for d in summary:
        print(
            d["window"],
            d["goal"],
            d["trust"],
            d["opened"],
            "/",
            d["members"],
            "details. Resolved",
            d["resolved"],
            "of",
            d["panels"],
            "incorrect",
            d["wrong"],
        )
