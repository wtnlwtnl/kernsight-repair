"""One week beyond the original cohort. Apply frozen rules and report all decisions."""

from __future__ import annotations

from statistics import mean

from bounds import gain_bounds, union_masks
from earlier import archive
from partial import contrast
from promotion import features, rankings
from records import ROOT, Reader, check, rows
from score import write

BASE = ROOT / "later"
OTHERS = ("path", "availability", "aggregate", "any")


def member_decisions(e, keys, meta, prior):
    stats = []
    for member in e.meta:
        k = (e.pr, member.number)
        old = prior[k]
        check(set(old) <= set(keys), "unexpected earlier observation")
        if k in meta:
            check(len(keys) == int(meta[k]["flags"]), "review denominator")
        stats.append(features(old, meta.get(k, {}).get("overall", "")))
    return stats, rankings(e.orders()["path"], stats)


def first_hit(order, hits, union):
    selected = next((hits[j] for j in order if hits[j]), 0)
    return int(selected != union)


def pairs(e, keys, stats, orders, hits, unknown):
    a = orders["overlap"][0]
    for label in OTHERS:
        b = orders[label][0]
        lo, hi = contrast(hits, unknown, [a], [b])
        # The extremes for two *different* singletons can be realized
        # independently. Two identical choices share all missing entries.
        minimum = hits[a].bit_count() - (hits[b] | unknown[b]).bit_count()
        maximum = (hits[a] | unknown[a]).bit_count() - hits[b].bit_count()
        check((lo, hi) == ((minimum, maximum) if a != b else (0, 0)), "singleton bounds")
        yield dict(
            event=e.pr,
            d=len(keys),
            reference=label,
            left=e.meta[a].number,
            right=e.meta[b].number,
            prior_left=stats[a]["overlap"],
            prior_right=stats[b]["overlap"],
            matched_left=hits[a].bit_count(),
            matched_right=hits[b].bit_count(),
            unknown_left=unknown[a].bit_count(),
            unknown_right=unknown[b].bit_count(),
            changed=int(a != b),
            delta_min=lo,
            delta_max=hi,
        )


def follow(reader, probes, meta, prior):
    panels, decisions = [], []
    used = set()
    for e in reader.cohort():
        keys = sorted(e.flags())
        row = dict(
            event=e.pr,
            merged=e.row["merged"],
            members=len(e.meta),
            d=len(keys),
            complete=0,
            union=None,
            best=None,
            extra_fraction=None,
            gain_min=None,
            gain_max=None,
            measured_in_review=None,
            missed_path=None,
            missed_overlap=None,
        )
        check("2026-12-14" <= e.row["merged"][:10] <= "2026-12-20", "time frame")
        if keys:
            used.update((e.pr, m.number) for m in e.meta)
            hits, unknown = e.bits(keys)
            limits = gain_bounds(hits, unknown)
            stats, orders = member_decisions(e, keys, meta, prior)
            decisions.extend(pairs(e, keys, stats, orders, hits, unknown))
            row.update(
                gain_min=limits.gain_low,
                gain_max=limits.gain_high,
                measured_in_review=sum(x["availability"] for x in stats),
            )
            if not any(unknown):
                u = union_masks(hits)
                best = max(x.bit_count() for x in hits)
                delta = u.bit_count() - best
                check(delta == limits.gain_low == limits.gain_high, "gain on complete data")
                row.update(
                    complete=1,
                    union=u.bit_count(),
                    best=best,
                    extra_fraction=delta / len(keys),
                    missed_path=first_hit(orders["path"], hits, u),
                    missed_overlap=first_hit(orders["overlap"], hits, u),
                )
        panels.append(row)
    check(used == set(probes), "incomplete review inventory")
    return panels, decisions


def describe(decisions):
    for label in OTHERS:
        items = [r for r in decisions if r["reference"] == label]
        yield dict(
            reference=label,
            n=len(items),
            changed=sum(r["changed"] for r in items),
            unresolved=sum(r["delta_min"] != r["delta_max"] for r in items),
            gains_forced=sum(r["delta_min"] > 0 for r in items),
            losses_forced=sum(r["delta_max"] < 0 for r in items),
            fraction_low=mean(r["delta_min"] / r["d"] for r in items),
            fraction_high=mean(r["delta_max"] / r["d"] for r in items),
        )


def main():
    reader = Reader(BASE / "archive")
    events = {int(r["event"]) for r in rows(ROOT / "archive/events.csv")}
    members = {int(r["member"]) for r in rows(ROOT / "archive/members.csv")}
    new_members = {m for group in reader.members.values() for m in group}
    print(
        "overlapping event/member IDs",
        sorted(events & set(reader.events)),
        sorted(members & new_members),
    )
    check(events.isdisjoint(reader.events), "duplicate rollup")
    panels, decisions = follow(reader, *archive(reader, BASE / "tries"))
    full = [r for r in panels if r["complete"]]
    print(
        len(panels),
        "rollups,",
        len(decisions) // len(OTHERS),
        "flagged,",
        len(full),
        "complete,",
        sum(r["gain_min"] > 0 for r in full),
        "positive",
    )
    write(BASE / "results/panels.csv", panels)
    write(BASE / "results/decisions.csv", decisions)
    write(BASE / "results/contrasts.csv", list(describe(decisions)))


if __name__ == "__main__":
    main()
