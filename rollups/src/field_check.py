"""Recheck a fresh public-reader decision from a redacted record, with no network access."""

from __future__ import annotations

import json
import re

from bounds import gain_bounds
from records import ROOT, check
from rust_reader import report
from score import write

SHA = re.compile("[0-9a-f]{64}")
PROJECTION = ROOT / "context/reader_live/day.json"


def audit(event):
    """Replay each chosen query, then forget all summary bounds and use observed cells."""
    data, rows, targets = event["read"], event["audit"], event["targets"]
    order = [(h["member"], h["version"]) for h in data["headers"]]
    check(len(order) == event["size"] == len(set(order)), "changed roster")
    check(order == [(r["member"], r["version"]) for r in rows], "audit has different versions")
    check(data["event"] == event["event"], "wrong event")
    whole = {k: (*v, True) for k, v in targets.items()}
    lookup = dict(zip(order, rows, strict=True))

    def load(member, sha):
        row = lookup[member, sha]
        return {k: (*v, k in row["matches"]) for k, v in targets.items() if k not in row["unknown"]}

    replay = report(whole, data["headers"], load, "gain", "verified", event["size"])
    check(replay == {k: data[k] for k in replay}, "recorded state differs from replay")
    check(replay["advice"]["stop"], "missing decision")
    visited = replay["visited"]
    actual = [
        (call["phase"], call["payload"]["end"])
        for call in event["requests"]
        if call["payload"] is not None
    ]
    expected = [("decision", data["merge"])]
    expected.extend(("decision", dict(order)[n]) for n in visited)
    expected.extend(("audit", sha) for n, sha in order if n not in visited)
    check(actual == expected, "noncausal request order")

    # Unknown measurements are unconstrained, even in the presence of a displayed zero.
    bit = {k: 1 << i for i, k in enumerate(targets)}
    known, missing = [], []
    for row in rows:
        hits, gaps = row["matches"], row["unknown"]
        check(len(set(hits + gaps)) == len(hits + gaps), "duplicate or contradictory observation")
        known.append(sum(bit[k] for k in hits))
        missing.append(sum(bit[k] for k in gaps))
    b = gain_bounds(known, missing)
    decision = replay["advice"]["additional_exists"]
    verified = (decision and b.gain_low > 0) or (not decision and b.gain_high == 0)
    compatible = b.gain_high > 0 if decision else b.gain_low == 0
    return dict(
        targets=len(targets),
        details=len(visited),
        additional=int(decision),
        missing_rows=sum(bool(u) for u in missing),
        missing_cells=sum(u.bit_count() for u in missing),
        low=b.gain_low,
        high=b.gain_high,
        check="forced" if verified else ("unresolved" if compatible else "contradiction"),
    )


def score(doc):
    day = doc["day"]
    frame = doc["searches"]
    check(
        day == "2026-12-21" and [s["term"] for s in frame] == ["rollup", '"pull requests"'],
        "searches",
    )
    ids = [r["event"] for r in doc["events"]]
    check(len(ids) == len(set(ids)), "duplicated event")
    for s in frame:
        check(s["ids"] == sorted(ids), "title searches differ from the recorded frame")
        check(s["fetched"][:10] > day and SHA.fullmatch(s["sha256"]), "search provenance")
    return verify_events(doc, "2026-12-22T00:00:00Z")


def title_changes(doc, later):
    """Report additions and losses, leaving the initial decision frame intact."""
    check(doc["day"] == later["day"] == "2026-12-21", "search day")
    out = []
    for base, repeat in zip(doc["searches"], later["searches"], strict=True):
        check(base["term"] == repeat["term"] and SHA.fullmatch(repeat["sha256"]), "search identity")
        check(
            repeat["fetched"] >= "2026-12-22T06:00:00Z" > base["fetched"],
            "index lag timing",
        )
        ids, rollups = repeat["ids"], repeat["rollups"]
        check(
            ids == sorted(set(ids)) and rollups == sorted(set(rollups)) and set(rollups) <= set(ids),
            "repeat title filter",
        )
        out.append(
            dict(
                term=base["term"],
                new=sorted(set(rollups) - set(base["ids"])),
                lost=sorted(set(base["ids"]) - set(rollups)),
            )
        )
    return out


def verify_events(doc, cutoff):
    out = []
    for r in doc["events"]:
        calls = r["requests"]
        phases = [c["phase"] for c in calls]
        check(
            phases == ["decision"] * phases.count("decision") + ["audit"] * phases.count("audit"),
            "order",
        )
        check(calls and r["merged"][:10] == doc["day"], "outside operational check")
        for c in calls:
            check(c["fetched"] >= cutoff, "reply before cutoff")
            if "error" not in c:
                check(c["bytes"] > 0 and SHA.fullmatch(c["sha256"]), "reply provenance")
            if c["payload"] is not None:
                check(
                    c["url"] == "https://perf.rust-lang.org/perf/get"
                    and c["payload"]["stat"] == "instructions:u",
                    "unexpected measurement",
                )
            else:
                check(
                    c["url"].startswith("https://api.github.com/repos/rust-lang/rust/"),
                    "unexpected thread",
                )
        row = dict(
            event=r["event"],
            size=r["size"],
            status=r["status"],
            decision_calls=phases.count("decision"),
            audit_calls=phases.count("audit"),
            failed=sum("error" in c for c in calls),
            targets=None,
            details=None,
            additional=None,
            missing_rows=None,
            missing_cells=None,
            low=None,
            high=None,
            check="no decision",
        )
        if r["status"] == "decided":
            row.update(audit(r))
        else:
            check("audit" not in r and not row["audit_calls"], "validation on undecided case")
        out.append(row)
    return out


if __name__ == "__main__":
    doc = json.loads(PROJECTION.read_bytes())
    result = score(doc)
    print(
        "Second title search",
        title_changes(doc, json.loads(PROJECTION.with_name("index.json").read_bytes())),
    )
    write(ROOT / "results/field_day.csv", result)
    for row in result:
        print(row["event"], row["status"], row["check"])
