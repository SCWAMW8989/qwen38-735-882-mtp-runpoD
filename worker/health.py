#!/usr/bin/env python3
"""Health sidecar for Runpod load-balanced Serverless.

Runpod's load balancer reads the health route like this:
  204 -> worker is initializing (keep it, don't route traffic yet)
  200 -> worker is ready
  anything else -> unhealthy (worker is removed)

llama-server answers /health with 503 while it loads the model, and with nothing at all
while start.sh is still downloading the GGUF. Pointed straight at llama-server, the load
balancer would therefore mark a perfectly normal cold start unhealthy. This sidecar sits
on PORT_HEALTH and translates:

  llama-server unreachable or 503, within INIT_TIMEOUT_S -> 204
  llama-server /health 200                               -> 200
  still not ready after INIT_TIMEOUT_S                   -> 503 (let Runpod recycle it)
  llama-server was ready once, now unreachable           -> 503

Stdlib only, so it runs on the bare llama.cpp image.
"""
from __future__ import annotations

import http.server
import os
import threading
import time
import urllib.error
import urllib.request

UPSTREAM = os.environ.get("UPSTREAM_HEALTH_URL", f"http://127.0.0.1:{os.environ.get('PORT', '80')}/health")
HEALTH_PATH = os.environ.get("HEALTH_CHECK_PATH", "/ping")
INIT_TIMEOUT_S = float(os.environ.get("INIT_TIMEOUT_S", "1800"))
PROBE_TIMEOUT_S = float(os.environ.get("PROBE_TIMEOUT_S", "2"))


class State:
    def __init__(self, started: float | None = None) -> None:
        self.started = time.monotonic() if started is None else started
        self.ever_ready = False
        self.lock = threading.Lock()


def probe_upstream(url: str = UPSTREAM, timeout: float = PROBE_TIMEOUT_S) -> int | None:
    """Return llama-server's /health status code, or None if it is not reachable."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, TimeoutError):
        return None


def decide(upstream_status: int | None, state: State, now: float | None = None) -> int:
    """Map upstream status + elapsed time to the code Runpod expects."""
    now = time.monotonic() if now is None else now
    with state.lock:
        if upstream_status == 200:
            state.ever_ready = True
            return 200
        if state.ever_ready:
            # Was serving, now gone or erroring: unhealthy so Runpod replaces the worker.
            return 503
        if now - state.started > INIT_TIMEOUT_S:
            return 503
        return 204


def make_handler(state: State, probe=probe_upstream):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path.split("?", 1)[0] != HEALTH_PATH:
                self.send_response(404)
                self.end_headers()
                return
            code = decide(probe(), state)
            self.send_response(code)
            if code == 204:
                self.end_headers()
                return
            body = b'{"status":"ok"}' if code == 200 else b'{"status":"unhealthy"}'
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # keep worker logs clean; the LB polls often
            pass

    return Handler


def main() -> None:
    port = int(os.environ.get("PORT_HEALTH", "8081"))
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), make_handler(State()))
    print(f"[health] {HEALTH_PATH} on :{port} -> {UPSTREAM} (init timeout {INIT_TIMEOUT_S:.0f}s)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
