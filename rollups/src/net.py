"""Small resumable clients. Keep the HTTP cache private and outside the release."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import time
from pathlib import Path

import requests


def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def store(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".partial")
    tmp.write_bytes(data)
    tmp.replace(path)


def put(path: Path, obj):
    store(
        path,
        (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(),
    )


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Cache:
    def __init__(self, root, *, offline=False, pause=0.7):
        self.root = Path(root)
        self.offline = offline
        self.pause = pause
        self.last = 0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "kernsight-repair-rollup-study/1.0"})

    def request(self, key, *, github=None, params=None, perf=None):
        if (github is None) == (perf is None):
            raise ValueError("choose one endpoint")
        if github is not None:
            if not github.startswith(("repos/rust-lang/", "search/issues", "search/commits")):
                raise ValueError("expected Rust repository or search")
            url = "https://api.github.com/" + github
        else:
            url = "https://perf.rust-lang.org/perf/get"
        path = self.root / key
        meta = path.with_suffix(path.suffix + ".meta")
        spec = {"url": url, "params": params, "payload": perf}
        if path.exists() and meta.exists():
            info = json.loads(meta.read_bytes())
            raw = path.read_bytes()
            if info["query"] != spec or info["sha256"] != digest(raw):
                raise ValueError(f"cache mismatch {key}")
            return raw, info
        if self.offline:
            raise FileNotFoundError(path)
        headers = {}
        if github:
            token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
            if token:
                headers["Authorization"] = "Bearer " + token
            headers["Accept"] = "application/vnd.github+json"
        for attempt in range(5):
            delay = self.last + self.pause - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.last = time.monotonic()
            try:
                r = self.session.request(
                    "POST" if perf else "GET",
                    url,
                    json=perf,
                    params=params,
                    headers=headers,
                    timeout=(15, 50),
                    allow_redirects=False,
                )
                if r.status_code in {403, 429}:
                    if (
                        "retry-after" not in r.headers
                        and r.headers.get("x-ratelimit-remaining") != "0"
                    ):
                        r.raise_for_status()
                    seconds = max(
                        int(r.headers.get("retry-after", "0")),
                        int(r.headers.get("x-ratelimit-reset", "0")) - time.time() + 2,
                        15,
                    )
                    print("server cooldown", round(seconds), flush=True)
                    time.sleep(seconds)
                    continue
                if r.status_code != 200:
                    r.raise_for_status()
                    raise ValueError("unexpected HTTP status")
                if github:
                    r.json()
                elif "octet-stream" not in r.headers.get("content-type", ""):
                    raise ValueError("expected MessagePack")
                raw = r.content
                info = {"query": spec, "sha256": digest(raw), "fetched": stamp()}
                store(path, raw)
                put(meta, info)
                return raw, info
            except requests.RequestException as exc:
                if exc.response is not None and exc.response.status_code < 500:
                    raise
                if attempt == 4:
                    raise
                time.sleep(2**attempt)
        raise RuntimeError("rate limit, retry later")

    def gh(self, key, endpoint, **kwargs):
        raw, _ = self.request("gh/" + key + ".json", github=endpoint, params=kwargs)
        return json.loads(raw)

    def pages(self, key, endpoint, **kwargs):
        out = []
        for i in range(1, 101):
            page = self.gh(f"{key}-{i}", endpoint, per_page=100, page=i, **kwargs)
            if not isinstance(page, list):
                raise ValueError("expected list")
            out.extend(page)
            if len(page) < 100:
                return out
        raise ValueError("pagination limit")
