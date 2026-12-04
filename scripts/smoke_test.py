#!/usr/bin/env python3
"""End-to-end check against a deployed endpoint (or a local container).

  RUNPOD_API_KEY=... python scripts/smoke_test.py --endpoint-id abc123
  python scripts/smoke_test.py --base-url http://localhost:8080      # local docker run

Streams one chat completion, prints the text, wall time, tokens/s and (when llama-server
reports it) the MTP draft acceptance rate. Below ~50% acceptance, the model card advises
switching to the non-MTP quant (set SPEC_TYPE=none and a non-MTP MODEL_FILE).
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

PROMPT = "Write a Python function that returns the n-th Fibonacci number iteratively, with a docstring."


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--endpoint-id")
    g.add_argument("--base-url")
    ap.add_argument("--prompt", default=PROMPT)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--retries", type=int, default=30, help="cold-start retries, 10 s apart")
    a = ap.parse_args()

    base = a.base_url or f"https://{a.endpoint_id}.api.runpod.ai"
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("RUNPOD_API_KEY") or os.environ.get("LLAMA_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"

    body = json.dumps({
        "model": "qwen38-27b-735-882",
        "messages": [{"role": "user", "content": a.prompt}],
        "max_tokens": a.max_tokens,
        "temperature": 0.6, "top_p": 0.95, "top_k": 20,  # model card: precise coding
        "stream": True,
        "timings_per_token": True,
    }).encode()

    for attempt in range(a.retries):
        req = urllib.request.Request(f"{base}/v1/chat/completions", data=body, headers=headers)
        t0 = time.time()
        try:
            resp = urllib.request.urlopen(req, timeout=330)
        except urllib.error.HTTPError as e:
            if e.code in (502, 503, 504, 429) or b"no workers" in e.read()[:200]:
                print(f"[smoke] cold start ({e.code}), retry {attempt + 1}/{a.retries}", file=sys.stderr)
                time.sleep(10)
                continue
            raise
        n, timings, first = 0, {}, None
        for raw in resp:
            line = raw.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            chunk = json.loads(line[5:])
            timings = chunk.get("timings", timings)
            for ch in chunk.get("choices", []):
                d = ch.get("delta", {})
                txt = (d.get("reasoning_content") or "") + (d.get("content") or "")
                if txt:
                    first = first or time.time()
                    n += 1
                    sys.stdout.write(txt)
                    sys.stdout.flush()
        dt = time.time() - t0
        print(f"\n\n[smoke] chunks={n} wall={dt:.1f}s ttft={(first or t0) - t0:.1f}s")
        if timings:
            print(f"[smoke] predicted_per_second={timings.get('predicted_per_second')}")
            if timings.get("draft_n"):
                acc = timings.get("draft_n_accepted", 0) / timings["draft_n"]
                print(f"[smoke] MTP draft acceptance={acc:.0%} ({timings['draft_n_accepted']}/{timings['draft_n']})")
        return 0 if n else 1
    print("[smoke] gave up waiting for a worker", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
