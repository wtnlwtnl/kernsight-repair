"""Run or replay the eight tarfile variants on the independent size-free read check."""

import argparse
import gzip
import json
import subprocess
from collections import Counter
from itertools import product
from pathlib import Path

import language_build as build
import language_data as data
import stream_check as probe

CHILD = Path(probe.__file__).resolve()


def collect(cache):
    doc = {}
    for i in range(8):
        cmd, env = build.runtime(
            (cache / "cpython/tarnew").resolve(),
            (cache / "tar" / str(i)).resolve(),
            {"/probe.py": CHILD},
        )
        raw = subprocess.run(
            [*cmd, "/probe.py"], env=env, timeout=120, check=True, stdout=subprocess.PIPE
        )
        doc[str(i)] = json.loads(raw.stdout)
    return doc


def tally(inputs, cases, archive):
    expected = inputs["patches"]["tar"]
    if set(expected) != set(archive) or len(expected) != 8:
        raise ValueError("Incomplete bindings")
    table = {}
    profiles = {}
    for role, doc in archive.items():
        if doc["source"] != expected[role]:
            raise ValueError("Unexpected module")
        counts = {key: Counter() for key in probe.QUESTIONS}
        histories = [0, 0]
        for row, (n, tag) in zip(doc["cases"], product(probe.SIZES, probe.FORMATS), strict=True):
            if (row["size"], row["format"]) != (n, tag) or data.sha(probe.fixture(n)[1]) != row[
                "tar"
            ]:
                raise ValueError("Different fixture")
            if set(row["results"]) != set(counts):
                raise ValueError("Missing call")
            for q, counter in counts.items():
                counter[row["results"][q]] += 1
            for j, v in enumerate(row["calls"]):
                if type(v) is not int or v < 0:
                    raise ValueError("Bad profile")
                histories[j] += v
        table[role] = {key: dict(value) for key, value in counts.items()}
        profiles[role] = histories
    matching = [
        int(role)
        for role in sorted(archive)
        if all(
            x["results"] == y["results"]
            for x, y in zip(archive[role]["cases"], archive["7"]["cases"], strict=True)
        )
    ]
    partial = {}
    for case in cases["cases"]:
        if case["mode"] == "ctypes" or not case["supported"] or not case["partial"]:
            continue
        mask = case["nominee"]
        partial[case["name"]] = {
            "mask": mask,
            "matches": mask in matching,
            "adding_a": mask | 1,
            "matches_with_a": (mask | 1) in matching,
            "held_hits_with_a": case["assessment"][str(mask | 1)]["hits"],
        }
    return {"table": table, "calls": profiles, "equal_to_upstream": matching, "partial": partial}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/stream-scope"))
    cli.add_argument("--language", type=Path, default=Path("results/language"))
    cli.add_argument("--cache", type=Path, default=Path("runs/language-bin"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    inputs = json.loads((args.language / "inputs.json").read_text())
    cases = json.loads((args.language / "study.json").read_text())
    path = args.out / "cases.json.gz"
    dest = args.out / "study.json"
    if args.verify:
        with gzip.open(path) as f:
            source = json.load(f)
    else:
        build.verify(args.cache, inputs, json.loads((args.language / "build.json").read_text()))
        source = collect(args.cache)
    results = tally(inputs, cases, source)
    results["probe"] = data.sha(CHILD.read_bytes())
    if args.verify:
        if json.loads(dest.read_text()) != results:
            raise ValueError("Different stream check results")
    else:
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g:
            g.write(json.dumps(source, sort_keys=True).encode())
        data.save(dest, results)
    print(results["equal_to_upstream"], results["partial"])
