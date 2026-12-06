"""Modular extensibility interfaces for protocols, auth, and import/export."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol, runtime_checkable

from app.core.models import AuthConfig, ExecutionResponse, RequestModel


@dataclass
class PreparedRequest:
    """Resolved, auth-applied request ready for transport execution."""

    method: str
    url: str
    headers: list[tuple[str, str]] = field(default_factory=list)
    query_params: list[tuple[str, str]] = field(default_factory=list)
    body_bytes: Optional[bytes] = None
    multipart_fields: Optional[list[tuple[str, Any]]] = None
    form_fields: Optional[list[tuple[str, str]]] = None
    timeout_ms: int = 30000
    follow_redirects: bool = True
    max_redirects: int = 10
    verify_ssl: bool = True
    http2: bool = True


ProgressCallback = Callable[[str, int], None]


@runtime_checkable
class ProtocolExecutor(Protocol):
    """Protocol boundary allowing HTTP now and GraphQL/WebSocket/gRPC later."""

    protocol: str

    def execute(
        self,
        execution_id: str,
        prepared: PreparedRequest,
        cancel_event: threading.Event,
        on_progress: Optional[ProgressCallback] = None,
    ) -> ExecutionResponse: ...


@runtime_checkable
class AuthProvider(Protocol):
    """Extensible authentication provider boundary."""

    auth_type: str

    def apply(
        self,
        auth: AuthConfig,
        prepared: PreparedRequest,
    ) -> None: ...


@runtime_checkable
class Importer(Protocol):
    """Extensible importer boundary for collection/environment/request specs."""

    format_id: str

    def can_handle(self, content: str) -> bool: ...

    def parse(self, content: str) -> dict[str, Any]: ...


@runtime_checkable
class Exporter(Protocol):
    """Extensible exporter boundary."""

    format_id: str

    def export(self, entity: Any, **options: Any) -> str: ...
