"""Download the exact public snapshots used in the paper. No credentials required."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
AM_SHA = "6bb6977b0ef8549be3994e09fd8c1a9cffb7437a"
RCA_SHA = "8b6c06a7a15bcecdbf70b611a13b789c5925dc17"
AM_METRICS = "amtrace_kernel_metrics_1min_audited.csv.gz"
AM_PREFIX = "OS-dataset/v_2审计增强数据集/output/"
NEZHA_SHA = "d8140101fdb4e7dfb60d3ef9f64706f382b68470"
RCA_BASE = "https://huggingface.co/datasets/phamquiluan/RCAEval/resolve/" + RCA_SHA


def uri(dataset: str, name: str) -> str:
    if dataset == "amtrace":
        path = quote(AM_PREFIX + name, safe="")
        return f"https://gitlab.eduxiji.net/api/v4/projects/39499/repository/files/{path}/raw?ref={AM_SHA}"
    if dataset in ("nezha", "nezha-traces"):
        return f"https://raw.githubusercontent.com/IntelligentDDS/Nezha/{NEZHA_SHA}/{quote(name)}"
    if dataset == "kubewatch":
        return f"https://zenodo.org/api/records/20095271/files/{name}/content"
    if dataset == "dejavu":
        return f"https://zenodo.org/api/records/6955909/files/{name}/content"
    if name == "cases.parquet":
        return RCA_BASE + "/" + name
    return f"{RCA_BASE}/{name.removesuffix('.parquet')}/metrics.parquet"


def digest(file: Path) -> str:
    hasher = hashlib.sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def install(tmp: Path, target: Path, expected: str) -> None:
    if digest(tmp) != expected:
        raise ValueError(f"Unexpected SHA-256 for {target.name}. No file was installed.")
    if target.exists():
        raise FileExistsError(f"Refusing to replace {target}. Move it aside and retry.")
    os.replace(tmp, target)


def fetch(dataset: str, dest: Path, jobs: int = 4, verify: bool = False) -> None:
    manifest = json.loads((ROOT / "manifests" / (dataset + ".json")).read_text())
    dest.mkdir(parents=True, exist_ok=True)
    for name in manifest:
        if any(
            not re.fullmatch("[a-zA-Z0-9_.-]+", part) or part in (".", "..")
            for part in name.split("/")
        ):
            raise ValueError(f"Invalid manifest entry: {name}")

    def download(name: str) -> None:
        target = dest / name
        expected = manifest[name]
        if not verify:
            target.parent.mkdir(exist_ok=True, parents=True)
        if target.exists():
            if digest(target) != expected:
                raise ValueError(f"Corrupt local file: {target}. Move it aside and retry.")
            return
        if verify:
            raise FileNotFoundError(target)
        tmp = target.with_name(target.name + f".{os.getpid()}.download")
        for attempt in range(4):
            try:
                with requests.get(uri(dataset, name), timeout=(15, 150), stream=True) as r:
                    if r.status_code == 429 and attempt < 3:
                        time.sleep(max(1, int(r.headers.get("Retry-After", "45"))))
                        continue
                    r.raise_for_status()
                    with tmp.open("wb") as f:
                        for block in r.iter_content(256 << 10):
                            f.write(block)
                install(tmp, target, expected)
                return
            except (requests.RequestException, ValueError) as ex:
                if attempt == 3:
                    raise RuntimeError(f"Cannot recover {name}: {type(ex).__name__}") from ex
                time.sleep(2**attempt)
            finally:
                tmp.unlink(missing_ok=True)

    names = list(manifest)
    need_parts = dataset == "amtrace" and not (dest / AM_METRICS).is_file()
    if dataset == "amtrace":
        names = [n for n in names if n != AM_METRICS and (need_parts or ".part-" not in n)]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for i, _ in enumerate(pool.map(download, names), 1):
            if i % 50 == 0:
                print(f"{dataset}: {i}/{len(names)}", flush=True)
    if need_parts:
        tmp = dest / f"{AM_METRICS}.{os.getpid()}.download"
        try:
            if verify:
                raise FileNotFoundError(dest / AM_METRICS)
            with tmp.open("wb") as out:
                for name in sorted(n for n in names if ".part-" in n):
                    with (dest / name).open("rb") as src:
                        shutil.copyfileobj(src, out)
            install(tmp, dest / AM_METRICS, manifest[AM_METRICS])
        finally:
            tmp.unlink(missing_ok=True)
    if dataset == "amtrace":
        download(AM_METRICS)
    print(f"{dataset}: verified {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "dataset",
        choices=[
            "amtrace",
            "rcaeval",
            "both",
            "nezha",
            "dejavu",
            "external",
            "nezha-traces",
            "kubewatch",
        ],
    )
    parser.add_argument("--data", default=ROOT / "data", type=Path)
    parser.add_argument("--jobs", default=4, choices=range(1, 9), type=int)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    bundles = {"both": ["amtrace", "rcaeval"], "external": ["nezha", "dejavu"]}
    for ds in bundles.get(args.dataset, [args.dataset]):
        fetch(ds, args.data / ds, args.jobs, args.verify_only)
