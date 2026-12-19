#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resumable downloader for the FoundRoot-14B model weights.

This helper writes only to the HuggingFace cache and the requested FifthModule
log directory. It does not touch AMTrace or modules 1-4.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any


MODULE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_ID = "xiezhe22/FoundRoot-14B"
DEFAULT_OUTPUT_DIR = MODULE_ROOT / "model_setup" / "download_foundroot_14b"


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S %z")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=str)
        handle.write("\n")


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, default=str))
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download FoundRoot-14B with per-file retry/resume.")
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--endpoint", default="https://huggingface.co")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--download-timeout", type=int, default=120)
    parser.add_argument("--etag-timeout", type=int, default=60)
    parser.add_argument("--max-retries-per-file", type=int, default=80)
    parser.add_argument("--retry-sleep", type=float, default=8.0)
    parser.add_argument("--include", nargs="*", default=None, help="Optional exact filenames to download.")
    return parser.parse_args()


def configure_hf_env(args: argparse.Namespace) -> None:
    os.environ.setdefault("HF_ENDPOINT", args.endpoint)
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", str(args.download_timeout))
    os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", str(args.etag_timeout))


def list_model_files(model_id: str):
    from huggingface_hub import HfApi

    info = HfApi(endpoint=os.environ.get("HF_ENDPOINT", "https://huggingface.co")).model_info(
        model_id,
        files_metadata=True,
    )
    siblings = info.siblings or []
    return [
        {
            "filename": sibling.rfilename,
            "size": getattr(sibling, "size", None),
        }
        for sibling in siblings
        if sibling.rfilename
    ]


def should_download(filename: str, includes: set[str] | None) -> bool:
    if includes is not None:
        return filename in includes
    return filename.endswith(
        (
            ".json",
            ".safetensors",
            ".md",
            ".txt",
            ".model",
        )
    ) or filename == ".gitattributes"


def download_one(model_id: str, filename: str, args: argparse.Namespace, log_path: Path) -> str:
    from huggingface_hub import hf_hub_download

    for attempt in range(1, args.max_retries_per_file + 1):
        started = time.perf_counter()
        event = {
            "created_at": now(),
            "filename": filename,
            "attempt": attempt,
            "max_retries_per_file": args.max_retries_per_file,
        }
        try:
            path = hf_hub_download(
                repo_id=model_id,
                filename=filename,
                local_files_only=False,
            )
            event.update(
                {
                    "status": "ok",
                    "runtime_seconds": round(time.perf_counter() - started, 3),
                    "path": path,
                }
            )
            append_jsonl(log_path, event)
            print(json.dumps(event, ensure_ascii=False), flush=True)
            return path
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            event.update(
                {
                    "status": "retry",
                    "runtime_seconds": round(time.perf_counter() - started, 3),
                    "error_class": exc.__class__.__name__,
                    "error": repr(exc),
                }
            )
            append_jsonl(log_path, event)
            print(json.dumps(event, ensure_ascii=False), flush=True)
            time.sleep(args.retry_sleep)
    raise RuntimeError(f"failed to download {filename} after {args.max_retries_per_file} attempts")


def main() -> None:
    args = parse_args()
    configure_hf_env(args)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    log_path = args.output_dir / "download_log.jsonl"
    metadata_path = args.output_dir / "metadata.json"
    started = time.perf_counter()

    files = list_model_files(args.model_id)
    includes = set(args.include) if args.include else None
    targets = [item for item in files if should_download(item["filename"], includes)]
    targets.sort(key=lambda item: (not item["filename"].endswith(".safetensors"), item["filename"]))

    downloaded: list[dict[str, Any]] = []
    metadata = {
        "stage": "fifth_module_foundroot_weight_download",
        "created_at": now(),
        "model_id": args.model_id,
        "endpoint": os.environ.get("HF_ENDPOINT"),
        "target_file_count": len(targets),
        "target_total_size_gb": round(sum((item.get("size") or 0) for item in targets) / 1024**3, 3),
        "read_only_upstream": {
            "dataset": True,
            "first_module": True,
            "second_module": True,
            "third_module": True,
            "fourth_module": True,
        },
        "downloaded": downloaded,
        "log": str(log_path),
    }
    write_json(metadata_path, metadata)

    for item in targets:
        filename = item["filename"]
        path = download_one(args.model_id, filename, args, log_path)
        downloaded.append({"filename": filename, "size": item.get("size"), "path": path})
        metadata.update(
            {
                "updated_at": now(),
                "downloaded_file_count": len(downloaded),
                "runtime_seconds": round(time.perf_counter() - started, 3),
                "downloaded": downloaded,
            }
        )
        write_json(metadata_path, metadata)

    metadata.update(
        {
            "completed_at": now(),
            "status": "complete",
            "runtime_seconds": round(time.perf_counter() - started, 3),
        }
    )
    write_json(metadata_path, metadata)
    print(json.dumps(metadata, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
