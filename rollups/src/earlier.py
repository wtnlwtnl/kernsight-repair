"""Link before-merge review builds by Git head and replay promotions from prior evidence."""

from __future__ import annotations

import hashlib
import math
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

from bounds import union_masks
from records import PILOTS, ROOT, Obs, Reader, check, rows, service_flag
from score import write

HERE = ROOT / "tries"
OUT = ROOT / "results"
POLICIES = ("path", "availability", "overlap", "greedy")
BUDGETS = (1, 2, 3, 5)


def key(r):
    return int(r["event"]), int(r["member"])


def selected(probes, reports, reader):
    by = {}
    count = Counter()
    eligible = defaultdict(list)
    seen = set()
    for row in reports:
        k = key(row)
        n, _ = k
        probe = probes[k]
        count[k] += 1
        check(row["created"] < reader.events[n]["merged"], "not a review report")
        uid = k, row["prior_base"], row["prior_version"]
        if uid in seen:
            verdict = "duplicate"
        elif not row["first"] and row["reason"] == "absent":
            verdict = "absent"
        elif not probe["version"]:
            verdict = "missing_probe_commit"
        elif not row["head"] or not probe["head"]:
            verdict = "not_two_parents"
        elif row["first"] != row["prior_base"]:
            verdict = "reference_disagrees"
        elif row["head"] != probe["head"]:
            verdict = "other_revision"
        elif row["first"] == probe["reference"]:
            verdict = "same_parent"
        elif any(not row[col] or row[col] != probe[col] for col in ("files", "added", "deleted")):
            verdict = "diffstat"
        else:
            verdict = "eligible"
            eligible[k].append(row)
        check(verdict == row["reason"], "prior version decision")
        seen.add(uid)
        if int(row["selected"]):
            check(k not in by and verdict == "eligible", "prior selection")
            by[k] = row
    check(all(count[k] == int(r["reports"]) for k, r in probes.items()), "report inventory")
    check(set(by) == set(eligible), "missing prior build")
    for k, items in eligible.items():
        check(by[k] == max(items, key=lambda r: (r["created"], int(r["comment"]))), "report order")
    return by


def archive(reader, folder=HERE):
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ")
        check(
            Path(name).name == name and hashlib.sha256((folder / name).read_bytes()).hexdigest() == h,
            "prior archive",
        )
    table = list(rows(folder / "members.csv"))
    probes = {key(r): r for r in table}
    check(len(probes) == len(table), "duplicated member")
    for (n, m), r in probes.items():
        member = reader.members[n][m]
        check(
            r["reference"] == reader.events[n]["base"]
            and r["version"] == member["version"]
            and all(r[col] == member["actual_" + col] for col in ("files", "added", "deleted")),
            "merge probe metadata",
        )
    chosen = selected(probes, rows(folder / "reports.csv"), reader)
    meta = {}
    data = defaultdict(dict)
    for r in rows(folder / "sources.csv"):
        k = key(r)
        src = chosen[k]
        check(
            k not in meta
            and r["comment"] == src["comment"]
            and r["reference"] == src["prior_base"]
            and r["version"] == src["prior_version"],
            "prior source mismatch",
        )
        if r["status"] == "ok":
            check(
                int(r["service_pr"]) == k[1]
                and r["kind"] == "try"
                and int(r["contiguous"]) == 1
                and datetime.fromisoformat(r["date"])
                < datetime.fromisoformat(reader.events[k[0]]["merged"]),
                "invalid prior comparison",
            )
        meta[k] = {**r, "overall": src["overall"]}
    check(set(meta) == set(chosen), "prior comparison lost")
    for row in rows(folder / "measurements.csv"):
        k = key(row)
        cell = int(row["cell"])
        p, q = int(row["base"]), int(row["value"])
        t = float(row["barrier"])
        check(
            meta[k]["status"] == "ok"
            and cell not in data[k]
            and min(p, q) > 0
            and t >= 0
            and math.isfinite(t)
            and int(row["relevant"]) == service_flag(p, q, t),
            "prior flag or cell",
        )
        data[k][cell] = Obs(p, q, bool(int(row["relevant"])), t)
    check(all(int(v["observed"]) == len(data[k]) for k, v in meta.items()), "missing prior key")
    return probes, meta, data


def extra(keys, hit, tied):
    """Keys are the flags supported by earlier AND later data for any member."""
    return int(bool(keys & ~hit[tied[0]])), int(all(keys & ~hit[i] for i in tied))


def cross(e, keys, hits, meta, data):
    top = max(h.bit_count() for h in hits)
    ties = [i for i, h in enumerate(hits) if h.bit_count() == top]
    u = union_masks(hits).bit_count()
    before = []
    available = []
    matches = []
    n = e.pr
    q = 0
    for i, m in enumerate(e.meta):
        k = n, m.number
        if k in meta:
            check(int(meta[k]["flags"]) == len(keys), "prior denominator")
            q += 1
        observed = had = 0
        check(set(data[k]) <= set(keys), "prior support changed")
        for j, keyid in enumerate(keys):
            if keyid not in data[k]:
                continue
            old = data[k][keyid]
            new = e.observed(i, keyid)
            observed |= 1 << j
            if old.hit():
                had |= 1 << j
            matches.append(
                dict(
                    event=n,
                    member=m.number,
                    cell=keyid,
                    earlier=int(old.hit()),
                    later=int(new.hit()),
                    early_rise=int(old.b > old.a),
                    earlier_bp=old.shift * 10000,
                    later_bp=new.shift * 10000,
                    adds=int(new.hit() and not (hits[ties[0]] >> j) & 1),
                    both=int(old.hit() and new.hit()),
                    both10=int(old.hit(10) and new.hit(10)),
                    both20=int(old.hit(20) and new.hit(20)),
                    both50=int(old.hit(50) and new.hit(50)),
                )
            )
        available.append(observed)
        before.append(had)
    confirmed = union_masks(v & h for v, h in zip(before, hits, strict=True))
    comparable = union_masks(v & h for v, h in zip(available, hits, strict=True))
    opportunity, all_opp = extra(comparable, hits, ties)
    result, all_result = extra(confirmed, hits, ties)
    row = dict(
        event=n,
        members=len(hits),
        d=len(keys),
        gain=u - top,
        tied=len(ties),
        winner=e.meta[ties[0]].number,
        selected=q,
        probes=sum(bool(h) for h in available),
        prior_flags=sum(bool(h) for h in before),
        pairs=len(matches),
        missing=q * len(keys) - len(matches),
        earlier=sum(m["earlier"] for m in matches),
        later=sum(m["later"] for m in matches),
        both=sum(m["both"] for m in matches),
        aligned_rise=sum(m["later"] * m["early_rise"] for m in matches),
        additional=sum(m["adds"] for m in matches),
        additional_both=sum(m["adds"] * m["both"] for m in matches),
        extra_available=opportunity,
        extra_confirmed=result,
        all_ties_available=all_opp,
        all_ties_confirmed=all_result,
        extra_keys=(confirmed & ~hits[ties[0]]).bit_count(),
    )
    check(
        result <= opportunity <= int(top < u) and all_result <= result and all_opp <= opportunity,
        "unsupported prior coverage",
    )
    return row, matches, before, available


def prioritize(path, available, before, lookup, policy):
    """Yield a growing prefix. Nothing about the next response is read before selection."""
    check(policy in POLICIES, "unknown rule")
    remaining = list(path)
    found = 0
    while remaining:

        def rank(i, already=found):
            if policy == "path":
                return 0
            if policy == "availability":
                return int(bool(available[i]))
            if policy == "overlap":
                return before[i].bit_count()
            return (before[i] & ~already).bit_count()

        selected = max(remaining, key=rank)
        remaining.remove(selected)
        found |= lookup(selected)
        yield selected, found.bit_count()


def replay(e, keys, hits, before, available):
    path = e.orders()["path"]
    u = union_masks(hits).bit_count()
    for policy in POLICIES:
        steps = list(prioritize(path, available, before, hits.__getitem__, policy))
        first = next((i for i, (_, v) in enumerate(steps, 1) if v), len(steps))
        for rule, q in [
            ("first", first),
            *((str(k), min(k, len(steps))) for k in BUDGETS),
            ("all", len(steps)),
        ]:
            matched = steps[q - 1][1]
            yield dict(
                event=e.pr,
                order=policy,
                rule=rule,
                queries=q,
                matched=matched,
                d=len(keys),
                attainable=u,
                missed=int(matched < u),
                prefix=" ".join(str(e.meta[i].number) for i, _ in steps[:q]),
            )


def scores(panels, records):
    by = {(r["event"], r["order"], r["rule"]): r for r in records}
    scopes = {
        "all": {r["event"] for r in panels},
        "available": {r["event"] for r in panels if r["probes"]},
    }
    for label, group in list(scopes.items()):
        scopes[label + "_without_examples"] = group - PILOTS - {165760}
    for label, group in scopes.items():
        if not group:
            continue
        for rule in ("first", *map(str, BUDGETS), "all"):
            for policy in POLICIES:
                values = [by[i, policy, rule] for i in sorted(group)]
                line = dict(
                    scope=label,
                    order=policy,
                    rule=rule,
                    n=len(values),
                    cost=mean(u["queries"] for u in values),
                    coverage=mean(u["matched"] / u["d"] for u in values),
                    missed=sum(u["missed"] for u in values),
                )
                for base in ("path", "availability"):
                    delta = [u["matched"] - by[u["event"], base, rule]["matched"] for u in values]
                    line.update(
                        {
                            base + "_wins": sum(x > 0 for x in delta),
                            base + "_ties": sum(x == 0 for x in delta),
                            base + "_losses": sum(x < 0 for x in delta),
                            base + "_delta": mean(
                                x / u["d"] for x, u in zip(delta, values, strict=True)
                            ),
                        }
                    )
                yield line


def analyze():
    reader = Reader()
    probes, meta, data = archive(reader)
    panels, pairs, records = [], [], []
    seen = set()
    for e in reader.cohort():
        keys = e.flags()
        if not keys or len(e.common(keys)) != len(keys):
            continue
        seen.update((e.pr, m.number) for m in e.meta)
        hits, _ = e.bits(keys)
        row, matches, before, available = cross(e, keys, hits, meta, data)
        pairs.extend(matches)
        panels.append(row)
        records.extend(replay(e, keys, hits, before, available))
    check(seen <= set(probes), "prior coverage universe")
    return dict(
        prior_panels=panels,
        prior_pairs=pairs,
        prior_replay=records,
        prior_summary=list(scores(panels, records)),
    )


if __name__ == "__main__":
    values = analyze()
    for name, v in values.items():
        write(OUT / (name + ".csv"), v)
    print(
        "sum",
        {
            k: sum(r[k] for r in values["prior_panels"])
            for k in (
                "pairs",
                "earlier",
                "later",
                "both",
                "aligned_rise",
                "additional",
                "additional_both",
                "extra_available",
                "extra_confirmed",
                "all_ties_available",
                "all_ties_confirmed",
            )
        },
    )
    for r in values["prior_summary"]:
        if r["scope"] == "all" and r["rule"] in ("first", "1", "3"):
            print(
                r["order"],
                r["rule"],
                r["n"],
                round(r["cost"], 3),
                round(r["coverage"], 4),
                r["path_wins"],
                r["path_ties"],
                r["path_losses"],
            )
