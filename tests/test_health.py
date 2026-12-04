"""Unit tests for the health sidecar's status mapping and HTTP handler (no GPU needed)."""
import http.server
import importlib.util
import threading
import urllib.error
import urllib.request
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "health", Path(__file__).resolve().parents[1] / "worker" / "health.py"
)
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


def test_unreachable_during_download_is_initializing():
    s = health.State(started=0)
    assert health.decide(None, s, now=10) == 204


def test_llama_loading_503_is_initializing():
    s = health.State(started=0)
    assert health.decide(503, s, now=10) == 204


def test_ready():
    s = health.State(started=0)
    assert health.decide(200, s, now=10) == 200


def test_init_timeout_turns_unhealthy():
    s = health.State(started=0)
    assert health.decide(None, s, now=health.INIT_TIMEOUT_S + 1) == 503


def test_dies_after_ready_is_unhealthy():
    s = health.State(started=0)
    health.decide(200, s, now=5)
    assert health.decide(None, s, now=6) == 503


def _serve(probe_result):
    s = health.State()
    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), health.make_handler(s, probe=lambda: probe_result)
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _get(srv, path):
    url = f"http://127.0.0.1:{srv.server_address[1]}{path}"
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_http_ping_204_then_200():
    srv = _serve(None)
    try:
        assert _get(srv, "/ping") == 204
        assert _get(srv, "/other") == 404
    finally:
        srv.shutdown()
    srv = _serve(200)
    try:
        assert _get(srv, "/ping") == 200
    finally:
        srv.shutdown()
