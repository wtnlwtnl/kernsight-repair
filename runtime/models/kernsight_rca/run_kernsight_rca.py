#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from models.kernsight_rca.dataset_registry import REPO_ROOT, dataset_choices, get_dataset_spec
else:
    from .dataset_registry import REPO_ROOT, dataset_choices, get_dataset_spec


PYTHON = sys.executable or "python3"


def rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(path)


def cmd_to_text(cmd: list[str]) -> str:
    return " ".join(shlex.quote(part) for part in cmd)


def amtrace_commands() -> list[tuple[str, list[str]]]:
    nooracle_input = "models/SecondModule/pyrca_rca/outputs/inputs/nooracle_segment_round2/unified_event_inputs.csv"
    base_root = "models/SecondModule/pyrca_rca/outputs/experiments/base_signal_summaries/nooracle_segment_onset"
    base_val = f"{base_root}/val"
    base_test = f"{base_root}/test"
    return [
        (
            "first",
            [
                PYTHON,
                "models/FirstModule/hgb_detector/scripts/run_leakfree_first_module.py",
                "--dataset",
                "amtrace-v2-complex",
                "--output_dir",
                "outputs/final_round2_eventop",
            ],
        ),
        (
            "prepare-second-input",
            [
                PYTHON,
                "models/SecondModule/pyrca_rca/scripts/prepare_nooracle_segment_inputs.py",
                "--dataset",
                "amtrace-v2-complex",
                "--first-module-output",
                "models/FirstModule/hgb_detector/outputs/final_round2_eventop",
                "--output-dir",
                "models/SecondModule/pyrca_rca/outputs/inputs/nooracle_segment_round2",
            ],
        ),
        (
            "second-base-val",
            [
                PYTHON,
                "models/SecondModule/pyrca_rca/scripts/run_pyrca_amtrace.py",
                "--dataset",
                "amtrace-v2-complex",
                "--input-file",
                nooracle_input,
                "--model",
                "hgb",
                "--split",
                "val",
                "--event-limit",
                "0",
                "--top-k",
                "5",
                "--candidate-limit",
                "8",
                "--candidate-policy",
                "root_plus_deviation",
                "--rerank-policy",
                "none",
                "--output-dir",
                base_val,
            ],
        ),
        (
            "second-base-test",
            [
                PYTHON,
                "models/SecondModule/pyrca_rca/scripts/run_pyrca_amtrace.py",
                "--dataset",
                "amtrace-v2-complex",
                "--input-file",
                nooracle_input,
                "--model",
                "hgb",
                "--split",
                "test",
                "--event-limit",
                "0",
                "--top-k",
                "5",
                "--candidate-limit",
                "8",
                "--candidate-policy",
                "root_plus_deviation",
                "--rerank-policy",
                "none",
                "--output-dir",
                base_test,
            ],
        ),
        (
            "second-rerank",
            [
                PYTHON,
                "models/SecondModule/pyrca_rca/scripts/rerank_pyrca_outputs.py",
                "--val-input",
                f"{base_val}/pyrca_root_metric_topk.csv",
                "--test-input",
                f"{base_test}/pyrca_root_metric_topk.csv",
                "--output-dir",
                "models/SecondModule/pyrca_rca/outputs/final_nooracle_segment_onset_round2",
                "--grid-step",
                "0.1",
                "--top-k",
                "5",
                "--policy-name",
                "val_tuned_segment_nooracle_onset",
            ],
        ),
        (
            "third",
            [
                PYTHON,
                "models/ThirdModule/aerca_rca/scripts/run_aerca_from_second_module.py",
                "--unified-input",
                "models/SecondModule/pyrca_rca/outputs/inputs/nooracle_segment_round2/unified_event_inputs.csv",
                "--pyrca-topk",
                "models/SecondModule/pyrca_rca/outputs/final_nooracle_segment_onset_round2/pyrca_root_metric_topk.csv",
                "--pyrca-summary",
                "models/SecondModule/pyrca_rca/outputs/final_nooracle_segment_onset_round2/pyrca_metrics_summary.json",
                "--output-dir",
                "models/ThirdModule/aerca_rca/outputs/diagnostics/nooracle_segment_round2_current_policy",
                "--model-name",
                "hgb",
                "--split",
                "test",
                "--event-limit",
                "0",
            ],
        ),
        (
            "fourth",
            [
                PYTHON,
                "models/FourthModule/coe_evidence_chain/scripts/run_coe_from_third_module.py",
                "--unified-input",
                "models/SecondModule/pyrca_rca/outputs/inputs/nooracle_segment_round2/unified_event_inputs.csv",
                "--pyrca-topk",
                "models/SecondModule/pyrca_rca/outputs/final_nooracle_segment_onset_round2/pyrca_root_metric_topk.csv",
                "--aerca-topk",
                "models/ThirdModule/aerca_rca/outputs/diagnostics/nooracle_segment_round2_current_policy/root_metric_topk_final.csv",
                "--aerca-scores",
                "models/ThirdModule/aerca_rca/outputs/diagnostics/nooracle_segment_round2_current_policy/aerca_root_scores.csv",
                "--aerca-time-steps",
                "models/ThirdModule/aerca_rca/outputs/diagnostics/nooracle_segment_round2_current_policy/aerca_root_time_steps.csv",
                "--output-dir",
                "models/FourthModule/coe_evidence_chain/outputs/diagnostics/nooracle_segment_round2_hybrid_pairwise_current_policy",
                "--model-name",
                "hgb",
                "--split",
                "test",
                "--event-limit",
                "0",
            ],
        ),
        (
            "fifth",
            [
                PYTHON,
                "models/FifthModule/foundroot_14b_reporter/scripts/run_foundroot_reporter.py",
                "--backend",
                "template",
                "--input-jsonl",
                "models/FourthModule/coe_evidence_chain/outputs/diagnostics/nooracle_segment_round2_hybrid_pairwise_current_policy/foundroot_evidence_input.jsonl",
                "--coe-chains",
                "models/FourthModule/coe_evidence_chain/outputs/diagnostics/nooracle_segment_round2_hybrid_pairwise_current_policy/coe_evidence_chains.csv",
                "--coe-summary",
                "models/FourthModule/coe_evidence_chain/outputs/diagnostics/nooracle_segment_round2_hybrid_pairwise_current_policy/coe_performance_summary.json",
                "--output-dir",
                "models/FifthModule/foundroot_14b_reporter/outputs/diagnostics/nooracle_segment_round2_clean_report_current_policy",
                "--event-limit",
                "0",
                "--root-rerank-mode",
                "none",
            ],
        ),
    ]


def v3_commands(dataset: str) -> list[tuple[str, list[str]]]:
    spec = get_dataset_spec(dataset)
    event_catalog = pyrca_event_catalog = None
    if spec.key == "kernsight-robust":
        pyrca_first_output_dir = (
            REPO_ROOT
            / "models"
            / "FirstModule"
            / "hgb_detector"
            / "outputs"
            / "final_round3_v3_round2_reasonable_v1_native_r19_pyrca_compat"
        )
        semantic_mode = "cross-platform"
    else:
        pyrca_first_output_dir = spec.first_output_dir.with_name(spec.first_output_dir.name + "_pyrca_compat")
        semantic_mode = "native"
    event_catalog = spec.data_output_dir / "event_split_v3_native.csv"
    pyrca_event_catalog = pyrca_first_output_dir / "event_catalog.csv"
    commands = [
        (
            "first",
            [
                PYTHON,
                "models/FirstModule/hgb_detector/scripts/run_round3_v3_native_hgb.py",
                "--dataset",
                spec.key,
                "--output-dir",
                rel(spec.first_output_dir),
            ],
        ),
        (
            "prepare-second-input",
            [
                PYTHON,
                "models/kernsight_rca/prepare_v3_pyrca_compat.py",
                "--source-dir",
                rel(spec.first_output_dir),
                "--output-dir",
                rel(pyrca_first_output_dir),
                "--event-source",
                rel(event_catalog),
                "--event-output",
                rel(pyrca_event_catalog),
                "--semantic-mode",
                semantic_mode,
            ],
        ),
        (
            "second",
            [
                PYTHON,
                "models/SecondModule/pyrca_rca/scripts/run_round3_v3_pyrca.py",
                "--dataset",
                spec.key,
                "--line",
                "b",
                "--first-module-output",
                rel(pyrca_first_output_dir),
                "--output-dir",
                rel(spec.second_output_dir),
                "--event-catalog",
                rel(pyrca_event_catalog),
                "--top-k",
                "5",
                "--candidate-limit",
                "9",
                "--event-limit",
                "0",
            ],
        ),
    ]
    if spec.third_output_dir is not None:
        commands.append(
            (
                "third",
                [
                    PYTHON,
                    "models/kernsight_rca/run_v3_compat_third.py",
                    "--second-output",
                    rel(spec.second_output_dir),
                    "--output-dir",
                    rel(spec.third_output_dir),
                    "--dataset-revision",
                    spec.key,
                    "--reuse-existing",
                ],
            )
        )
    if spec.third_output_dir is not None and spec.fourth_output_dir is not None:
        commands.append(
            (
                "fourth",
                [
                    PYTHON,
                    "models/kernsight_rca/run_v3_compat_coe.py",
                    "--third-output",
                    rel(spec.third_output_dir),
                    "--first-segment-features",
                    rel(spec.first_output_dir / "segment_feature_summary.csv"),
                    "--output-dir",
                    rel(spec.fourth_output_dir),
                    "--reuse-existing",
                ],
            )
        )
    if spec.fourth_output_dir is not None and spec.fifth_output_dir is not None:
        commands.append(
            (
                "fifth",
                [
                    PYTHON,
                    "models/FifthModule/foundroot_14b_reporter/scripts/run_foundroot_reporter.py",
                    "--backend",
                    "template",
                    "--input-jsonl",
                    rel(spec.fourth_output_dir / "foundroot_evidence_input.jsonl"),
                    "--coe-chains",
                    rel(spec.fourth_output_dir / "coe_evidence_chains.csv"),
                    "--coe-summary",
                    rel(spec.fourth_output_dir / "coe_performance_summary.json"),
                    "--output-dir",
                    rel(spec.fifth_output_dir),
                    "--event-limit",
                    "0",
                    "--root-rerank-mode",
                    "none",
                ],
            )
        )
    return commands


def command_plan(dataset: str) -> list[tuple[str, list[str]]]:
    spec = get_dataset_spec(dataset)
    if spec.family == "amtrace_v2":
        return amtrace_commands()
    if spec.family == "v3_native":
        return v3_commands(spec.key)
    raise ValueError(f"Unsupported dataset family: {spec.family}")


def selected_commands(dataset: str, stage: str) -> list[tuple[str, list[str]]]:
    plan = command_plan(dataset)
    if stage == "all":
        return plan
    if stage == "summary":
        return []
    if stage == "second":
        return [
            (name, cmd)
            for name, cmd in plan
            if name == "prepare-second-input" or name == "second" or name.startswith("second-")
        ]
    return [(name, cmd) for name, cmd in plan if name == stage]


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def summarize_outputs(dataset: str) -> dict:
    spec = get_dataset_spec(dataset)
    summary: dict[str, object] = {
        "dataset": spec.display_name,
        "dataset_key": spec.key,
        "dataset_dir": rel(spec.dataset_dir),
        "data_output_dir": rel(spec.data_output_dir),
        "first_output_dir": rel(spec.first_output_dir),
        "second_output_dir": rel(spec.second_output_dir),
    }
    if spec.first_output_dir.exists():
        first = read_json(spec.first_output_dir / "metrics_summary.json")
        if spec.family == "v3_native":
            event_level = first.get("event_level", {}).get("native_test", {})
            point_level = first.get("point_level", {}).get("native_test", {})
            summary["first_module"] = {
                "point_precision": point_level.get("precision"),
                "point_recall": point_level.get("recall"),
                "point_f1": point_level.get("f1"),
                "event_precision": event_level.get("Event Precision"),
                "event_recall": event_level.get("Event Recall"),
                "event_f1": event_level.get("Event F1"),
            }
        else:
            first_event = first.get("event_level", {}).get("test", {})
            first_point = first.get("point_level", {}).get("test", {}) or first.get("detection", {}).get("test", {})
            summary["first_module"] = {
                "point_precision": first_point.get("precision"),
                "point_recall": first_point.get("recall"),
                "point_f1": first_point.get("f1"),
                "event_precision": first_event.get("Event Precision"),
                "event_recall": first_event.get("Event Recall"),
                "event_f1": first_event.get("Event F1"),
            }
    if spec.second_output_dir.exists():
        second = read_json(spec.second_output_dir / "pyrca_metrics_summary.json")
        by_split = second.get("by_split", {})
        if "test_holdout" in by_split:
            summary["second_module"] = by_split["test_holdout"]
        elif by_split:
            summary["second_module"] = by_split.get("test", second)
        else:
            summary["second_module"] = second
    if spec.third_output_dir and spec.third_output_dir.exists():
        summary["third_output_dir"] = rel(spec.third_output_dir)
    if spec.fourth_output_dir and spec.fourth_output_dir.exists():
        summary["fourth_output_dir"] = rel(spec.fourth_output_dir)
    if spec.fifth_output_dir and spec.fifth_output_dir.exists():
        summary["fifth_output_dir"] = rel(spec.fifth_output_dir)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run KernSight RCA on a selected dataset.")
    parser.add_argument("--dataset", choices=dataset_choices(), required=True)
    parser.add_argument(
        "--stage",
        choices=["summary", "first", "prepare-second-input", "second", "third", "fourth", "fifth", "all"],
        default="all",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing them.")
    parser.add_argument("--print-summary", action="store_true", help="Print current formal output metrics after running.")
    args = parser.parse_args()

    commands = selected_commands(args.dataset, args.stage)
    if args.stage == "summary":
        print(json.dumps(summarize_outputs(args.dataset), indent=2, ensure_ascii=False))
        return

    if not commands:
        raise SystemExit(f"No commands selected for dataset={args.dataset} stage={args.stage}")

    for name, cmd in commands:
        print(f"[{name}] {cmd_to_text(cmd)}", flush=True)
        if not args.dry_run:
            subprocess.run(cmd, cwd=REPO_ROOT, check=True)

    if args.print_summary or args.dry_run:
        print(json.dumps(summarize_outputs(args.dataset), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
