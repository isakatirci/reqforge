"""Thread-safe SQLite WAL database connection manager with user_version migrations."""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.models import utc_now_iso

SCHEMA_VERSION = 1

MIGRATION_V1_SQL = """
CREATE TABLE IF NOT EXISTS collections (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    auth_json TEXT NOT NULL DEFAULT '{"type":"noauth"}',
    variables_json TEXT NOT NULL DEFAULT '[]',
    pre_request_script TEXT NOT NULL DEFAULT '',
    test_script TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS folders (
    id TEXT PRIMARY KEY,
    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    parent_folder_id TEXT REFERENCES folders(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    auth_json TEXT NOT NULL DEFAULT '{"type":"inherit"}',
    variables_json TEXT NOT NULL DEFAULT '[]',
    pre_request_script TEXT NOT NULL DEFAULT '',
    test_script TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY,
    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    folder_id TEXT REFERENCES folders(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'GET',
    url TEXT NOT NULL DEFAULT '',
    params_json TEXT NOT NULL DEFAULT '[]',
    headers_json TEXT NOT NULL DEFAULT '[]',
    body_json TEXT NOT NULL DEFAULT '{"mode":"none"}',
    auth_json TEXT NOT NULL DEFAULT '{"type":"inherit"}',
    pre_request_script TEXT NOT NULL DEFAULT '',
    test_script TEXT NOT NULL DEFAULT '',
    settings_json TEXT NOT NULL DEFAULT '{}',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS environments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    variables_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS globals (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    variables_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS history (
    id TEXT PRIMARY KEY,
    request_id TEXT,
    method TEXT NOT NULL,
    url TEXT NOT NULL,
    resolved_url TEXT NOT NULL,
    status_code INTEGER,
    status_text TEXT NOT NULL DEFAULT '',
    elapsed_ms REAL NOT NULL DEFAULT 0,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    request_snapshot_json TEXT NOT NULL,
    response_meta_json TEXT NOT NULL,
    executed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_folders_collection ON folders(collection_id, parent_folder_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_requests_collection ON requests(collection_id, folder_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_history_executed_at ON history(executed_at DESC);
"""


def default_db_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ReqForge"
    base.mkdir(parents=True, exist_ok=True)
    return base / "reqforge.db"


class Database:
    """Thread-local SQLite WAL connection pool with serialized write transactions."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.RLock()
        self._conn_lock = threading.Lock()
        self._connections: list[sqlite3.Connection] = []
        self._closed = False
        self._migrate()

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            isolation_level=None,  # Explicit transactions for predictable WAL locking
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        with self._conn_lock:
            self._connections.append(conn)
        return conn

    def get_connection(self) -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError("Database is closed")
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._create_connection()
            self._local.conn = conn
        return conn

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        yield self.get_connection()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self._write_lock:
            conn = self.get_connection()
            in_nested = conn.in_transaction
            if not in_nested:
                conn.execute("BEGIN IMMEDIATE;")
            try:
                yield conn
                if not in_nested and conn.in_transaction:
                    conn.execute("COMMIT;")
            except Exception:
                if not in_nested and conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise

    def _migrate(self) -> None:
        try:
            with self.write() as conn:
                version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
                if version < 1:
                    for stmt in MIGRATION_V1_SQL.split(";"):
                        s = stmt.strip()
                        if s:
                            conn.execute(s + ";")
                    conn.execute(
                        "INSERT OR IGNORE INTO globals (id, variables_json, updated_at) VALUES (1, '[]', ?)",
                        (utc_now_iso(),),
                    )
                    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        with self._write_lock:
            self._closed = True
            with self._conn_lock:
                for conn in self._connections:
                    try:
                        conn.close()
                    except Exception:
                        pass
                self._connections.clear()
            if hasattr(self._local, "conn"):
                delattr(self._local, "conn")
