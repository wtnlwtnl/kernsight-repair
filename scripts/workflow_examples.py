"""Review the four prespecified source pairs and the influence of repeated edits."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import ci_timeouts as ci
import workflow_history as history
import workflow_syntax as syntax
import yaml


def location(path, blob, job_id, position):
    """Return only line numbers and limits, never names, code or environment variables."""
    if not history.BLOB.fullmatch(blob):
        raise ValueError("Invalid blob name")
    raw = (path / blob).read_bytes()
    if syntax.digest(raw) != blob:
        raise ValueError("Source bytes changed")
    file = syntax.capture(raw)
    tree = yaml.compose(raw.decode("utf-8-sig"), Loader=syntax.LOADER)
    jobs = ci.mapping(ci.mapping(tree)["jobs"])
    job = next(v for k, v in jobs.items() if syntax.name_id(k) == job_id)
    obj = ci.mapping(job)
    outer = obj[syntax.KEY]
    seq = obj["steps"].value
    node = seq[position]
    number = ci.mapping(node).get(syntax.KEY)
    line = number.start_mark.line if number else None
    if line is not None and not syntax.SIMPLE.fullmatch(raw.splitlines(keepends=True)[line]):
        raise ValueError("Expected a standalone number at the selected step")
    return file.reduced, {
        "job_limit_line": outer.start_mark.line + 1,
        "job_limit": int(outer.value),
        "step_first_line": node.start_mark.line + 1,
        "step_limit_line": line + 1 if line is not None else None,
        "step_limit": int(number.value) if number else None,
    }


def review(root, sources, prior=None):
    units = history.read(root / "denominators.jsonl.gz")
    ledger = history.read(root / "transitions.jsonl.gz")
    summary = history.summarize(units, ledger)
    chosen = sorted(
        (r for r in ledger if r["strict"] and r["byte_equal"] and r["schema"]),
        key=lambda x: (x["repo"], x["commit"], x["file"], x["job"]),
    )
    lines = {}
    for kind, sample in summary["examples"].items():
        row = next(r for r in chosen if any(y[1] == kind for y in r["strict"]))
        i = sample["step_index"]
        if sample["source_blobs"] != [row["old"], row["blob"]]:
            raise ValueError("Different example selected")
        if sources:
            a, before = location(sources, row["old"], row["job"], i)
            b, after = location(sources, row["blob"], row["job"], i)
            if a != b:
                raise ValueError("Filtered files differ")
        else:
            before, after = prior["locations"][kind]["versions"]
        if (
            before["step_limit"] != sample["before"]
            or after["step_limit"] != sample["after"]
            or before["job_limit"] != sample["outer"]
            or after["job_limit"] != sample["outer"]
        ):
            raise ValueError("Wrong edit or job")
        lines[kind] = {
            "versions": [before, after],
            "job": row["job"],
            "step": i + 1,
            "link": sample["url"],
        }
    cases = [r for r in ledger if r["strict"]]
    projects = Counter(e["repo"] for e in cases)
    top, n = projects.most_common(1)[0]
    trimmed = [r for r in cases if r["repo"] != top]
    dropped = next(r for r in units if r["stratum"] == "all" and r["repo"] == top)
    return {
        "locations": lines,
        "largest": {
            "repo": top,
            "strict": n,
            "eligible": dropped["eligible"],
            "files": dropped["strict_files"],
            "revisions": len({r["commit"] for r in cases if r["repo"] == top}),
        },
        "others": {
            "eligible": summary["all"]["totals"]["eligible"] - dropped["eligible"],
            "eligible_repositories": summary["all"]["eligible_repositories"] - 1,
            "primary": history.group(trimmed),
            "switches": history.group(
                [r for r in trimmed if any(y[1] in ("remove", "add") for y in r["strict"])]
            ),
            "steps": dict(Counter(y[1] for r in trimmed for y in r["strict"])),
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", type=Path, default=Path("results/workflow-history"))
    p.add_argument("--sources", type=Path, help="Local source samples, required on first run")
    p.add_argument("--out", type=Path, default=Path("runs/workflow-history"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not args.sources and not args.verify:
        p.error("Supply the archived examples or --verify")
    file = args.out / "examples.json"
    past = json.loads(file.read_text()) if args.verify else None
    results = review(args.history, args.sources, past)
    if args.verify:
        if past != results:
            raise ValueError("Records changed")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with file.open("x") as f:
            json.dump(results, f, sort_keys=True, indent=2)
            f.write("\n")
    print("Checked", len(results["locations"]), "locations and the largest contributor")


if __name__ == "__main__":
    main()
