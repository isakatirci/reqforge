"""Thread-safe LRU pool of httpx.Client instances keyed by transport config."""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class ClientPoolKey:
    verify_ssl: bool
    http2: bool
    follow_redirects: bool
    max_redirects: int


class HttpClientPool:
    """Reuses httpx.Client connection pools safely across worker threads with LRU eviction."""

    def __init__(self, max_clients: int = 16) -> None:
        self._max_clients = max(1, max_clients)
        self._lock = threading.RLock()
        self._pool: OrderedDict[ClientPoolKey, httpx.Client] = OrderedDict()
        self._closed = False

    def get(
        self,
        *,
        verify_ssl: bool,
        http2: bool,
        follow_redirects: bool,
        max_redirects: int,
    ) -> httpx.Client:
        key = ClientPoolKey(
            verify_ssl=verify_ssl,
            http2=http2,
            follow_redirects=follow_redirects,
            max_redirects=max_redirects,
        )
        with self._lock:
            if self._closed:
                raise RuntimeError("HttpClientPool is closed")
            client = self._pool.get(key)
            if client is not None and not client.is_closed:
                self._pool.move_to_end(key)
                return client

            client = httpx.Client(
                verify=verify_ssl,
                http2=http2,
                follow_redirects=follow_redirects,
                max_redirects=max_redirects,
                limits=httpx.Limits(
                    max_connections=100,
                    max_keepalive_connections=20,
                    keepalive_expiry=30.0,
                ),
            )
            self._pool[key] = client
            self._pool.move_to_end(key)

            # Evict least-recently-used client when over capacity.
            while len(self._pool) > self._max_clients:
                _, evicted = self._pool.popitem(last=False)
                # shortcut: close evicted client immediately; in-flight pooled calls rarely hit >16 distinct transport configs
                try:
                    evicted.close()
                except Exception:
                    pass
            return client

    def close_all(self) -> None:
        with self._lock:
            self._closed = True
            for client in self._pool.values():
                try:
                    client.close()
                except Exception:
                    pass
            self._pool.clear()
