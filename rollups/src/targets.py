"""Offline replay of list changes using only the inspected rows on the recorded path."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from attention import dataset
from records import ROOT, check, rows
from reuse import advise
from reuse_eval import RESULTS, reveal, start


def pack():
    stops = {int(r["event"]): r for r in rows(RESULTS / "reuse_panels.csv")}
    fits = {int(r["event"]): r for r in rows(RESULTS / "horizon_reuse.csv")}
    menus = defaultdict(dict)
    for row in rows(RESULTS / "segmentation_keys.csv"):
        if row["kind"] == "flag":
            key = int(row["cell"])
            group = menus[int(row["event"])]
            check(key not in group, "duplicate segmentation score")
            group[key] = [row[f"post_{n}"] == "++" for n in (5, 20)]
    panels = []
    for p in dataset():
        pr = p["pr"]
        result = stops.pop(pr)
        path = result["staged_rows"].split()
        doc, truth = start(p)
        states = []
        for i in range(len(path) + 1):
            partial = reveal(doc, truth, path[:i])
            state = advise(partial)
            check(not state["violated"], "undercount")
            check(state["next"] == (path + [None])[i], "wrong next observation")
            states.append({k: state[k] for k in ("stage", "example", "gain_on_full_list")})
        check(state["stop"] and len(path) == int(result["staged"]), "incomplete stop")
        history = None
        if p["window"] == "main":
            fit = fits.pop(pr)
            scores = menus.pop(pr)
            check(set(scores) == {k[0] for k in p["keys"]}, "flag list")
            history = [[k for k in scores if scores[k][j]] for j in (0, 1)]
            # The universal order and the order for a fixed subset may differ.
            for subset, length in zip(history, ("kept5", "kept20")):
                check(len(subset) == int(fit[length]), "horizon")
        panels.append(
            dict(
                pr=pr,
                date=p["date"],
                keys=p["keys"],
                menus=history,
                rows=[[int(r["id"]), r["counts"]] for r in doc["rows"]],
                trail=[[int(n), sorted(map(int, truth[n]))] for n in path],
                states=states,
            )
        )
    check(not stops and not fits and len(panels) == 79, "cohorts")
    return panels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "targets.html")
    output = parser.parse_args().output
    template = Path(__file__).with_name("targets.html.in").read_text(encoding="utf8")
    check(template.count("__DATA__") == 1, "slot")
    data = json.dumps(pack(), ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    output.write_text(template.replace("__DATA__", data), encoding="utf8", newline="\n")
    print(output.name, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
