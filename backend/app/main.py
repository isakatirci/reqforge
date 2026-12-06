"""PyWebView desktop shell entrypoint (Windows Edge WebView2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

import webview

from app.bridge.api import BridgeAPI
from app.bridge.events import EventEmitter
from app.db.database import Database
from app.db.repositories import WorkbenchRepository


def _frontend_dist_index() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "frontend" / "dist" / "index.html"
    # backend/app/main.py -> parents[2] is repo root
    return Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"


def _acquire_single_instance_lock() -> Optional[object]:
    """Windows named mutex preventing accidental duplicate instances when requested."""
    if sys.platform != "win32" or os.environ.get("REQFORGE_ALLOW_MULTI") == "1":
        return None
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, "Global\\ReqForgeDesktopSingleInstanceMutex")
        # ERROR_ALREADY_EXISTS = 183
        if kernel32.GetLastError() == 183:
            kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return None


def _release_single_instance_lock(handle: Optional[object]) -> None:
    if handle is None or sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        pass


def create_app(db_path: Optional[str | Path] = None) -> tuple[Database, WorkbenchRepository, EventEmitter, BridgeAPI]:
    db = Database(db_path=db_path)
    repo = WorkbenchRepository(db)
    emitter = EventEmitter()
    api = BridgeAPI(repo=repo, emitter=emitter)
    return db, repo, emitter, api


def run_desktop(
    db_path: Optional[str | Path] = None,
    url: Optional[str] = None,
    debug: Optional[bool] = None,
    on_loaded: Optional[object] = None,
) -> None:
    mutex = _acquire_single_instance_lock()
    db, _repo, emitter, api = create_app(db_path=db_path)

    def _cleanup() -> None:
        emitter.detach_window()
        api.shutdown()
        db.close()
        _release_single_instance_lock(mutex)

    try:
        app_env = os.environ.get("APP_ENV", "prod").lower()
        is_dev = app_env == "dev"
        target_url = url
        if target_url is None:
            if is_dev:
                target_url = os.environ.get("VITE_DEV_URL", "http://127.0.0.1:5173")
            else:
                dist_index = _frontend_dist_index()
                if not dist_index.exists():
                    raise FileNotFoundError(
                        f"Frontend build not found at {dist_index}. Run 'npm run build' in frontend/ first."
                    )
                target_url = str(dist_index)

        window = webview.create_window(
            title="ReqForge — Local API Client",
            url=target_url,
            js_api=api,
            width=1420,
            height=900,
            min_size=(960, 620),
            background_color="#0f1117",
        )
        emitter.attach_window(window)
        api.attach_window(window)
        window.events.closed += _cleanup

        webview.start(
            func=on_loaded if callable(on_loaded) else None,
            args=(window,) if callable(on_loaded) else (),
            gui="edgechromium" if sys.platform == "win32" else None,
            http_server=not is_dev and url is None,
            debug=is_dev if debug is None else debug,
        )
    finally:
        _cleanup()


if __name__ == "__main__":
    run_desktop()
