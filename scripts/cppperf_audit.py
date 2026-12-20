"""Make separate checks of the significance flags, publication list and command shape."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import zipfile
from pathlib import Path

if __package__:
    from .cppperf_data import PREFIX, SHA256, encode, read
    from .cppperf_study import certain
else:
    from cppperf_data import PREFIX, SHA256, encode, read
    from cppperf_study import certain


def extract(src, clocks):
    if hashlib.sha256(src.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unrecognized file")
    significant = PREFIX.replace("/dataset/", "/significant/")
    entries = []
    with zipfile.ZipFile(src) as z:
        names = {
            x[len(significant) :]
            for x in z.namelist()
            if x.startswith(significant) and x.endswith(".json")
        }
        if not names <= {c["source"] for c in clocks}:
            raise ValueError("Unknown entry in author selection")
        for c in clocks:
            file = c["source"]
            b = z.read(PREFIX + file)
            if hashlib.sha256(b).hexdigest() != c["sha256"]:
                raise ValueError("File changed")
            if file in names and z.read(significant + file) != b:
                raise ValueError("Different results in author selection")
            raw = json.loads(b)
            tests = raw["tests"]["tests"]
            scripts = [raw["build_info"][v + "_test_script"] for v in ("old", "new")]
            ctest = all(
                len(s) == 2 and s[0].startswith("cd ") and s[1] == "ctest --output-on-failure"
                for s in scripts
            )
            entries.append(
                {
                    "new": c["new"],
                    "listed": file in names,
                    "ctest": ctest,
                    "commands": [len(v) for v in scripts],
                    "pair_indices": [i for i, t in enumerate(tests) if t["is_pair_significant"]],
                }
            )
    return entries


def audit(entries, clocks, decisions):
    rows = []
    for e, c, row in zip(entries, clocks, decisions, strict=True):
        if (
            c["new"] != e["new"]
            or row["new"] != e["new"]
            or not all(type(e[k]) is bool for k in ("ctest", "listed"))
        ):
            raise ValueError("Inconsistent roster")
        if (e["commands"] == [2, 2]) != e["ctest"]:
            raise ValueError("Unexpected command count")
        pairs = e["pair_indices"]
        if sorted(set(pairs)) != pairs or any(not 0 <= i < len(c["tests"]) for i in pairs):
            raise ValueError("Invalid label index")
        mw = [v[1] for v in c["tests"]]
        rows.append(
            {
                "ctest": e["ctest"],
                "listed": e["listed"],
                "pair": bool(pairs),
                "labels_mannwhitney": any(mw),
                "pair_and_mannwhitney": any(mw[i] for i in pairs),
                "group_mannwhitney": c["test_count"] > 0,
                "suite_mannwhitney": c["suite_flag"],
                "records": bool(c["tests"]),
                "multiple": c["files"] > 1,
                "mask": certain(row),
                "strong": certain(row, kind="without_saving"),
                "forward": certain(row, side="forward"),
                "perturb": certain(row, key="both"),
                "perturb_strong": certain(row, kind="without_saving", key="both"),
                "clock": certain(row, key="clock"),
                "missing": certain(row, key="omitted"),
                "unavailable_stress": row["backout"]["both"] is None,
                "uncertain": row["backout"]["150_150"]["masked"] == "some",
                "both_directions": certain(row) and certain(row, side="forward"),
            }
        )

    def subset(choose):
        take = [i for i, row in enumerate(rows) if choose(row)]
        out = {k: sum(rows[i][k] for i in take) for k in rows[0]}
        out["n"] = len(take)
        out["projects"] = len({clocks[i]["repository"] for i in take})
        for k in ("mask", "perturb", "strong", "perturb_strong"):
            out[k + "_projects"] = len({clocks[i]["repository"] for i in take if rows[i][k]})
        return out

    if not all(r["pair"] == r["listed"] == r["pair_and_mannwhitney"] for r in rows):
        raise ValueError("Listing and paired fields disagree")
    return {
        "all": subset(lambda r: True),
        "ctest": subset(lambda r: r["ctest"]),
        "other": subset(lambda r: not r["ctest"]),
        "listed": subset(lambda r: r["listed"]),
        "primary": subset(lambda r: r["mask"]),
        "robust": subset(lambda r: r["perturb"]),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", type=Path)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    clocks = read(a.out)
    with gzip.open(a.out / "bounds.jsonl.gz", "rb") as f:
        r = [json.loads(line) for line in f]
    roster = a.out / "publication.jsonl"
    stats = a.out / "audit.json"
    if a.source:
        info = extract(a.source, clocks)
        canonical = b"".join(map(encode, info))
        if a.verify:
            if canonical != roster.read_bytes():
                raise ValueError("Archive does not match published roster")
        else:
            with roster.open("xb") as f:
                f.write(canonical)
    elif not a.verify:
        p.error("Use --source when creating a new record")
    entries = [json.loads(line) for line in roster.read_bytes().splitlines()]
    d = audit(entries, clocks, r)
    b = (json.dumps(d, sort_keys=True, indent=2) + "\n").encode()
    if a.verify:
        if b != stats.read_bytes():
            raise ValueError("Audit changed")
    else:
        with stats.open("xb") as f:
            f.write(b)
    for k, v in d.items():
        print(
            k,
            *(
                f"{x}={v[x]}"
                for x in ("n", "listed", "mask", "strong", "perturb", "perturb_strong")
            ),
        )


if __name__ == "__main__":
    main()
