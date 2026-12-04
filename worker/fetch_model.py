#!/usr/bin/env python3
"""Download exactly one GGUF (and optionally one mmproj) to the model directory.

Why not Runpod's HF model cache? It caches the whole repo, and this repo holds ~25 quants
(roughly 550 GB). We want one file of ~18-30 GB on a network volume, fetched once and
reused by every later worker.

Prints the absolute local path of each file, one per line: model first, then mmproj.
"""
from __future__ import annotations

import fcntl
import os
import sys
import time
from pathlib import Path

from huggingface_hub import hf_hub_download

REPO = os.environ.get(
    "MODEL_REPO",
    "DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF",
)
REVISION = os.environ.get("MODEL_REVISION", "main")
MODEL_FILE = os.environ.get(
    "MODEL_FILE", "Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q6_K.gguf"
)
MMPROJ_FILE = os.environ.get("MMPROJ_FILE", "")  # e.g. mmproj-BF16.gguf to enable vision
MODEL_DIR = Path(os.environ.get("MODEL_DIR", "/runpod-volume/models"))


def log(msg: str) -> None:
    print(f"[fetch] {msg}", file=sys.stderr, flush=True)


def fetch(filename: str) -> Path:
    target_dir = MODEL_DIR / REPO.replace("/", "--") / REVISION
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / filename
    if dest.is_file() and dest.stat().st_size > 0:
        log(f"cache hit: {dest}")
        return dest

    # Several cold workers can start at once on the same network volume. Serialize the
    # download so only one of them pulls 20+ GB; the rest wait, then hit the cache.
    lock_path = target_dir / f".{filename}.lock"
    with open(lock_path, "w") as lock:
        log(f"waiting for lock {lock_path.name}")
        fcntl.flock(lock, fcntl.LOCK_EX)
        if dest.is_file() and dest.stat().st_size > 0:
            log(f"cache hit after wait: {dest}")
            return dest
        t0 = time.time()
        log(f"downloading {REPO}@{REVISION}/{filename}")
        # local_dir downloads into .cache/huggingface/ inside target_dir and moves the file
        # into place only once it's complete, so a killed worker leaves no half file at dest.
        path = hf_hub_download(
            repo_id=REPO, filename=filename, revision=REVISION, local_dir=str(target_dir)
        )
        log(f"done in {time.time() - t0:.0f}s: {path}")
        return Path(path)


def main() -> None:
    print(fetch(MODEL_FILE))
    if MMPROJ_FILE:
        print(fetch(MMPROJ_FILE))


if __name__ == "__main__":
    main()
