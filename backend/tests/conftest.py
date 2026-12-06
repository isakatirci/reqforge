"""Shared pytest fixtures: local multi-threaded HTTP test server & isolated SQLite API."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qsl, urlsplit

import pytest

from app.bridge.api import BridgeAPI
from app.bridge.events import EventEmitter
from app.db.database import Database
from app.db.repositories import WorkbenchRepository


class _MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or "0")
        return self.rfile.read(length) if length > 0 else b""

    def _send_json(self, status: int, obj: Any, extra_headers: list[tuple[str, str]] | None = None) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in extra_headers or []:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _handle_all(self, method: str) -> None:
        parsed = urlsplit(self.path)
        body = self._read_body()
        if parsed.path == "/echo":
            self._send_json(
                200,
                {
                    "method": method,
                    "path": parsed.path,
                    "query": dict(parse_qsl(parsed.query, keep_blank_values=True)),
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": body.decode("utf-8", errors="replace"),
                    "body_len": len(body),
                },
            )
            return
        if parsed.path == "/set-cookie":
            self._send_json(
                200,
                {"cookie_set": True},
                extra_headers=[
                    ("Set-Cookie", "sid=abc123; Path=/; HttpOnly; SameSite=Lax"),
                    ("Set-Cookie", "theme=dark; Path=/app; Max-Age=3600; Secure"),
                ],
            )
            return
        if parsed.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/echo?redirected=1")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parsed.path == "/oauth/token":
            form = dict(parse_qsl(body.decode("utf-8", errors="replace")))
            if form.get("grant_type") == "client_credentials" and form.get("client_id") == "cid":
                self._send_json(200, {"access_token": "tok_cc_999", "token_type": "Bearer", "expires_in": 3600})
            elif form.get("grant_type") == "authorization_code" and form.get("code") == "authcode42":
                self._send_json(200, {"access_token": "tok_ac_777", "token_type": "Bearer"})
            else:
                self._send_json(400, {"error": "invalid_grant"})
            return
        if parsed.path == "/large":
            # 6 MiB payload (> 5 MiB preview cap)
            chunk = b"A" * 65536
            total = 96 * len(chunk)  # 6,291,456 bytes
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(total))
            self.end_headers()
            for _ in range(96):
                self.wfile.write(chunk)
            return
        if parsed.path == "/slow-stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                for i in range(50):
                    data = f"chunk-{i}\n".encode("utf-8")
                    self.wfile.write(f"{len(data):x}\r\n".encode("ascii") + data + b"\r\n")
                    self.wfile.flush()
                    time.sleep(0.1)
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return
            return
        if parsed.path.startswith("/status/"):
            code = int(parsed.path.split("/")[-1])
            self._send_json(code, {"status": code})
            return
        self._send_json(404, {"error": "not_found", "path": parsed.path})

    def do_GET(self) -> None:
        self._handle_all("GET")

    def do_POST(self) -> None:
        self._handle_all("POST")

    def do_PUT(self) -> None:
        self._handle_all("PUT")

    def do_PATCH(self) -> None:
        self._handle_all("PATCH")

    def do_DELETE(self) -> None:
        self._handle_all("DELETE")

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("X-Head-Ok", "1")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Allow", "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS, PURGE")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_PURGE(self) -> None:
        self._handle_all("PURGE")


@pytest.fixture(scope="session")
def mock_http_server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="test-http-server")
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


@pytest.fixture()
def app_ctx(tmp_path: Path) -> Iterator[tuple[Database, WorkbenchRepository, EventEmitter, BridgeAPI]]:
    db = Database(tmp_path / "test.db")
    repo = WorkbenchRepository(db)
    emitter = EventEmitter()
    api = BridgeAPI(repo=repo, emitter=emitter, max_workers=8)
    yield db, repo, emitter, api
    api.shutdown()
    db.close()
