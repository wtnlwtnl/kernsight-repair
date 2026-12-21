"""Reconstruct the metadata size comparison from digests, records and the pinned Cargo graph."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import tomllib
from pathlib import Path
from statistics import median

from records import ARCHIVE, ROOT, X86, check, rows
from score import write

BASE = ROOT / "metadata"
EVENT = 165244
CITED = {"tokio", "tokio-util", "serde_core", "serde_json"}
PROFILES = ("check", "release")
ENV = dict(
    CARGO_INCREMENTAL="0",
    CARGO_BUILD_JOBS="1",
    RUSTFLAGS="-Zthreads=1",
    RUSTC_FORCE_INCR_COMP_ARTIFACT_HEADER="rustc-perf",
    RUSTC_FORCE_RUSTC_VERSION="rustc-perf",
)


def versions():
    index = [r for r in rows(ARCHIVE / "comparisons.csv") if int(r["event"]) == EVENT]
    d = {"parent": index[0]["base"]}
    for r in index:
        check(r["status"] == "ok" and r["base"] == d["parent"], "common parent")
        d[r["variant"]] = r["version"]
    check(len(d) == len(set(d.values())) == 9 and str(EVENT) in d, "entire rollup")
    return d


def modes(profile):
    check(profile in PROFILES, "profile")
    return (["check"] if profile == "check" else ["build", "--release"]) + [
        "--locked",
        "--offline",
        "--message-format=json",
        "--lib",
    ]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def project():
    directory = BASE / "consumer"
    h = hashlib.sha256()
    for filename in ("Cargo.lock", "Cargo.toml", "src/lib.rs"):
        h.update((filename + " " + sha(directory / filename) + "\n").encode())
    manifest = tomllib.loads((directory / "Cargo.toml").read_text())
    graph = tomllib.loads((directory / "Cargo.lock").read_text())
    expected = {
        k: (v if isinstance(v, str) else v["version"]).removeprefix("=")
        for k, v in manifest["dependencies"].items()
    }
    found = {p["name"]: p["version"] for p in graph["package"] if p["name"] in expected}
    check(found == expected and len(found) == 10 and CITED <= set(found), "pinned dependencies")
    return h.hexdigest(), sha(directory / "Cargo.lock"), expected


def check_record(row, label, revision):
    check(row["label"] == label and row["sha"] == revision, "version id")
    check(
        f"commit-hash: {revision}\n" in row["compiler"] and f"host: {X86}\n" in row["compiler"],
        "compiler identity",
    )
    check(row["started"] <= row["ended"] and row["cores"], "measurement record")
    check(row["env"] == ENV, "build settings")
    check(
        row["cargo_sha256"] == "35199fd1051ea2c95dbdc2924fcdb332242fb3af68851366a56d45f920a1988a",
        "pinned cargo",
    )
    check(re.fullmatch("[a-f0-9]{64}", row["rustc"]), "binary digest")
    check(set(row["archives"]) == {"rust-std", "rustc"}, "parts")
    for part, rec in row["archives"].items():
        check(
            rec["url"]
            == f"https://ci-artifacts.rust-lang.org/rustc-builds/{revision}/{part}-nightly-{X86}.tar.xz",
            "CI archives",
        )
        check(rec["bytes"] > 0 and re.fullmatch("[a-f0-9]{64}", rec["sha256"]), "archive digest")
    digest, lock, libraries = project()
    check(row["consumer"] == digest, "consumer source")
    for profile, product in zip(PROFILES, row["products"], strict=True):
        check(
            product["profile"] == profile
            and product["command"] == modes(profile)
            and product["status"] == 0,
            "compilation",
        )
        check(
            product["lock"] == lock and product["consumer"] == "metadata_reader", "downstream check"
        )
        check(
            sorted(f["crate"] for f in product["files"]) == sorted(libraries),
            "all unique metadata files",
        )
        for f in product["files"]:
            stem = f["crate"].replace("-", "_")
            check(re.fullmatch("lib" + stem + r"-[0-9a-f]+\.rmeta", f["artifact"]), "artifact name")
            check(
                type(f["bytes"]) is int
                and f["bytes"] > 0
                and re.fullmatch("[a-f0-9]{64}", f["sha256"]),
                "empty metadata",
            )
            check(f["opt"] == ("0" if profile == "check" else "3"), "optimization level")


def changes(name, table, parent):
    for profile, crate in sorted(table):
        f = table[profile, crate]
        ref = parent[profile, crate]
        check(f["features"] == ref["features"], "feature mismatch")
        yield dict(
            variant=name,
            profile=profile,
            crate=crate,
            group="cited" if crate in CITED else "additional",
            parent=ref["bytes"],
            measured=f["bytes"],
            delta_pct=100 * (f["bytes"] - ref["bytes"]) / ref["bytes"],
            features=" ".join(f["features"]),
        )


def summarize(label, profile, group, changes):
    selected = [d for d in changes if (d["profile"], d["group"]) == (profile, group)]
    shifts = [d["delta_pct"] for d in selected]
    return dict(
        variant=label,
        profile=profile,
        group=group,
        libraries=len(selected),
        smaller=sum(v < 0 for v in shifts),
        tied=sum(v == 0 for v in shifts),
        larger=sum(v > 0 for v in shifts),
        low_pct=min(shifts),
        median_pct=median(shifts),
        high_pct=max(shifts),
        reduced_ten=int(median(shifts) <= -10),
    )


def evaluate(observed):
    lookup = versions()
    order = list(lookup)
    random.Random(EVENT).shuffle(order)
    rows = []
    results = []
    for label, rev in lookup.items():
        rec = json.loads((observed / (label + ".json")).read_bytes())
        check_record(rec, label, rev)
        check(rec["position"] == order.index(label) + 1, "order")
        measures = {(p["profile"], f["crate"]): f for p in rec["products"] for f in p["files"]}
        if label == "parent":
            ref = measures
        table = list(changes(label, measures, ref))
        rows.extend(table)
        for profile in PROFILES:
            for group in ("cited", "additional"):
                results.append(summarize(label, profile, group, table))
    return rows, results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    details, summary = evaluate(args.observed)
    write(args.output / "metadata_bytes.csv", details)
    write(args.output / "metadata_changes.csv", summary)
    print(len(details), "observations", len(summary), "summaries")
