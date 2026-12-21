"""Separate rollup-wide requests from retrospective attention after counts are visible."""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

from bounds import union_masks
from display_extract import CATEGORIES, LIMIT
from policies import BUDGETS, run
from records import ROOT, X86, Reader, check, rows
from score import write


def histories(reader, window, directory):
    actions = defaultdict(list)
    for a in rows(directory / "commands.csv"):
        if a["window"] != window:
            continue
        n = int(a["event"])
        check(n in reader.events and a["command"] in {"triage", "all", "build"}, "unknown command")
        check(
            a["created"] < LIMIT
            and a["updated"] >= a["created"]
            and re.fullmatch(r"[a-f0-9]{64}", a["body_digest"]),
            "command record",
        )
        actions[n].append(a)
    for n, e in reader.events.items():
        posts = actions[n]
        keys = [(p["created"], int(p["comment"]), int(p["line_index"])) for p in posts]
        check(
            keys == sorted(set(keys)) and len({p["comment"] for p in posts}) == int(e["commands"]),
            "command coverage",
        )
    return actions


def summaries(reader, window, directory):
    table = defaultdict(dict)
    for r in rows(directory / "display.csv"):
        if r["window"] != window:
            continue
        n, m = int(r["event"]), int(r["member"])
        expected = reader.members[n][m]
        check(
            m not in table[n]
            and r["version"] == expected["version"]
            and r["base"] == reader.events[n]["base"],
            "foreign version",
        )
        check(r["status"] in {"none", "counts", "unparsed", "pending", "absent"}, "summary status")
        if r["status"] != "absent":
            check(
                r["site"] in {"thread", "member"}
                and r["created"] < LIMIT
                and r["comment"].isdigit()
                and re.fullmatch("[0-9a-f]{64}", r["section_digest"]),
                "source",
            )
        if r["site"] == "thread":
            check(r["updated"] >= r["created"], "update")
        if r["status"] in {"none", "counts"}:
            header = tuple(int(r[k]) for k in CATEGORIES)
            check(min(header) >= 0 and (r["status"] != "none" or max(header) == 0), "bad counts")
        else:
            check(not r["primary"] and not r["secondary"], "absent entries have no counts")
            header = None
        table[n][m] = (header, r)
    return table


def actual(e, hits, primary, records):
    for j, m in enumerate(e.meta):
        counts, r = records[m.number]
        full = tuple(
            sum(
                v.hit() and e.cells[k]["category"] == c and e.cells[k]["target"] == X86
                for k, v in e.data[j].items()
            )
            for c in CATEGORIES
        )
        matched = ((hits[j] & primary).bit_count(), (hits[j] & ~primary).bit_count())
        present = counts is not None
        yield dict(
            window=r["window"],
            event=e.pr,
            member=m.number,
            site=r["site"],
            status=r["status"],
            shown=sum(counts) if present else None,
            primary=full[0],
            secondary=full[1],
            hit_primary=matched[0],
            hit_secondary=matched[1],
            different=int(counts != full) if present else None,
            undershoot=int(any(a < b for a, b in zip(counts, matched, strict=True)))
            if present
            else None,
            hidden=int(sum(counts) == 0 and sum(matched) > 0) if present else None,
            late_edit=int(r["updated"] >= LIMIT) if r["updated"] else None,
        )


def ranked(path, headers):
    return sorted(path, key=lambda i: -sum(headers[i]) if headers[i] is not None else 1)


def demand_order(path, headers, primary, width, lookup):
    """Use only initial header counts and already inspected exact intersections."""
    check(
        0 <= primary < (1 << width)
        and len(path) == len(headers)
        and set(path) == set(range(len(path))),
        "order",
    )
    todo = list(path)
    remaining = (1 << width) - 1
    opened = []
    while todo and remaining:
        need = ((remaining & primary).bit_count(), (remaining & ~primary).bit_count())

        def score(i, need=need):
            counts = headers[i]
            return (
                sum(need)
                if counts is None
                else sum(min(a, b) for a, b in zip(counts, need, strict=True))
            )

        j = max(todo, key=score)
        if score(j) == 0:
            break
        todo.remove(j)
        hit = lookup(j)
        check(0 <= hit < 1 << width, "unknown key")
        remaining &= ~hit
        opened.append(j)
    return opened


def attention(e, keys, hits, primary, headers, window):
    size = len(keys)
    union = union_masks(hits).bit_count()
    orders = e.orders()
    path = orders["path"]
    count_order = ranked(path, headers)
    tiers = [m.tier for m in e.meta]

    def outcome(name, rule, opened):
        got = union_masks([hits[i] for i in opened]).bit_count()
        return dict(
            window=window,
            event=e.pr,
            method=name,
            rule=rule,
            members=len(headers),
            flags=size,
            attainable=union,
            opened=len(opened),
            matched=got,
            coverage=got / size,
            loss=(union - got) / size,
            missed=int(got < union),
            first=e.meta[opened[0]].number if opened else None,
            order=" ".join(str(e.meta[i].number) for i in opened),
        )

    for name, order in (("roster", orders["roster"]), ("path", path), ("reported", count_order)):
        for n in BUDGETS:
            yield outcome(name, f"top_{n}", order[:n])
        stop = run(order, tiers, hits.__getitem__, size, "first")
        yield outcome(name, "first", order[: stop.cost])
    nonzero = [j for j in count_order if headers[j] is None or sum(headers[j]) > 0]
    yield outcome("reported", "positive_or_missing", nonzero)
    demand = demand_order(path, headers, primary, size, hits.__getitem__)
    yield outcome("demand", "top_1", demand[:1])
    yield outcome("demand", "until_zero", demand)
    yield outcome("roster", "all", orders["roster"])


def inspect(reader, window, folder):
    table = summaries(reader, window, folder)
    actions = histories(reader, window, folder)
    inventory, detail, replay = [], [], []
    visited = set()
    for e in reader.cohort():
        flags = e.flags()
        complete = bool(flags) and len(e.common(flags)) == len(flags)
        has_gain = None
        if complete:
            visited.add(e.pr)
            displays = table[e.pr]
            check(list(displays) == [m.number for m in e.meta], "complete displayed panels")
            hits, _ = e.bits(flags)
            has_gain = int(union_masks(hits).bit_count() > max(v.bit_count() for v in hits))
            primary = sum(1 << i for i, k in enumerate(flags) if e.cells[k]["category"] == "primary")
            detail.extend(actual(e, hits, primary, displays))
            replay.extend(
                attention(e, flags, hits, primary, [t[0] for t in displays.values()], window)
            )
        posts = actions[e.pr]
        first = posts[0] if posts else None
        inv = dict(
            window=window,
            event=e.pr,
            flagged=int(bool(flags)),
            complete=int(complete),
            gain=has_gain,
            requests=len(posts),
            first=first["command"] if first else "absent",
            after=int(first["created"] > e.row["created"]) if first and e.row["created"] else None,
            modified=int(any(p["created"] != p["updated"] for p in posts)),
            all_requested=int(any(p["command"] == "all" for p in posts)),
        )
        inventory.append(inv)
    check(visited == set(table), "extra displays")
    return inventory, detail, replay


def workflows(inventory):
    for window in ("main", "later"):
        group = [r for r in inventory if r["window"] == window]
        flags = [r for r in group if r["flagged"]]
        complete = [r for r in flags if r["complete"]]
        for scope, events in [
            ("all", group),
            ("flagged", flags),
            ("complete", complete),
            ("incomplete", [r for r in flags if not r["complete"]]),
            ("gain", [r for r in complete if r["gain"]]),
        ]:
            yield dict(
                window=window,
                scope=scope,
                events=len(events),
                any_command=sum(r["requests"] > 0 for r in events),
                all_requested=sum(r["all_requested"] for r in events),
                first_all=sum(r["first"] == "all" for r in events),
                first_later=sum(r["after"] == 1 for r in events),
                first_earlier_or_equal=sum(r["after"] == 0 for r in events),
                edited=sum(r["modified"] for r in events),
            )


def summarize(replay):
    pools = defaultdict(list)
    for r in replay:
        pools[r["window"], r["method"], r["rule"]].append(r)
    for (window, method, rule), group in pools.items():
        opened = sum(r["opened"] for r in group)
        members = sum(r["members"] for r in group)
        yield dict(
            window=window,
            method=method,
            rule=rule,
            events=len(group),
            members=members,
            opened=opened,
            mean_opened=opened / len(group),
            missed=sum(r["missed"] for r in group),
            missed_keys=sum(r["attainable"] - r["matched"] for r in group),
            coverage=mean(r["coverage"] for r in group),
            loss=mean(r["loss"] for r in group),
            break_even=(members - opened) / members if method in {"reported", "demand"} else None,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "context")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    a = p.parse_args()
    main = inspect(Reader(), "main", a.input)
    later = inspect(Reader(ROOT / "later/archive"), "later", a.input)
    commands, audited, replay = (x + y for x, y in zip(main, later, strict=True))
    for key, data in dict(
        requests=commands,
        workflow=list(workflows(commands)),
        counts=audited,
        replay=replay,
        summary=list(summarize(replay)),
    ).items():
        write(a.output / f"display_{key}.csv", data)
        print(key, len(data))
