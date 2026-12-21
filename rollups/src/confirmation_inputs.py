"""Recover the CI decisions from the frozen policy and record the legacy sensitivity."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

from bounds import gain_bounds, union_masks
from earlier import archive
from later import member_decisions
from partial import contrast
from records import DIMS, ROOT, X86, Reader, check
from score import write

HERE = ROOT / "confirmation"
LEGACY = "serde-1.0.219-threads4"
ORDER = (167563, 167769, 167414, 161208, 164609)


def choices(e, keys, meta, prior, late):
    stats, orders = member_decisions(e, keys, meta, prior)
    r, s = orders["overlap"][0], orders["path"][0]
    h, u = e.bits(keys)
    diff = contrast(h, u, [r], [s])
    if r == s or (not late and diff.low == diff.high):
        return
    check(stats[r]["overlap"] > stats[s]["overlap"], "changed choice without evidence")
    numbers = {name: e.meta[i].number for name, i in (("r", r), ("s", s))}
    for k in keys:

        def member(i, k=k):
            v = e.observed(i, k)
            return v.b if v else None

        def earlier(i, k=k):
            old = prior[e.pr, i].get(k)
            return int(old.hit()) if old else None

        cell = e.cells[k]
        check(
            cell["target"] == X86 and cell["backend"] == "llvm" and cell["frontend_threads"] == "1",
            "configuration outside supported range",
        )
        yield dict(
            event=e.pr,
            window="later" if late else "main",
            **numbers,
            cell=k,
            **{name: cell[name] for name in DIMS},
            local_workers=4 if cell["benchmark"] == LEGACY else 1,
            p=e.whole[k].a,
            w=e.whole[k].b,
            observed_r=member(r),
            observed_s=member(s),
            prior_r=earlier(numbers["r"]),
            prior_s=earlier(numbers["s"]),
            sha_p=e.row["base"],
            sha_w=e.row["version"],
        )


def select(reader, folder, late):
    probes, meta, prior = archive(reader, folder)
    sensitivity = []
    by_event = defaultdict(list)
    used = set()
    for e in reader.cohort():
        keys = sorted(e.flags())
        if not keys:
            continue
        used.update((e.pr, m.number) for m in e.meta)
        for entry in choices(e, keys, meta, prior, late):
            for role in "rs":
                m = reader.members[e.pr][entry[role]]
                check(m["verified_parent_and_title"] == "1", "unverified revision")
                entry["sha_" + role] = m["version"]
            by_event[e.pr].append(entry)
        if late:
            continue
        cleaned = [k for k in keys if e.cells[k]["benchmark"] != LEGACY]
        values = {}
        for label, selected in (("original", keys), ("without", cleaned)):
            hits, unknown = e.bits(selected)
            full = bool(selected) and not any(unknown)
            gain = union_masks(hits).bit_count() - max(x.bit_count() for x in hits) if full else None
            limits = gain_bounds(hits, unknown) if selected else None
            values.update(
                {
                    "d_" + label: len(selected),
                    "complete_" + label: int(full),
                    "gain_" + label: gain,
                    "low_" + label: limits.gain_low if limits else None,
                    "high_" + label: limits.gain_high if limits else None,
                }
            )
        sensitivity.append(dict(event=e.pr, excluded=len(keys) - len(cleaned), **values))
    check(used == set(probes), "review scope")
    return by_event, sensitivity


def main(folder):
    table, sensitivity = select(Reader(), ROOT / "tries", False)
    later, _ = select(Reader(ROOT / "later/archive"), ROOT / "later/tries", True)
    check(set(table).isdisjoint(later) and set(table) | set(later) == set(ORDER), "selection changed")
    table.update(later)
    material = [r for n in ORDER for r in table[n]]
    write(folder / "menu.csv", material)
    write(folder / "legacy.csv", sensitivity)
    print("selected", len(table), "events", len(material), "keys")
    for kind in ("original", "without"):
        selected = [r for r in sensitivity if r["d_" + kind]]
        comp = [r for r in selected if r["complete_" + kind]]
        y = [r["gain_" + kind] / r["d_" + kind] for r in comp]
        print(kind, len(selected), len(comp), sum(x > 0 for x in y), mean(y))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=HERE)
    main(p.parse_args().output)
