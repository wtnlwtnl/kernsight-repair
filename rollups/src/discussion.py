"""Public triage mentions of members left outside a prefix. See context/ANALYSIS.md."""

import argparse
from pathlib import Path

from bounds import union_masks
from policies import run
from records import ARCHIVE, ROOT, Reader, check, rows
from score import write


def audit(e, linked):
    keys = e.flags()
    hits, missing = e.bits(keys)
    if not keys or any(missing):
        return
    names = [m.number for m in e.meta]
    sections = [linked.get((e.pr, n), "") for n in names]
    tiers = [m.tier for m in e.meta]
    order = e.orders()["path"]
    union = union_masks(hits)
    best = max(x.bit_count() for x in hits)
    alternatives = {"best": [[i] for i, h in enumerate(hits) if h.bit_count() == best]}
    for policy in ["first", "one_more", "tier"]:
        stop = run(order, tiers, hits.__getitem__, len(keys), policy)
        alternatives[policy] = [order[: stop.cost]]
    for type_, conditions in [
        ("regression_mixed", {"regressions", "mixed"}),
        ("regression", {"regressions"}),
        ("improvement", {"improvements"}),
    ]:
        marked = [i for i, s in enumerate(sections) if s in conditions]
        for method, choices in alternatives.items():
            values = []
            extras = []
            missed = set()
            for selection in choices:
                seen = union_masks([hits[i] for i in selection])
                additions = [i for i in marked if i not in selection and (hits[i] & ~seen)]
                values.append(len(additions))
                missed.update(names[i] for i in additions)
                extras.append((union & ~seen).bit_count())
            check(min(extras) == max(extras), "inconsistent best coverage")
            yield dict(
                event=e.pr,
                method=method,
                group=type_,
                all_headings=sum(bool(s) for s in sections),
                in_group=len(marked),
                matched_in_group=sum(bool(hits[i]) for i in marked),
                choices=len(choices),
                extra=extras[0],
                min_mentioned=min(values),
                max_mentioned=max(values),
                possible_members=" ".join(map(str, sorted(missed))),
            )


def totals(data):
    for method in ("best", "first", "one_more", "tier"):
        for condition in ("regression_mixed", "regression", "improvement"):
            group = [x for x in data if x["method"] == method and x["group"] == condition]
            for subset, pred in [
                ("all", lambda x: True),
                ("without_case", lambda x: x["event"] != 165760),
                ("with_heading", lambda x: x["all_headings"] > 0),
                (
                    "with_heading_without_case",
                    lambda x: x["all_headings"] > 0 and x["event"] != 165760,
                ),
            ]:
                sel = [x for x in group if pred(x)]
                yield dict(
                    method=method,
                    group=condition,
                    subset=subset,
                    n=len(sel),
                    has_group=sum(x["in_group"] > 0 for x in sel),
                    headings=sum(x["in_group"] for x in sel),
                    match=sum(x["matched_in_group"] for x in sel),
                    gaps=sum(x["extra"] > 0 for x in sel),
                    gap_and_group=sum(x["extra"] > 0 and x["in_group"] > 0 for x in sel),
                    low=sum(x["min_mentioned"] > 0 for x in sel),
                    high=sum(x["max_mentioned"] > 0 for x in sel),
                    members_low=sum(x["min_mentioned"] for x in sel),
                    members_high=sum(x["max_mentioned"] for x in sel),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    p.add_argument("--headings", type=Path, default=ROOT / "context/weekly.csv")
    args = p.parse_args()
    source = Reader(args.archive)
    linked = {}
    for r in rows(args.headings):
        e, m = int(r["event"]), int(r["member"])
        check((e, m) not in linked and m in source.members[e], "unexpected or duplicate heading")
        linked[e, m] = r["group"]
    data = [x for e in source.cohort() for x in audit(e, linked)]
    write(args.output / "mentions.csv", data)
    write(args.output / "mention_summary.csv", list(totals(data)))
