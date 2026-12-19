from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_ROOT = REPO_ROOT / "OS-dataset"


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    display_name: str
    family: str
    dataset_dir: Path
    data_output_dir: Path
    first_output_dir: Path
    second_output_dir: Path
    third_output_dir: Path | None = None
    fourth_output_dir: Path | None = None
    fifth_output_dir: Path | None = None


DATASETS: dict[str, DatasetSpec] = {
    "amtrace-v2-complex": DatasetSpec(
        key="amtrace-v2-complex",
        display_name="AMTrace-v2 Complex",
        family="amtrace_v2",
        dataset_dir=DATASET_ROOT / "AMTrace-v2 Complex",
        data_output_dir=DATASET_ROOT / "AMTrace-v2 Complex" / "output",
        first_output_dir=REPO_ROOT / "models" / "FirstModule" / "hgb_detector" / "outputs" / "final_round2_eventop",
        second_output_dir=REPO_ROOT
        / "models"
        / "SecondModule"
        / "pyrca_rca"
        / "outputs"
        / "final_nooracle_segment_onset_round2",
        third_output_dir=REPO_ROOT
        / "models"
        / "ThirdModule"
        / "aerca_rca"
        / "outputs"
        / "diagnostics"
        / "nooracle_segment_round2_current_policy",
        fourth_output_dir=REPO_ROOT
        / "models"
        / "FourthModule"
        / "coe_evidence_chain"
        / "outputs"
        / "diagnostics"
        / "nooracle_segment_round2_hybrid_pairwise_current_policy",
        fifth_output_dir=REPO_ROOT
        / "models"
        / "FifthModule"
        / "foundroot_14b_reporter"
        / "outputs"
        / "diagnostics"
        / "nooracle_segment_round2_clean_report_current_policy",
    ),
    "kernsight-clean": DatasetSpec(
        key="kernsight-clean",
        display_name="KernSight-Clean",
        family="v3_native",
        dataset_dir=DATASET_ROOT / "KernSight-Clean",
        data_output_dir=DATASET_ROOT / "KernSight-Clean" / "output",
        first_output_dir=REPO_ROOT
        / "models"
        / "FirstModule"
        / "hgb_detector"
        / "outputs"
        / "final_round3_v3_round2_superior_v1_native",
        second_output_dir=REPO_ROOT
        / "models"
        / "SecondModule"
        / "pyrca_rca"
        / "outputs"
        / "round3_native_round2_superior_v1_v2fixed_nooracle",
        third_output_dir=REPO_ROOT
        / "models"
        / "ThirdModule"
        / "aerca_rca"
        / "outputs"
        / "round3_native_round2_superior_v1_v2fixed_nooracle_compat",
        fourth_output_dir=REPO_ROOT
        / "models"
        / "FourthModule"
        / "coe_evidence_chain"
        / "outputs"
        / "round3_native_round2_superior_v1_v2fixed_nooracle_compat",
        fifth_output_dir=REPO_ROOT
        / "models"
        / "FifthModule"
        / "foundroot_14b_reporter"
        / "outputs"
        / "round3_native_round2_superior_v1_v2fixed_nooracle_compat",
    ),
    "kernsight-robust": DatasetSpec(
        key="kernsight-robust",
        display_name="KernSight-Robust",
        family="v3_native",
        dataset_dir=DATASET_ROOT / "KernSight-Robust",
        data_output_dir=DATASET_ROOT / "KernSight-Robust" / "output",
        first_output_dir=REPO_ROOT
        / "models"
        / "FirstModule"
        / "hgb_detector"
        / "outputs"
        / "final_round3_v3_round2_reasonable_v1_native_r19",
        second_output_dir=REPO_ROOT
        / "models"
        / "SecondModule"
        / "pyrca_rca"
        / "outputs"
        / "round3_native_round2_reasonable_v1_v2fixed_nooracle_r19_nativecompat",
        third_output_dir=REPO_ROOT
        / "models"
        / "ThirdModule"
        / "aerca_rca"
        / "outputs"
        / "round3_native_round2_reasonable_v1_v2fixed_nooracle_r19_compat",
        fourth_output_dir=REPO_ROOT
        / "models"
        / "FourthModule"
        / "coe_evidence_chain"
        / "outputs"
        / "round3_native_round2_reasonable_v1_v2fixed_nooracle_r19_compat",
        fifth_output_dir=REPO_ROOT
        / "models"
        / "FifthModule"
        / "foundroot_14b_reporter"
        / "outputs"
        / "round3_native_round2_reasonable_v1_v2fixed_nooracle_r19_compat",
    ),
    "v3-base-archive": DatasetSpec(
        key="v3-base-archive",
        display_name="KernSight v3 Base Archive",
        family="v3_native",
        dataset_dir=DATASET_ROOT / "KernSight-Clean" / "archive" / "v3_24h_strong_label_base",
        data_output_dir=DATASET_ROOT / "KernSight-Clean" / "archive" / "v3_24h_strong_label_base" / "output",
        first_output_dir=REPO_ROOT / "models" / "FirstModule" / "hgb_detector" / "outputs" / "final_round3_v3_native",
        second_output_dir=REPO_ROOT / "models" / "SecondModule" / "pyrca_rca" / "outputs" / "round3_b_v3_external_benchmark",
    ),
}


def dataset_choices(include_archives: bool = False) -> list[str]:
    keys = list(DATASETS)
    if include_archives:
        return keys
    return [key for key in keys if not key.endswith("-archive")]


def get_dataset_spec(key: str) -> DatasetSpec:
    normalized = str(key).strip().lower()
    aliases = {
        "amtrace": "amtrace-v2-complex",
        "amtrace-v2": "amtrace-v2-complex",
        "amtrace_v2_complex": "amtrace-v2-complex",
        "kernsight_clean": "kernsight-clean",
        "clean": "kernsight-clean",
        "kernsight_robust": "kernsight-robust",
        "robust": "kernsight-robust",
    }
    normalized = aliases.get(normalized, normalized)
    if normalized not in DATASETS:
        raise KeyError(f"Unknown dataset: {key}. Available: {', '.join(dataset_choices())}")
    return DATASETS[normalized]
