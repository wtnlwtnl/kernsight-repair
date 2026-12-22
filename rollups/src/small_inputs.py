"""Inventory of the cost-limited full panels, including absent service measurements."""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from records import DIMS, ROOT, Reader, check, rows
from score import write

HERE = ROOT / "replication/small"
LIMIT = 25_000_000_000
EXPECTED = {162362, 162742, 162775, 163017, 163111, 166551, 167320, 167442, 167679}
OLD = "deeply-nested-multi-old-solver"


def collect():
    inventory, keys, versions = [], [], []
    for window, base in (("main", ROOT), ("later", ROOT / "later")):
        reader = Reader(base / "archive")
        for e in reader.cohort():
            cells = sorted(e.flags())
            cost = (2 + len(e.meta)) * sum(e.whole[k].a for k in cells)
            selected = len(cells) >= 2 and cost <= LIMIT
            n_values = sum(e.observed(i, k) is not None for i in range(len(e.meta)) for k in cells)
            total = len(cells) * len(e.meta)
            coverage = (
                "none"
                if not total
                else "complete"
                if total == n_values
                else "partial"
                if n_values
                else "absent"
            )
            inventory.append(
                dict(
                    window=window,
                    event=e.pr,
                    n_members=len(e.meta),
                    n_keys=len(cells),
                    parent_budget=cost,
                    selected=int(selected),
                    service_observed=n_values,
                    service_expected=total,
                    coverage=coverage,
                )
            )
            if not selected:
                continue
            choices = [("p", e.row["base"]), ("w", e.row["version"])]
            for m in e.meta:
                member = reader.members[e.pr][m.number]
                check(member["verified_parent_and_title"] == "1" and member["version"], "revision")
                choices.append((f"m{m.number}", member["version"]))
            check(len({v for _, v in choices}) == len(choices), "duplicate")
            random.Random(f"small-{e.pr}").shuffle(choices)
            for pos, (role, sha) in enumerate(choices, 1):
                versions.append(dict(event=e.pr, role=role, position=pos, sha=sha))
            for k in cells:
                c = e.cells[k]
                check(c["backend"] == "llvm" and c["frontend_threads"] == "1", "unsupported setting")
                matched = [
                    str(m.number)
                    for i, m in enumerate(e.meta)
                    if (v := e.observed(i, k)) is not None and v.hit()
                ]
                keys.append(
                    dict(
                        window=window,
                        event=e.pr,
                        cell=k,
                        **{d: c[d] for d in DIMS},
                        local_workers=1,
                        service_p=e.whole[k].a,
                        service_w=e.whole[k].b,
                        coverage=coverage,
                        service_matches=" ".join(matched) if coverage == "complete" else None,
                    )
                )
    keep = [r for r in inventory if r["selected"]]
    check({r["event"] for r in keep} == EXPECTED and len(keep) == 9, "selection changed")
    check(
        len(versions) == 77
        and len(keys) == 27
        and sum((r["n_members"] + 2) * r["n_keys"] for r in keep) == 242,
        "work list",
    )
    check(sorted(r["coverage"] for r in keep) == ["absent"] * 6 + ["complete"] * 3, "source")
    return inventory, keys, versions


def panels():
    versions = list(rows(HERE / "versions.csv"))
    cases = list(rows(HERE / "keys.csv"))
    for rec in sorted(
        (r for r in rows(HERE / "inventory.csv") if int(r["selected"])),
        key=lambda r: (int(r["parent_budget"]), int(r["event"])),
    ):
        event = rec["event"]
        sequence = [(int(v["position"]), v["role"]) for v in versions if v["event"] == event]
        shas = {"sha_" + v["role"]: v["sha"] for v in versions if v["event"] == event}
        group = [dict(row, **shas) for row in cases if row["event"] == event]
        check(
            [pos for pos, _ in sequence] == list(range(1, len(shas) + 1))
            and len(group) == int(rec["n_keys"]),
            "menu",
        )
        yield int(event), group, sequence


def main(output):
    inventory, keys, versions = collect()
    for name, table in zip(("inventory", "keys", "versions"), (inventory, keys, versions)):
        write(output / (name + ".csv"), table)
        print(name, len(table))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=HERE)
    main(p.parse_args().output)
