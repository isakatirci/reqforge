"""Thread-safe Python-to-JS push event emitter over PyWebView evaluate_js."""

from __future__ import annotations

import json
import threading
from typing import Any, Callable, Optional


class EventEmitter:
    """Safely dispatches structured events from worker threads into the WebView."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._window: Any = None
        self._listeners: list[Callable[[str, Any], None]] = []

    def attach_window(self, window: Any) -> None:
        with self._lock:
            self._window = window

    def detach_window(self) -> None:
        with self._lock:
            self._window = None

    def add_listener(self, listener: Callable[[str, Any], None]) -> None:
        with self._lock:
            self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[str, Any], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def emit(self, event_name: str, payload: Any) -> None:
        with self._lock:
            window = self._window
            listeners = list(self._listeners)

        for cb in listeners:
            try:
                cb(event_name, payload)
            except Exception:
                pass

        if window is None:
            return

        # Strict JSON escaping prevents JS injection or string-break issues.
        encoded_name = json.dumps(event_name)
        encoded_payload = json.dumps(payload, default=str, separators=(",", ":"))
        script = f"window.__reqforge_emit && window.__reqforge_emit({encoded_name}, {encoded_payload});"
        try:
            window.evaluate_js(script)
        except Exception:
            # Window may be closing or navigating; ignore transient WebView errors.
            pass
