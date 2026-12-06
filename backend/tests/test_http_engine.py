"""Tests for HTTP execution engine: body modes, cookies, redirects, large-body cap, and cancellation."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from app.core.models import KeyValueRow, RequestBody, RequestModel, RequestSettings
from app.core.variables import VariableScopes
from app.http_engine.client_pool import HttpClientPool
from app.http_engine.executor import MAX_PREVIEW_BYTES, HttpProtocolExecutor, build_prepared_request


def test_http_methods_headers_body_modes_and_cookies(mock_http_server: str, tmp_path: Path) -> None:
    pool = HttpClientPool()
    executor = HttpProtocolExecutor(pool)
    try:
        # Custom verb + raw JSON + query params + overridable User-Agent
        req = RequestModel(
            method="PURGE",
            url=f"{mock_http_server}/echo",
            params=[KeyValueRow(key="page", value="2")],
            headers=[KeyValueRow(key="User-Agent", value="CustomAgent/1.0"), KeyValueRow(key="X-Test", value="yes")],
            body=RequestBody(mode="raw", raw='{"hello":"world"}', raw_language="json"),
        )
        prepared = build_prepared_request(req, VariableScopes())
        resp = executor.execute("exec-1", prepared, threading.Event())
        assert resp.status_code == 200
        data = json.loads(resp.body_text)
        assert data["method"] == "PURGE"
        assert data["query"] == {"page": "2"}
        assert data["headers"]["user-agent"] == "CustomAgent/1.0"
        assert data["headers"]["content-type"] == "application/json"
        assert data["body"] == '{"hello":"world"}'
        assert resp.timings.total_ms >= 0

        # Multipart form-data with text + real file
        sample_file = tmp_path / "upload.txt"
        sample_file.write_text("file-payload-content", encoding="utf-8")
        req_mp = RequestModel(
            method="POST",
            url=f"{mock_http_server}/echo",
            body=RequestBody(
                mode="formdata",
                formdata=[
                    KeyValueRow(key="note", value="hello", type="text"),
                    KeyValueRow(key="doc", value=str(sample_file), type="file"),
                ],
            ),
        )
        resp_mp = executor.execute("exec-2", build_prepared_request(req_mp, VariableScopes()), threading.Event())
        assert resp_mp.status_code == 200
        mp_data = json.loads(resp_mp.body_text)
        assert "multipart/form-data" in mp_data["headers"]["content-type"]
        assert "file-payload-content" in mp_data["body"]

        # Binary body
        req_bin = RequestModel(
            method="PUT",
            url=f"{mock_http_server}/echo",
            body=RequestBody(mode="binary", binary_path=str(sample_file)),
        )
        resp_bin = executor.execute("exec-3", build_prepared_request(req_bin, VariableScopes()), threading.Event())
        assert json.loads(resp_bin.body_text)["body"] == "file-payload-content"

        # Set-Cookie parsing
        req_ck = RequestModel(method="GET", url=f"{mock_http_server}/set-cookie")
        resp_ck = executor.execute("exec-4", build_prepared_request(req_ck, VariableScopes()), threading.Event())
        names = {c.name: c for c in resp_ck.cookies}
        assert names["sid"].value == "abc123" and names["sid"].http_only is True
        assert names["theme"].value == "dark" and names["theme"].secure is True

        # Redirect toggle
        req_no_redir = RequestModel(
            method="GET",
            url=f"{mock_http_server}/redirect",
            settings=RequestSettings(follow_redirects=False),
        )
        resp_nr = executor.execute("exec-5", build_prepared_request(req_no_redir, VariableScopes()), threading.Event())
        assert resp_nr.status_code == 302

        req_redir = RequestModel(
            method="GET",
            url=f"{mock_http_server}/redirect",
            settings=RequestSettings(follow_redirects=True),
        )
        resp_r = executor.execute("exec-6", build_prepared_request(req_redir, VariableScopes()), threading.Event())
        assert resp_r.status_code == 200
        assert json.loads(resp_r.body_text)["query"]["redirected"] == "1"
    finally:
        pool.close_all()


def test_large_response_streaming_cap_and_cancellation(mock_http_server: str) -> None:
    pool = HttpClientPool()
    executor = HttpProtocolExecutor(pool)
    try:
        # >5 MiB response must be truncated cleanly in preview while preserving exact total_bytes
        req_big = RequestModel(method="GET", url=f"{mock_http_server}/large")
        resp_big = executor.execute("exec-big", build_prepared_request(req_big, VariableScopes()), threading.Event())
        assert resp_big.status_code == 200
        assert resp_big.truncated is True
        assert resp_big.total_bytes == 6_291_456
        assert len(resp_big.body_text.encode("utf-8")) == MAX_PREVIEW_BYTES

        # Cancellation aborts slow stream quickly (<1.5s vs 5s full stream)
        cancel_ev = threading.Event()
        req_slow = RequestModel(method="GET", url=f"{mock_http_server}/slow-stream")

        def _trigger_cancel() -> None:
            time.sleep(0.25)
            cancel_ev.set()

        t = threading.Thread(target=_trigger_cancel, daemon=True)
        t.start()
        t0 = time.perf_counter()
        resp_slow = executor.execute("exec-slow", build_prepared_request(req_slow, VariableScopes()), cancel_ev)
        elapsed = time.perf_counter() - t0
        assert resp_slow.cancelled is True
        assert elapsed < 2.0
    finally:
        pool.close_all()
