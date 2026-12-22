"""Regenerate the numerical release in a clean working copy, without contacting any service."""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
import os
import shutil
import subprocess
import sys
import tempfile
from itertools import zip_longest
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE_GROUPS = ("powerset", "controls/164224", "controls/166613")
ARCHIVE_SCRIPTS = (
    "score",
    "quality",
    "evidence",
    "reference_models",
    "balanced",
    "earlier",
    "promotion",
    "later",
    "chronology",
    "confirmation_inputs",
    "history",
    "segmentation",
    "actions",
    "action_support",
    "discussion",
    "display",
    "request_lists",
    "thread_check",
    "field_check",
    "all_alerts",
    "certificates",
    "gain_bounds",
    "plateau",
    "reuse_eval",
    "reuse_audit",
    "detail_order",
    "reserve_results",
    "reader_inputs",
    "sign_errors",
    "cycles",
    "thinning",
    "concordance",
    "margins",
    "margin_audit",
    "opposition",
    "binary_batch",
    "projections",
    "remainders",
    "notice_sample",
    "quartets",
    "local",
    "output_results",
    "metadata_results",
    "metadata_repeat",
    "profile_results",
)
OTHER_RESULTS = (
    "confirmation",
    "replication/bridge",
    "partition",
    "replication",
    "factorial",
    "repair",
    "repair/liveness",
    "repair/transfer",
    "repair/removals",
    "repair/ui",
    "repair/native",
    "repair/native/followup",
    "repair/native/installs",
    "repair/fusion",
    "repair/scaling",
    "repair/indexed/extension",
    "repair/sites",
    "repair/sites/early",
    "repair/sites/width",
    "repair/reexports",
    "repair/components",
    *SOURCE_GROUPS,
)


def same_field(x, y):
    # Keep strings, indicators, version identifiers, masks and integer counts exact.
    if x == y:
        return True
    if not all(any(c in w.lower() for c in ".e") for w in (x, y)):
        return False
    try:
        return math.isclose(float(x), float(y), rel_tol=2e-10, abs_tol=5e-12)
    except ValueError:
        return False


def verify_csv(a, b):
    if a.read_bytes() == b.read_bytes():
        return True
    with a.open(newline="", encoding="utf8") as f, b.open(newline="", encoding="utf8") as g:
        for line, (left, right) in enumerate(zip_longest(csv.reader(f), csv.reader(g)), 1):
            if left is None or right is None or len(left) != len(right):
                raise ValueError(f"row count or shape changed in {a} near line {line}")
            for col, (x, y) in enumerate(zip(left, right, strict=True), 1):
                if not same_field(x, y):
                    raise ValueError(f"{a} row {line}, field {col}: {x!r} != {y!r}")
    return False


def compare(root, folder, ignore=()):
    def files(path):
        return {p.name for p in (path / folder).glob("*.csv") if p.name not in ignore}

    names = files(BASE)
    if not names or names != files(root):
        raise ValueError(f"Unexpected files under {folder}: {sorted(names ^ files(root))}")
    exact = sum(verify_csv(BASE / folder / x, root / folder / x) for x in sorted(names))
    print(f"{folder} verified {len(names)} tables ({exact} byte-identical)", flush=True)
    return len(names)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root):
    # No generated CSV folder is copied into the calculation directory.
    for file in ("triage.py", "reserve.py", "triage-example.json", "review_package.py"):
        shutil.copyfile(BASE / file, root / file)
    for name in (
        "src",
        "tests",
        "archive",
        "history",
        "cycles",
        "tries",
        "later",
        "context",
        "case",
        "abi",
        "mechanism",
        "metadata",
        "partition",
        "replication",
        "confirmation",
        "factorial",
        "repair",
        "powerset",
        "controls",
    ):
        shutil.copytree(
            BASE / name,
            root / name,
            ignore=shutil.ignore_patterns(
                "__pycache__", ".ruff_cache", "results", "*.partial", "cases.csv", "comparators.csv"
            ),
        )
    for filename in ("menu.csv", "legacy.csv"):
        (root / "confirmation" / filename).unlink()
    (root / "repair/transfer/menu.csv").unlink()
    for filename in ("inventory", "keys", "versions"):
        (root / f"replication/small/{filename}.csv").unlink()
    (root / "manuscript").mkdir()


def regenerate(root, full, archive_only, figures):
    prepare(root)
    env = dict(
        os.environ,
        PYTHONPATH=str(root / "src"),
        PYTHONHASHSEED="0",
        PYTHONDONTWRITEBYTECODE="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MPLCONFIGDIR=str(root / "mpl"),
        PYTHONUTF8="1",
    )
    env.pop("KSR_ROLLUP", None)

    def call(*args, event=None):
        cmd = [sys.executable]
        if not full:
            cmd.append("-S")
        cmd.extend(args)
        print("+", *cmd[1:], event or "", flush=True)
        subprocess.run(
            cmd, cwd=root, env=env if event is None else env | {"KSR_ROLLUP": str(event)}, check=True
        )

    (root / "literature").mkdir()
    call(str(BASE / "literature" / "portability.py"), "--copy", "literature/mozilla.csv")
    call(str(BASE / "literature" / "discovery.py"))
    call(str(BASE / "literature" / "check_citations.py"))
    call(str(BASE / "repair" / "fusion" / "compose.py"), "--check")
    call(str(BASE / "src" / "check_study_record.py"))
    call("src/forward_reader.py", "--check")
    for name in ARCHIVE_SCRIPTS:
        call("src/" + name + ".py")
    call("src/explore.py")
    if digest(root / "explorer.html") != digest(BASE / "explorer.html"):
        raise ValueError("portable explorer differs from regenerated version")
    print("Portable explorer verified", flush=True)
    call("src/attention.py")
    if digest(root / "attention.html") != digest(BASE / "attention.html"):
        raise ValueError("summary stopping demonstration differs from regenerated version")
    print("Summary stopping demonstration verified", flush=True)
    call("src/targets.py")
    if digest(root / "targets.html") != digest(BASE / "targets.html"):
        raise ValueError("alert list replay differs from regenerated version")
    print("Alert list replay verified", flush=True)
    call("src/triage_check.py")
    call("src/profile_control.py", "--service-only")
    for table in ("cases", "comparators"):
        call(f"replication/select_{table}.py")
        path = f"replication/{table}.csv"
        verify_csv(BASE / path, root / path)
    call("src/transfer_inputs.py")
    verify_csv(BASE / "repair/transfer/menu.csv", root / "repair/transfer/menu.csv")
    call("src/indexed_history.py")
    call("src/small_inputs.py")
    count = (
        3
        + compare(root, "later/results")
        + compare(root, "confirmation")
        + compare(root, "replication/small")
        + compare(root, "repair/indexed/results")
    )
    if full:
        call("src/continuation.py")
        call("src/summarize.py")
        count += compare(root, "estimates")
        call("src/paper_values.py")
        if digest(root / "manuscript/numbers.tex") != digest(BASE / "manuscript/numbers.tex"):
            raise ValueError("article number inputs differ from regenerated version")
        print("Article number inputs verified", flush=True)
    call("src/independent.py", *(["--milp"] if full else []))
    count += compare(root, "results", () if full else ("continuations.csv",))
    if not archive_only:
        call("src/confirmation_results.py")
        call("src/partition_results.py")
        call("src/transport.py")
        call("src/comparator.py")
        call("replication/check_host.py", "--read", "replication/installation/observations")
        call("src/placebo.py")
        call("src/alignment.py")
        call("src/control_repeats.py")
        call("src/exchange_results.py")
        call("src/small_panels.py")
        call("src/blob_results.py")
        call("src/merge_blob.py")
        call("src/loop_cost.py")
        call("src/fragment_cost.py")
        call("src/position_cost.py")
        call("src/factorial_results.py")
        call("src/repair_results.py")
        call("src/peek_results.py")
        call("src/syntax_results.py")
        call("src/liveness_results.py")
        call("src/transfer_results.py")
        call("src/removal_results.py")
        call("src/workload_audit.py")
        call("src/profile_control.py")
        call("src/ui_results.py")
        call("src/runtime_pass.py")
        call("src/native_results.py")
        call("src/native_results.py", "--followup")
        call("src/install_results.py")
        call("src/fusion_results.py")
        call("src/fusion_ui.py")
        call("src/scaling_results.py")
        call("src/fusion_transfer.py")
        call("src/fusion_workloads.py")
        call("src/component_results.py")
        call("src/indexed_results.py")
        call("src/site_results.py")
        call("src/early_sites.py")
        call("src/boundary_replay.py")
        call("src/workload_audit.py", "--four-versions")
        call("src/reader_effects.py")
        call("src/reexport_results.py", event=162859)
        call("src/reexport_trace.py")
        call("src/reexport_objects.py")
        call("src/allocator_sensitivity.py")
        for n in (162859, 164224, 166613):
            call("src/powerset_results.py", event=n)
            call("src/bridge_results.py", event=n)
        call("src/bridge_pool.py")
        call("src/workload_cost.py")
        call("src/decision_audit.py")
        call("src/protection.py")
        call("src/additivity.py", *(["--lp"] if full else []))
        call("src/interior_check.py")
        count += compare(root, "controls/results")
        call("src/interventions.py")
        if digest(root / "interventions.html") != digest(BASE / "interventions.html"):
            raise ValueError("intervention decisions page differs")
        print("Intervention explorer verified", flush=True)
        call("src/alert_path.py")
        if digest(root / "trace.html") != digest(BASE / "trace.html"):
            raise ValueError("individual alert trace differs")
        print("Alert traces verified", flush=True)
        for folder in OTHER_RESULTS:
            count += compare(root, folder + "/results")
        call("src/experiment_values.py")
        local_numbers = "manuscript/experiments.tex"
        if digest(root / local_numbers) != digest(BASE / local_numbers):
            raise ValueError("article experiment inputs differ from regenerated version")
        print("Article experiment numbers verified", flush=True)
    if full:
        # The index names SHA-256 hashes of the distributed CSV bytes.
        # The fresh calculations above can vary in the final decimal.
        call(str(BASE / "src" / "number_index.py"), "--verify")
        call(str(BASE / "src" / "figure_reader.py"))
        call(str(BASE / "src" / "paper_web.py"), "--check")
        call("-m", "unittest", "discover", "-s", "tests")
    if figures:
        call("src/figures.py")
        released = {x.name for x in (BASE / "manuscript").glob("Fig*.pdf")}
        generated = {x.name for x in (root / "manuscript").glob("Fig*.pdf")}
        if not released or generated != released:
            raise ValueError(f"figure inventory mismatch {released ^ generated}")
        identical = sum(
            digest(root / "manuscript" / n) == digest(BASE / "manuscript" / n) for n in released
        )
        print(
            f"Generated {len(released)} figures, {identical} byte-identical. Fonts and renderer can differ."
        )
    print(f"Verified {count} CSV files against fresh calculations.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true", help="include resampling, MILP and unit tests")
    p.add_argument(
        "--figures", action="store_true", help="also regenerate the journal graphics, implies --full"
    )
    p.add_argument("--archive-only", action="store_true", help="omit CI transport and subset runs")
    p.add_argument(
        "--keep", type=Path, help="write a new calculation tree instead of a temporary one"
    )
    a = p.parse_args()
    if a.figures and a.archive_only:
        p.error("Some figures require the measurements. Remove --archive-only.")
    opts = (a.full or a.figures, a.archive_only, a.figures)
    if a.keep:
        root = a.keep.resolve()
        if root == BASE or BASE in root.parents:
            p.error("Use a new directory outside this study.")
        root.mkdir(parents=True, exist_ok=False)
        regenerate(root, *opts)
    else:
        with tempfile.TemporaryDirectory(prefix="rust-rollups-") as folder:
            regenerate(Path(folder), *opts)


if __name__ == "__main__":
    main()
