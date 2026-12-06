"""Thread-safe CRUD repositories over SQLite WAL."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from pydantic import TypeAdapter

from app.core.models import (
    AppSettings,
    AppState,
    AuthConfig,
    CollectionModel,
    EnvironmentModel,
    FolderModel,
    HistoryItem,
    KeyValueRow,
    MoveItemPayload,
    RequestBody,
    RequestModel,
    RequestSettings,
    VariableItem,
    new_id,
    utc_now_iso,
)
from app.db.database import Database

_KV_LIST = TypeAdapter(list[KeyValueRow])
_VAR_LIST = TypeAdapter(list[VariableItem])


def _dumps(model_or_list: Any) -> str:
    if isinstance(model_or_list, list):
        return json.dumps(
            [item.model_dump() if hasattr(item, "model_dump") else item for item in model_or_list],
            separators=(",", ":"),
        )
    if hasattr(model_or_list, "model_dump"):
        return json.dumps(model_or_list.model_dump(), separators=(",", ":"))
    return json.dumps(model_or_list, separators=(",", ":"))


class WorkbenchRepository:
    """Unified thread-safe persistence layer for ReqForge entities."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # ---- Hydrate Full App State ----
    def get_app_state(self, history_limit: int = 100) -> AppState:
        with self.db.read() as conn:
            return AppState(
                collections=self._list_collections(conn),
                folders=self._list_folders(conn),
                requests=self._list_requests(conn),
                environments=self._list_environments(conn),
                globals=self._get_globals(conn),
                history=self._list_history(conn, search="", limit=history_limit, offset=0),
                settings=self._get_settings(conn),
            )

    # ---- Row Mappers ----
    @staticmethod
    def _row_to_collection(row: sqlite3.Row) -> CollectionModel:
        return CollectionModel(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            auth=AuthConfig.model_validate_json(row["auth_json"]),
            variables=_VAR_LIST.validate_json(row["variables_json"]),
            pre_request_script=row["pre_request_script"],
            test_script=row["test_script"],
            sort_order=row["sort_order"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_folder(row: sqlite3.Row) -> FolderModel:
        return FolderModel(
            id=row["id"],
            collection_id=row["collection_id"],
            parent_folder_id=row["parent_folder_id"],
            name=row["name"],
            description=row["description"],
            auth=AuthConfig.model_validate_json(row["auth_json"]),
            variables=_VAR_LIST.validate_json(row["variables_json"]),
            pre_request_script=row["pre_request_script"],
            test_script=row["test_script"],
            sort_order=row["sort_order"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_request(row: sqlite3.Row) -> RequestModel:
        return RequestModel(
            id=row["id"],
            collection_id=row["collection_id"],
            folder_id=row["folder_id"],
            name=row["name"],
            method=row["method"],
            url=row["url"],
            params=_KV_LIST.validate_json(row["params_json"]),
            headers=_KV_LIST.validate_json(row["headers_json"]),
            body=RequestBody.model_validate_json(row["body_json"]),
            auth=AuthConfig.model_validate_json(row["auth_json"]),
            pre_request_script=row["pre_request_script"],
            test_script=row["test_script"],
            settings=RequestSettings.model_validate_json(row["settings_json"]),
            sort_order=row["sort_order"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_environment(row: sqlite3.Row) -> EnvironmentModel:
        return EnvironmentModel(
            id=row["id"],
            name=row["name"],
            variables=_VAR_LIST.validate_json(row["variables_json"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_history(row: sqlite3.Row) -> HistoryItem:
        return HistoryItem(
            id=row["id"],
            request_id=row["request_id"],
            method=row["method"],
            url=row["url"],
            resolved_url=row["resolved_url"],
            status_code=row["status_code"],
            status_text=row["status_text"],
            elapsed_ms=row["elapsed_ms"],
            size_bytes=row["size_bytes"],
            request_snapshot=json.loads(row["request_snapshot_json"]),
            response_meta=json.loads(row["response_meta_json"]),
            executed_at=row["executed_at"],
        )

    # ---- Collections ----
    def _list_collections(self, conn: sqlite3.Connection) -> list[CollectionModel]:
        rows = conn.execute("SELECT * FROM collections ORDER BY sort_order ASC, created_at ASC").fetchall()
        return [self._row_to_collection(r) for r in rows]

    def list_collections(self) -> list[CollectionModel]:
        with self.db.read() as conn:
            return self._list_collections(conn)

    def get_collection(self, collection_id: str) -> Optional[CollectionModel]:
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM collections WHERE id = ?", (collection_id,)).fetchone()
            return self._row_to_collection(row) if row else None

    def create_collection(self, col: CollectionModel) -> CollectionModel:
        now = utc_now_iso()
        col.created_at = col.created_at or now
        col.updated_at = now
        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO collections
                (id, name, description, auth_json, variables_json, pre_request_script, test_script, sort_order, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    col.id,
                    col.name,
                    col.description,
                    _dumps(col.auth),
                    _dumps(col.variables),
                    col.pre_request_script,
                    col.test_script,
                    col.sort_order,
                    col.created_at,
                    col.updated_at,
                ),
            )
        return col

    def update_collection(self, collection_id: str, patch: dict[str, Any]) -> CollectionModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM collections WHERE id = ?", (collection_id,)).fetchone()
            if not row:
                raise KeyError(f"Collection not found: {collection_id}")
            current = self._row_to_collection(row)
            merged = current.model_dump()
            merged.update({k: v for k, v in patch.items() if k != "id"})
            merged["updated_at"] = utc_now_iso()
            updated = CollectionModel.model_validate(merged)
            conn.execute(
                """
                UPDATE collections SET
                    name = ?, description = ?, auth_json = ?, variables_json = ?,
                    pre_request_script = ?, test_script = ?, sort_order = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    updated.name,
                    updated.description,
                    _dumps(updated.auth),
                    _dumps(updated.variables),
                    updated.pre_request_script,
                    updated.test_script,
                    updated.sort_order,
                    updated.updated_at,
                    collection_id,
                ),
            )
            return updated

    def delete_collection(self, collection_id: str) -> bool:
        with self.db.write() as conn:
            cur = conn.execute("DELETE FROM collections WHERE id = ?", (collection_id,))
            return cur.rowcount > 0

    def duplicate_collection(self, collection_id: str) -> CollectionModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM collections WHERE id = ?", (collection_id,)).fetchone()
            if not row:
                raise KeyError(f"Collection not found: {collection_id}")
            orig = self._row_to_collection(row)
            now = utc_now_iso()
            new_col = orig.model_copy(
                update={"id": new_id(), "name": f"{orig.name} Copy", "created_at": now, "updated_at": now}
            )
            conn.execute(
                """
                INSERT INTO collections
                (id, name, description, auth_json, variables_json, pre_request_script, test_script, sort_order, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_col.id,
                    new_col.name,
                    new_col.description,
                    _dumps(new_col.auth),
                    _dumps(new_col.variables),
                    new_col.pre_request_script,
                    new_col.test_script,
                    new_col.sort_order + 1,
                    new_col.created_at,
                    new_col.updated_at,
                ),
            )
            folder_rows = conn.execute(
                "SELECT * FROM folders WHERE collection_id = ? ORDER BY sort_order ASC", (collection_id,)
            ).fetchall()
            folders = [self._row_to_folder(r) for r in folder_rows]
            folder_id_map: dict[str, str] = {f.id: new_id() for f in folders}
            # Insert parents before children using topological ordering
            inserted: set[str] = set()
            remaining = list(folders)
            while remaining:
                progressed = False
                for f in list(remaining):
                    if f.parent_folder_id is None or f.parent_folder_id in inserted:
                        nf = f.model_copy(
                            update={
                                "id": folder_id_map[f.id],
                                "collection_id": new_col.id,
                                "parent_folder_id": folder_id_map.get(f.parent_folder_id)
                                if f.parent_folder_id
                                else None,
                                "created_at": now,
                                "updated_at": now,
                            }
                        )
                        conn.execute(
                            """
                            INSERT INTO folders
                            (id, collection_id, parent_folder_id, name, description, auth_json, variables_json, pre_request_script, test_script, sort_order, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                nf.id,
                                nf.collection_id,
                                nf.parent_folder_id,
                                nf.name,
                                nf.description,
                                _dumps(nf.auth),
                                _dumps(nf.variables),
                                nf.pre_request_script,
                                nf.test_script,
                                nf.sort_order,
                                nf.created_at,
                                nf.updated_at,
                            ),
                        )
                        inserted.add(f.id)
                        remaining.remove(f)
                        progressed = True
                if not progressed:
                    break
            req_rows = conn.execute(
                "SELECT * FROM requests WHERE collection_id = ? ORDER BY sort_order ASC", (collection_id,)
            ).fetchall()
            for rr in req_rows:
                req = self._row_to_request(rr)
                nr = req.model_copy(
                    update={
                        "id": new_id(),
                        "collection_id": new_col.id,
                        "folder_id": folder_id_map.get(req.folder_id) if req.folder_id else None,
                        "created_at": now,
                        "updated_at": now,
                    }
                )
                self._insert_request(conn, nr)
            return new_col

    # ---- Folders ----
    def _list_folders(self, conn: sqlite3.Connection) -> list[FolderModel]:
        rows = conn.execute("SELECT * FROM folders ORDER BY sort_order ASC, created_at ASC").fetchall()
        return [self._row_to_folder(r) for r in rows]

    def list_folders(self, collection_id: Optional[str] = None) -> list[FolderModel]:
        with self.db.read() as conn:
            if collection_id is None:
                return self._list_folders(conn)
            rows = conn.execute(
                "SELECT * FROM folders WHERE collection_id = ? ORDER BY sort_order ASC, created_at ASC",
                (collection_id,),
            ).fetchall()
            return [self._row_to_folder(r) for r in rows]

    def get_folder(self, folder_id: str) -> Optional[FolderModel]:
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
            return self._row_to_folder(row) if row else None

    def get_folder_chain(self, folder_id: Optional[str]) -> list[FolderModel]:
        """Return ancestor folders ordered top-down (root folder -> leaf folder)."""
        if not folder_id:
            return []
        chain: list[FolderModel] = []
        seen: set[str] = set()
        with self.db.read() as conn:
            cur_id: Optional[str] = folder_id
            while cur_id and cur_id not in seen:
                seen.add(cur_id)
                row = conn.execute("SELECT * FROM folders WHERE id = ?", (cur_id,)).fetchone()
                if not row:
                    break
                f = self._row_to_folder(row)
                chain.append(f)
                cur_id = f.parent_folder_id
        chain.reverse()
        return chain

    def create_folder(self, folder: FolderModel) -> FolderModel:
        now = utc_now_iso()
        folder.created_at = folder.created_at or now
        folder.updated_at = now
        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO folders
                (id, collection_id, parent_folder_id, name, description, auth_json, variables_json, pre_request_script, test_script, sort_order, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    folder.id,
                    folder.collection_id,
                    folder.parent_folder_id,
                    folder.name,
                    folder.description,
                    _dumps(folder.auth),
                    _dumps(folder.variables),
                    folder.pre_request_script,
                    folder.test_script,
                    folder.sort_order,
                    folder.created_at,
                    folder.updated_at,
                ),
            )
        return folder

    def update_folder(self, folder_id: str, patch: dict[str, Any]) -> FolderModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
            if not row:
                raise KeyError(f"Folder not found: {folder_id}")
            merged = self._row_to_folder(row).model_dump()
            merged.update({k: v for k, v in patch.items() if k != "id"})
            merged["updated_at"] = utc_now_iso()
            updated = FolderModel.model_validate(merged)
            conn.execute(
                """
                UPDATE folders SET
                    collection_id = ?, parent_folder_id = ?, name = ?, description = ?,
                    auth_json = ?, variables_json = ?, pre_request_script = ?, test_script = ?,
                    sort_order = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    updated.collection_id,
                    updated.parent_folder_id,
                    updated.name,
                    updated.description,
                    _dumps(updated.auth),
                    _dumps(updated.variables),
                    updated.pre_request_script,
                    updated.test_script,
                    updated.sort_order,
                    updated.updated_at,
                    folder_id,
                ),
            )
            return updated

    def delete_folder(self, folder_id: str) -> bool:
        with self.db.write() as conn:
            cur = conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
            return cur.rowcount > 0

    def duplicate_folder(self, folder_id: str) -> FolderModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
            if not row:
                raise KeyError(f"Folder not found: {folder_id}")
            root = self._row_to_folder(row)
            now = utc_now_iso()
            all_folders = [
                self._row_to_folder(r)
                for r in conn.execute("SELECT * FROM folders WHERE collection_id = ?", (root.collection_id,)).fetchall()
            ]
            children_map: dict[Optional[str], list[FolderModel]] = {}
            for f in all_folders:
                children_map.setdefault(f.parent_folder_id, []).append(f)

            id_map: dict[str, str] = {}

            def clone_subtree(orig_f: FolderModel, new_parent: Optional[str], rename: bool) -> FolderModel:
                cloned = orig_f.model_copy(
                    update={
                        "id": new_id(),
                        "parent_folder_id": new_parent,
                        "name": f"{orig_f.name} Copy" if rename else orig_f.name,
                        "created_at": now,
                        "updated_at": now,
                    }
                )
                id_map[orig_f.id] = cloned.id
                conn.execute(
                    """
                    INSERT INTO folders
                    (id, collection_id, parent_folder_id, name, description, auth_json, variables_json, pre_request_script, test_script, sort_order, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cloned.id,
                        cloned.collection_id,
                        cloned.parent_folder_id,
                        cloned.name,
                        cloned.description,
                        _dumps(cloned.auth),
                        _dumps(cloned.variables),
                        cloned.pre_request_script,
                        cloned.test_script,
                        cloned.sort_order + (1 if rename else 0),
                        cloned.created_at,
                        cloned.updated_at,
                    ),
                )
                for child in children_map.get(orig_f.id, []):
                    clone_subtree(child, cloned.id, False)
                return cloned

            new_root = clone_subtree(root, root.parent_folder_id, True)
            for orig_fid, new_fid in id_map.items():
                req_rows = conn.execute("SELECT * FROM requests WHERE folder_id = ?", (orig_fid,)).fetchall()
                for rr in req_rows:
                    req = self._row_to_request(rr)
                    self._insert_request(
                        conn,
                        req.model_copy(update={"id": new_id(), "folder_id": new_fid, "created_at": now, "updated_at": now}),
                    )
            return new_root

    # ---- Requests ----
    def _insert_request(self, conn: sqlite3.Connection, req: RequestModel) -> None:
        conn.execute(
            """
            INSERT INTO requests
            (id, collection_id, folder_id, name, method, url, params_json, headers_json, body_json, auth_json, pre_request_script, test_script, settings_json, sort_order, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.id,
                req.collection_id,
                req.folder_id,
                req.name,
                req.method,
                req.url,
                _dumps(req.params),
                _dumps(req.headers),
                _dumps(req.body),
                _dumps(req.auth),
                req.pre_request_script,
                req.test_script,
                _dumps(req.settings),
                req.sort_order,
                req.created_at,
                req.updated_at,
            ),
        )

    def _list_requests(self, conn: sqlite3.Connection) -> list[RequestModel]:
        rows = conn.execute("SELECT * FROM requests ORDER BY sort_order ASC, created_at ASC").fetchall()
        return [self._row_to_request(r) for r in rows]

    def list_requests(self, collection_id: Optional[str] = None) -> list[RequestModel]:
        with self.db.read() as conn:
            if collection_id is None:
                return self._list_requests(conn)
            rows = conn.execute(
                "SELECT * FROM requests WHERE collection_id = ? ORDER BY sort_order ASC, created_at ASC",
                (collection_id,),
            ).fetchall()
            return [self._row_to_request(r) for r in rows]

    def get_request(self, request_id: str) -> Optional[RequestModel]:
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
            return self._row_to_request(row) if row else None

    def create_request(self, req: RequestModel) -> RequestModel:
        if not req.collection_id:
            raise ValueError("Request requires a collection_id to be saved")
        now = utc_now_iso()
        req.created_at = req.created_at or now
        req.updated_at = now
        with self.db.write() as conn:
            self._insert_request(conn, req)
        return req

    def update_request(self, request_id: str, patch: dict[str, Any]) -> RequestModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not row:
                raise KeyError(f"Request not found: {request_id}")
            merged = self._row_to_request(row).model_dump()
            merged.update({k: v for k, v in patch.items() if k != "id"})
            merged["updated_at"] = utc_now_iso()
            updated = RequestModel.model_validate(merged)
            conn.execute(
                """
                UPDATE requests SET
                    collection_id = ?, folder_id = ?, name = ?, method = ?, url = ?,
                    params_json = ?, headers_json = ?, body_json = ?, auth_json = ?,
                    pre_request_script = ?, test_script = ?, settings_json = ?,
                    sort_order = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    updated.collection_id,
                    updated.folder_id,
                    updated.name,
                    updated.method,
                    updated.url,
                    _dumps(updated.params),
                    _dumps(updated.headers),
                    _dumps(updated.body),
                    _dumps(updated.auth),
                    updated.pre_request_script,
                    updated.test_script,
                    _dumps(updated.settings),
                    updated.sort_order,
                    updated.updated_at,
                    request_id,
                ),
            )
            return updated

    def delete_request(self, request_id: str) -> bool:
        with self.db.write() as conn:
            cur = conn.execute("DELETE FROM requests WHERE id = ?", (request_id,))
            return cur.rowcount > 0

    def duplicate_request(self, request_id: str) -> RequestModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not row:
                raise KeyError(f"Request not found: {request_id}")
            orig = self._row_to_request(row)
            now = utc_now_iso()
            cloned = orig.model_copy(
                update={
                    "id": new_id(),
                    "name": f"{orig.name} Copy",
                    "sort_order": orig.sort_order + 1,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            self._insert_request(conn, cloned)
            return cloned

    def move_item(self, payload: MoveItemPayload) -> None:
        now = utc_now_iso()
        with self.db.write() as conn:
            if payload.item_type == "request":
                cur = conn.execute(
                    "UPDATE requests SET collection_id = ?, folder_id = ?, sort_order = ?, updated_at = ? WHERE id = ?",
                    (payload.target_collection_id, payload.target_folder_id, payload.sort_order, now, payload.item_id),
                )
                if cur.rowcount == 0:
                    raise KeyError(f"Request not found: {payload.item_id}")
            else:
                if payload.target_folder_id == payload.item_id:
                    raise ValueError("Cannot move a folder inside itself")
                # Prevent moving folder into one of its descendants
                anc = payload.target_folder_id
                while anc:
                    if anc == payload.item_id:
                        raise ValueError("Cannot move a folder into its own descendant")
                    r = conn.execute("SELECT parent_folder_id FROM folders WHERE id = ?", (anc,)).fetchone()
                    anc = r["parent_folder_id"] if r else None
                cur = conn.execute(
                    "UPDATE folders SET collection_id = ?, parent_folder_id = ?, sort_order = ?, updated_at = ? WHERE id = ?",
                    (payload.target_collection_id, payload.target_folder_id, payload.sort_order, now, payload.item_id),
                )
                if cur.rowcount == 0:
                    raise KeyError(f"Folder not found: {payload.item_id}")

    # ---- Environments & Globals ----
    def _list_environments(self, conn: sqlite3.Connection) -> list[EnvironmentModel]:
        rows = conn.execute("SELECT * FROM environments ORDER BY created_at ASC").fetchall()
        return [self._row_to_environment(r) for r in rows]

    def list_environments(self) -> list[EnvironmentModel]:
        with self.db.read() as conn:
            return self._list_environments(conn)

    def get_environment(self, env_id: str) -> Optional[EnvironmentModel]:
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM environments WHERE id = ?", (env_id,)).fetchone()
            return self._row_to_environment(row) if row else None

    def create_environment(self, env: EnvironmentModel) -> EnvironmentModel:
        now = utc_now_iso()
        env.created_at = env.created_at or now
        env.updated_at = now
        with self.db.write() as conn:
            conn.execute(
                "INSERT INTO environments (id, name, variables_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (env.id, env.name, _dumps(env.variables), env.created_at, env.updated_at),
            )
        return env

    def update_environment(self, env_id: str, patch: dict[str, Any]) -> EnvironmentModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM environments WHERE id = ?", (env_id,)).fetchone()
            if not row:
                raise KeyError(f"Environment not found: {env_id}")
            merged = self._row_to_environment(row).model_dump()
            merged.update({k: v for k, v in patch.items() if k != "id"})
            merged["updated_at"] = utc_now_iso()
            updated = EnvironmentModel.model_validate(merged)
            conn.execute(
                "UPDATE environments SET name = ?, variables_json = ?, updated_at = ? WHERE id = ?",
                (updated.name, _dumps(updated.variables), updated.updated_at, env_id),
            )
            return updated

    def delete_environment(self, env_id: str) -> bool:
        with self.db.write() as conn:
            cur = conn.execute("DELETE FROM environments WHERE id = ?", (env_id,))
            settings = self._get_settings(conn)
            if settings.active_environment_id == env_id:
                settings.active_environment_id = None
                self._save_settings(conn, settings)
            return cur.rowcount > 0

    def duplicate_environment(self, env_id: str) -> EnvironmentModel:
        with self.db.write() as conn:
            row = conn.execute("SELECT * FROM environments WHERE id = ?", (env_id,)).fetchone()
            if not row:
                raise KeyError(f"Environment not found: {env_id}")
            orig = self._row_to_environment(row)
            now = utc_now_iso()
            cloned = orig.model_copy(
                update={"id": new_id(), "name": f"{orig.name} Copy", "created_at": now, "updated_at": now}
            )
            conn.execute(
                "INSERT INTO environments (id, name, variables_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (cloned.id, cloned.name, _dumps(cloned.variables), cloned.created_at, cloned.updated_at),
            )
            return cloned

    def _get_globals(self, conn: sqlite3.Connection) -> list[VariableItem]:
        row = conn.execute("SELECT variables_json FROM globals WHERE id = 1").fetchone()
        return _VAR_LIST.validate_json(row["variables_json"]) if row else []

    def get_globals(self) -> list[VariableItem]:
        with self.db.read() as conn:
            return self._get_globals(conn)

    def update_globals(self, variables: list[VariableItem]) -> list[VariableItem]:
        now = utc_now_iso()
        with self.db.write() as conn:
            conn.execute(
                "INSERT INTO globals (id, variables_json, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET variables_json = excluded.variables_json, updated_at = excluded.updated_at",
                (_dumps(variables), now),
            )
        return variables

    def apply_variable_mutations(
        self,
        environment_id: Optional[str],
        collection_id: Optional[str],
        env_ops: dict[str, Optional[str]],
        col_ops: dict[str, Optional[str]],
        global_ops: dict[str, Optional[str]],
    ) -> dict[str, bool]:
        """Atomically persist script variable set/unset mutations back to SQLite."""
        changed = {"environment": False, "collection": False, "globals": False}
        if not env_ops and not col_ops and not global_ops:
            return changed

        def _merge(items: list[VariableItem], ops: dict[str, Optional[str]]) -> list[VariableItem]:
            by_key: dict[str, VariableItem] = {v.key: v for v in items}
            order = [v.key for v in items]
            for k, val in ops.items():
                if val is None:
                    by_key.pop(k, None)
                    if k in order:
                        order.remove(k)
                else:
                    if k in by_key:
                        by_key[k].current_value = str(val)
                        by_key[k].enabled = True
                    else:
                        by_key[k] = VariableItem(key=k, initial_value=str(val), current_value=str(val), enabled=True)
                        order.append(k)
            return [by_key[k] for k in order if k in by_key]

        now = utc_now_iso()
        with self.db.write() as conn:
            if environment_id and env_ops:
                row = conn.execute("SELECT * FROM environments WHERE id = ?", (environment_id,)).fetchone()
                if row:
                    env = self._row_to_environment(row)
                    merged = _merge(env.variables, env_ops)
                    conn.execute(
                        "UPDATE environments SET variables_json = ?, updated_at = ? WHERE id = ?",
                        (_dumps(merged), now, environment_id),
                    )
                    changed["environment"] = True
            if collection_id and col_ops:
                row = conn.execute("SELECT * FROM collections WHERE id = ?", (collection_id,)).fetchone()
                if row:
                    col = self._row_to_collection(row)
                    merged = _merge(col.variables, col_ops)
                    conn.execute(
                        "UPDATE collections SET variables_json = ?, updated_at = ? WHERE id = ?",
                        (_dumps(merged), now, collection_id),
                    )
                    changed["collection"] = True
            if global_ops:
                cur_globals = self._get_globals(conn)
                merged = _merge(cur_globals, global_ops)
                conn.execute(
                    "UPDATE globals SET variables_json = ?, updated_at = ? WHERE id = 1",
                    (_dumps(merged), now),
                )
                changed["globals"] = True
        return changed

    # ---- History ----
    def add_history(self, item: HistoryItem) -> HistoryItem:
        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO history
                (id, request_id, method, url, resolved_url, status_code, status_text, elapsed_ms, size_bytes, request_snapshot_json, response_meta_json, executed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.id,
                    item.request_id,
                    item.method,
                    item.url,
                    item.resolved_url,
                    item.status_code,
                    item.status_text,
                    item.elapsed_ms,
                    item.size_bytes,
                    json.dumps(item.request_snapshot, separators=(",", ":")),
                    json.dumps(item.response_meta, separators=(",", ":")),
                    item.executed_at,
                ),
            )
        return item

    def _list_history(self, conn: sqlite3.Connection, search: str, limit: int, offset: int) -> list[HistoryItem]:
        if search:
            like = f"%{search}%"
            rows = conn.execute(
                "SELECT * FROM history WHERE url LIKE ? OR resolved_url LIKE ? OR method LIKE ? "
                "ORDER BY executed_at DESC LIMIT ? OFFSET ?",
                (like, like, like, limit, offset),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM history ORDER BY executed_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [self._row_to_history(r) for r in rows]

    def list_history(self, search: str = "", limit: int = 100, offset: int = 0) -> list[HistoryItem]:
        with self.db.read() as conn:
            return self._list_history(conn, search, limit, offset)

    def delete_history_item(self, history_id: str) -> bool:
        with self.db.write() as conn:
            cur = conn.execute("DELETE FROM history WHERE id = ?", (history_id,))
            return cur.rowcount > 0

    def clear_history(self) -> int:
        with self.db.write() as conn:
            cur = conn.execute("DELETE FROM history")
            return cur.rowcount

    # ---- Settings ----
    def _get_settings(self, conn: sqlite3.Connection) -> AppSettings:
        row = conn.execute("SELECT value_json FROM settings WHERE key = 'app_settings'").fetchone()
        if not row:
            return AppSettings()
        return AppSettings.model_validate_json(row["value_json"])

    def _save_settings(self, conn: sqlite3.Connection, settings: AppSettings) -> None:
        conn.execute(
            "INSERT INTO settings (key, value_json, updated_at) VALUES ('app_settings', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
            (_dumps(settings), utc_now_iso()),
        )

    def get_settings(self) -> AppSettings:
        with self.db.read() as conn:
            return self._get_settings(conn)

    def update_settings(self, patch: dict[str, Any]) -> AppSettings:
        with self.db.write() as conn:
            cur = self._get_settings(conn).model_dump()
            cur.update(patch)
            updated = AppSettings.model_validate(cur)
            self._save_settings(conn, updated)
            return updated
