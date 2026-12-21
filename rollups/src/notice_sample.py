"""Reconstruct the additional sample of unannounced revisions from released metadata."""

from __future__ import annotations

import hashlib
from collections import defaultdict

from records import ARCHIVE, ROOT, check, rows

AUDIT = ROOT / "context" / "notice_audit.csv"


def sample():
    cohort = {
        int(r["event"])
        for r in rows(ROOT / "results" / "cohort.csv")
        if int(r["d"]) > 0 and not int(r["complete"])
    }
    parents = {int(r["event"]): r["base"] for r in rows(ARCHIVE / "events.csv")}
    choices = defaultdict(list)
    for r in rows(ARCHIVE / "members.csv"):
        n = int(r["event"])
        if n not in cohort or not r["version"] or r["notice_id"] or int(r["triage_slot"]):
            continue
        check(int(r["verified_parent_and_title"]), "unverified unrolled commit")
        key = "|".join(("ksr-availability-1", str(n), r["member"], r["version"]))
        score = hashlib.sha256(key.encode()).hexdigest()
        choices[n].append((score, int(r["member"]), r["version"]))
    check(
        len(cohort) == 104 and len(choices) == 101 and sum(map(len, choices.values())) == 912,
        "sample frame",
    )
    for event in sorted(choices):
        score, member, version = min(choices[event])
        yield dict(
            event=event,
            member=member,
            base=parents[event],
            version=version,
            pool=len(choices[event]),
            score=score,
        )


def selections():
    anchor = next(
        r for r in rows(ARCHIVE / "comparisons.csv") if r["kind"] == "member" and r["status"] == "ok"
    )
    ref = dict(
        event=int(anchor["event"]),
        member=int(anchor["variant"]),
        base=anchor["base"],
        version=anchor["version"],
        pool=0,
        score="",
    )
    yield dict(kind="start", **ref)
    for selected in sample():
        yield dict(kind="lookup", **selected)
    yield dict(kind="end", **ref)


def verify(path=AUDIT):
    actual = list(rows(path))
    for chosen, record in zip(selections(), actual, strict=True):
        check(all(record[k] == str(v) for k, v in chosen.items()), "different selection")
        check(len(record["sha256"]) == 64, "digest")
        status = record["status"]
        if chosen["kind"] != "lookup":
            check(status == "present", "positive control")
        if status == "absent":
            check(
                record["code"] == "500"
                and record["version"] in record["message"]
                and record["message"].startswith("could not find end commit for bound"),
                "unrecognized service error",
            )
        if status == "present":
            check(record["code"] == "200" and int(record["cells"]) > 0, "invalid result")
    return actual


if __name__ == "__main__":
    from collections import Counter

    print(Counter(r["status"] for r in verify() if r["kind"] == "lookup"))
