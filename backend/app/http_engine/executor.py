"""Thread-safe HTTP protocol executor with streaming guards, timing hooks, and cancellation."""

from __future__ import annotations

import base64
import contextlib
import mimetypes
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx

from app import __version__
from app.core.interfaces import PreparedRequest, ProgressCallback
from app.core.models import (
    CookieItem,
    ExecutionResponse,
    RequestModel,
    TimingBreakdown,
)
from app.core.variables import VariableScopes
from app.http_engine.client_pool import HttpClientPool

MAX_PREVIEW_BYTES = 5 * 1024 * 1024  # 5 MiB safe WebView preview cap
MAX_IMAGE_BASE64_BYTES = 5 * 1024 * 1024
MAX_RAW_CACHE_BYTES = 25 * 1024 * 1024

_RAW_CONTENT_TYPES = {
    "json": "application/json",
    "xml": "application/xml",
    "html": "text/html",
    "javascript": "application/javascript",
    "text": "text/plain",
}

_BINARY_PREFIXES = ("image/", "audio/", "video/", "application/pdf", "application/octet-stream", "application/zip")


def build_prepared_request(req: RequestModel, scopes: VariableScopes) -> PreparedRequest:
    """Interpolate variables and construct a transport-ready PreparedRequest."""
    url = scopes.resolve(req.url.strip())
    if url and "://" not in url:
        url = "http://" + url

    # Merge query params (enabled table rows; URL may also carry its own query string)
    query_params: list[tuple[str, str]] = []
    for row in req.params:
        if row.enabled and (row.key or row.value):
            query_params.append((scopes.resolve(row.key), scopes.resolve(row.value)))

    # Build headers with visible overridable defaults
    user_headers: list[tuple[str, str]] = []
    seen_lower: set[str] = set()
    for row in req.headers:
        if row.enabled and row.key.strip():
            k = scopes.resolve(row.key.strip())
            v = scopes.resolve(row.value)
            user_headers.append((k, v))
            seen_lower.add(k.lower())

    defaults = [
        ("User-Agent", f"ReqForge/{__version__}"),
        ("Accept", "*/*"),
        ("Accept-Encoding", "gzip, deflate, br"),
        ("Connection", "keep-alive"),
    ]
    headers: list[tuple[str, str]] = []
    for dk, dv in defaults:
        if dk.lower() not in seen_lower:
            headers.append((dk, dv))
    headers.extend(user_headers)

    body_bytes: Optional[bytes] = None
    multipart_fields: Optional[list[tuple[str, Any]]] = None
    form_fields: Optional[list[tuple[str, str]]] = None

    mode = req.body.mode
    if mode == "raw":
        resolved_raw = scopes.resolve(req.body.raw)
        body_bytes = resolved_raw.encode("utf-8")
        if "content-type" not in seen_lower:
            headers.append(("Content-Type", _RAW_CONTENT_TYPES.get(req.body.raw_language, "text/plain")))
    elif mode == "urlencoded":
        form_fields = [
            (scopes.resolve(r.key), scopes.resolve(r.value))
            for r in req.body.urlencoded
            if r.enabled and r.key
        ]
        body_bytes = urlencode(form_fields).encode("utf-8")
        if "content-type" not in seen_lower:
            headers.append(("Content-Type", "application/x-www-form-urlencoded"))
    elif mode == "formdata":
        multipart_fields = []
        for r in req.body.formdata:
            if not r.enabled or not r.key:
                continue
            rk = scopes.resolve(r.key)
            rv = scopes.resolve(r.value)
            if r.type == "file":
                multipart_fields.append((rk, ("__file__", rv)))
            else:
                multipart_fields.append((rk, (None, rv)))
    elif mode == "binary" and req.body.binary_path:
        bpath = Path(scopes.resolve(req.body.binary_path))
        if not bpath.is_file():
            raise FileNotFoundError(f"Binary body file not found: {bpath}")
        body_bytes = bpath.read_bytes()
        if "content-type" not in seen_lower:
            guessed, _ = mimetypes.guess_type(str(bpath))
            headers.append(("Content-Type", guessed or "application/octet-stream"))

    return PreparedRequest(
        method=(req.method.strip() or "GET").upper(),
        url=url,
        headers=headers,
        query_params=query_params,
        body_bytes=body_bytes,
        multipart_fields=multipart_fields,
        form_fields=form_fields,
        timeout_ms=req.settings.timeout_ms,
        follow_redirects=req.settings.follow_redirects,
        max_redirects=req.settings.max_redirects,
        verify_ssl=req.settings.verify_ssl,
        http2=req.settings.http2,
    )


def _merge_url_and_params(url: str, params: list[tuple[str, str]]) -> str:
    if not params:
        return url
    parts = urlsplit(url)
    extra = urlencode(params, doseq=True)
    new_query = f"{parts.query}&{extra}" if parts.query else extra
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


def _parse_set_cookies(headers: httpx.Headers) -> list[CookieItem]:
    cookies: list[CookieItem] = []
    for raw_header in headers.get_list("set-cookie"):
        sc = SimpleCookie()
        try:
            sc.load(raw_header)
        except Exception:
            continue
        for name, morsel in sc.items():
            cookies.append(
                CookieItem(
                    name=name,
                    value=morsel.value,
                    domain=str(morsel["domain"] or ""),
                    path=str(morsel["path"] or "/"),
                    expires=str(morsel["expires"] or ""),
                    max_age=str(morsel["max-age"] or ""),
                    http_only=bool(morsel["httponly"]),
                    secure=bool(morsel["secure"]),
                    same_site=str(morsel["samesite"] or ""),
                )
            )
    return cookies


def _is_binary_content(content_type: str, sample: bytes) -> bool:
    ct = content_type.lower().split(";")[0].strip()
    if any(ct.startswith(p) for p in _BINARY_PREFIXES):
        return True
    if any(t in ct for t in ("json", "xml", "html", "text/", "javascript", "svg", "yaml", "csv")):
        return False
    return b"\x00" in sample[:1024]


class HttpProtocolExecutor:
    """Thread-safe HTTP/1.1 & HTTP/2 executor with streaming preview guards and cancellation."""

    protocol = "http"

    def __init__(self, client_pool: HttpClientPool) -> None:
        self._pool = client_pool
        self._cache_lock = threading.RLock()
        self._raw_cache: dict[str, bytes] = {}

    def get_cached_raw_body(self, execution_id: str) -> Optional[bytes]:
        with self._cache_lock:
            return self._raw_cache.get(execution_id)

    def _store_raw_body(self, execution_id: str, data: bytes) -> None:
        with self._cache_lock:
            # Keep bounded recent cache (max 8 entries)
            if len(self._raw_cache) >= 8:
                oldest = next(iter(self._raw_cache))
                del self._raw_cache[oldest]
            self._raw_cache[execution_id] = data

    def execute(
        self,
        execution_id: str,
        prepared: PreparedRequest,
        cancel_event: threading.Event,
        on_progress: Optional[ProgressCallback] = None,
    ) -> ExecutionResponse:
        if not prepared.url:
            return ExecutionResponse(execution_id=execution_id, error="Request URL is empty")
        if cancel_event.is_set():
            return ExecutionResponse(execution_id=execution_id, cancelled=True)

        final_url = _merge_url_and_params(prepared.url, prepared.query_params)
        client = self._pool.get(
            verify_ssl=prepared.verify_ssl,
            http2=prepared.http2,
            follow_redirects=prepared.follow_redirects,
            max_redirects=prepared.max_redirects,
        )

        # Fine-grained httpcore timing trace hooks
        marks: dict[str, float] = {}
        t_start = time.perf_counter()

        def _trace(event_name: str, _info: dict[str, Any]) -> None:
            now = time.perf_counter()
            if event_name not in marks:
                marks[event_name] = now

        timeout = httpx.Timeout(prepared.timeout_ms / 1000.0)

        with contextlib.ExitStack() as stack:
            files_arg: Any = None
            content_arg: Any = None
            if prepared.multipart_fields is not None:
                files_arg = []
                for field_name, spec in prepared.multipart_fields:
                    if isinstance(spec, tuple) and spec[0] == "__file__":
                        fpath = Path(spec[1])
                        if not fpath.is_file():
                            return ExecutionResponse(
                                execution_id=execution_id,
                                resolved_url=final_url,
                                error=f"Form file not found: {fpath}",
                            )
                        fh = stack.enter_context(fpath.open("rb"))
                        guessed, _ = mimetypes.guess_type(str(fpath))
                        files_arg.append((field_name, (fpath.name, fh, guessed or "application/octet-stream")))
                    else:
                        files_arg.append((field_name, spec))
            elif prepared.body_bytes is not None:
                content_arg = prepared.body_bytes

            req_headers_clean = list(prepared.headers)
            # Remove manual Content-Type for multipart so httpx adds boundary
            if files_arg is not None:
                req_headers_clean = [(k, v) for k, v in req_headers_clean if k.lower() != "content-type"]

            request = client.build_request(
                method=prepared.method,
                url=final_url,
                headers=req_headers_clean,
                content=content_arg,
                files=files_arg,
                timeout=timeout,
                extensions={"trace": _trace},
            )

            sent_headers = [(k, v) for k, v in request.headers.items()]
            if on_progress:
                on_progress("sending", 0)

            response: Optional[httpx.Response] = None
            watchdog_done = threading.Event()

            def _cancel_watchdog() -> None:
                # Poll cancel_event while response is open so blocked reads abort immediately.
                while not watchdog_done.is_set():
                    if cancel_event.wait(0.05):
                        if response is not None:
                            try:
                                response.close()
                            except Exception:
                                pass
                        return

            watcher = threading.Thread(target=_cancel_watchdog, daemon=True, name=f"cancel-{execution_id[:8]}")
            watcher.start()

            try:
                response = client.send(request, stream=True)
                t_headers = time.perf_counter()

                if cancel_event.is_set():
                    return ExecutionResponse(
                        execution_id=execution_id,
                        cancelled=True,
                        resolved_url=str(response.url),
                    )

                preview_buf = bytearray()
                cache_buf = bytearray()
                total_bytes = 0
                truncated = False
                last_progress_at = 0.0

                for chunk in response.iter_bytes(chunk_size=65536):
                    if cancel_event.is_set():
                        return ExecutionResponse(
                            execution_id=execution_id,
                            cancelled=True,
                            resolved_url=str(response.url),
                        )
                    chunk_len = len(chunk)
                    total_bytes += chunk_len
                    if len(preview_buf) < MAX_PREVIEW_BYTES:
                        take = min(chunk_len, MAX_PREVIEW_BYTES - len(preview_buf))
                        preview_buf.extend(chunk[:take])
                    if total_bytes > MAX_PREVIEW_BYTES:
                        truncated = True
                    if len(cache_buf) < MAX_RAW_CACHE_BYTES:
                        take_c = min(chunk_len, MAX_RAW_CACHE_BYTES - len(cache_buf))
                        cache_buf.extend(chunk[:take_c])

                    if on_progress:
                        now = time.perf_counter()
                        if now - last_progress_at >= 0.15:
                            last_progress_at = now
                            on_progress("receiving", total_bytes)

                t_end = time.perf_counter()
                self._store_raw_body(execution_id, bytes(cache_buf))

                resp_headers = [(k, v) for k, v in response.headers.multi_items()]
                header_bytes = sum(len(k) + len(v) + 4 for k, v in resp_headers)
                content_type = response.headers.get("content-type", "")
                preview_bytes = bytes(preview_buf)
                is_binary = _is_binary_content(content_type, preview_bytes)

                body_text = ""
                body_base64: Optional[str] = None
                if is_binary:
                    if len(preview_bytes) <= MAX_IMAGE_BASE64_BYTES and content_type.lower().startswith("image/"):
                        body_base64 = base64.b64encode(preview_bytes).decode("ascii")
                    body_text = f"[Binary response: {content_type or 'application/octet-stream'}, {total_bytes:,} bytes]"
                else:
                    encoding = response.encoding or "utf-8"
                    try:
                        body_text = preview_bytes.decode(encoding, errors="replace")
                    except LookupError:
                        body_text = preview_bytes.decode("utf-8", errors="replace")

                # Compute timing breakdown from httpcore trace marks where observable
                tcp_start = marks.get("connection.connect_tcp.started")
                tcp_done = marks.get("connection.connect_tcp.complete")
                tls_start = marks.get("connection.start_tls.started")
                tls_done = marks.get("connection.start_tls.complete")
                req_sent = (
                    marks.get("http11.send_request_body.complete")
                    or marks.get("http2.send_request_body.complete")
                    or marks.get("http11.send_request_headers.complete")
                    or marks.get("http2.send_request_headers.complete")
                )
                first_hdr = (
                    marks.get("http11.receive_response_headers.complete")
                    or marks.get("http2.receive_response_headers.complete")
                    or t_headers
                )

                tcp_ms = round((tcp_done - tcp_start) * 1000, 2) if tcp_start and tcp_done else None
                tls_ms = round((tls_done - tls_start) * 1000, 2) if tls_start and tls_done else None
                ttfb_ms = round((first_hdr - (req_sent or t_start)) * 1000, 2) if first_hdr else None
                download_ms = round(max(0.0, (t_end - t_headers) * 1000), 2)
                total_ms = round((t_end - t_start) * 1000, 2)

                return ExecutionResponse(
                    execution_id=execution_id,
                    cancelled=False,
                    status_code=response.status_code,
                    status_text=response.reason_phrase or "",
                    http_version=response.http_version or "",
                    resolved_url=str(response.url),
                    headers=resp_headers,
                    request_headers=sent_headers,
                    cookies=_parse_set_cookies(response.headers),
                    body_text=body_text,
                    body_base64=body_base64,
                    content_type=content_type,
                    is_binary=is_binary,
                    truncated=truncated,
                    total_bytes=total_bytes,
                    header_bytes=header_bytes,
                    timings=TimingBreakdown(
                        dns_ms=None,  # Python/httpcore bundles DNS into connect_tcp
                        tcp_ms=tcp_ms,
                        tls_ms=tls_ms,
                        ttfb_ms=ttfb_ms,
                        download_ms=download_ms,
                        total_ms=total_ms,
                    ),
                )
            except Exception as exc:
                if cancel_event.is_set():
                    return ExecutionResponse(
                        execution_id=execution_id,
                        cancelled=True,
                        resolved_url=final_url,
                    )
                return ExecutionResponse(
                    execution_id=execution_id,
                    resolved_url=final_url,
                    error=f"{type(exc).__name__}: {exc}",
                    timings=TimingBreakdown(total_ms=round((time.perf_counter() - t_start) * 1000, 2)),
                )
            finally:
                watchdog_done.set()
                if response is not None:
                    try:
                        response.close()
                    except Exception:
                        pass
