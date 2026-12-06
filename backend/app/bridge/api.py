"""Thread-safe PyWebView js_api facade orchestrating DB, HTTP execution, pm.* sandbox, and import/export."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import TypeAdapter, ValidationError

from app import __version__
from app.bridge.events import EventEmitter
from app.core.auth import apply_auth, fetch_oauth2_token, resolve_effective_auth
from app.core.models import (
    AuthConfig,
    CollectionModel,
    ConsoleLogEntry,
    EnvironmentModel,
    ExecutionResponse,
    FolderModel,
    HistoryItem,
    ImportPayload,
    MoveItemPayload,
    OAuth2TokenRequest,
    RequestModel,
    SendRequestPayload,
    TestAssertionResult,
    VariableItem,
)
from app.core.variables import VariableScopes
from app.db.repositories import WorkbenchRepository
from app.exporters.curl import CurlExporter
from app.exporters.postman import PostmanCollectionExporter, PostmanEnvironmentExporter
from app.http_engine.client_pool import HttpClientPool
from app.http_engine.executor import HttpProtocolExecutor, build_prepared_request
from app.importers.curl import CurlImporter
from app.importers.openapi import OpenApiImporter
from app.importers.postman import PostmanCollectionImporter, PostmanEnvironmentImporter
from app.scripting.sandbox import run_script

_VAR_LIST = TypeAdapter(list[VariableItem])


def _ok(data: Any) -> dict[str, Any]:
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    elif isinstance(data, list):
        data = [x.model_dump() if hasattr(x, "model_dump") else x for x in data]
    return {"ok": True, "data": data}


def _err(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


class BridgeAPI:
    """Typed RPC surface exposed to React as window.pywebview.api.*."""

    def __init__(
        self,
        repo: WorkbenchRepository,
        emitter: EventEmitter,
        max_workers: int = 8,
    ) -> None:
        self.repo = repo
        self.emitter = emitter
        self.client_pool = HttpClientPool(max_clients=16)
        self.http_executor = HttpProtocolExecutor(self.client_pool)
        self._importers = [
            PostmanCollectionImporter(),
            PostmanEnvironmentImporter(),
            OpenApiImporter(),
            CurlImporter(),
        ]
        self._col_exporter = PostmanCollectionExporter()
        self._env_exporter = PostmanEnvironmentExporter()
        self._curl_exporter = CurlExporter()

        self._window: Any = None
        self._window_lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="reqforge-worker")
        self._cancel_lock = threading.RLock()
        self._cancel_events: dict[str, threading.Event] = {}
        self._closed = False

    def attach_window(self, window: Any) -> None:
        with self._window_lock:
            self._window = window

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        with self._cancel_lock:
            for ev in self._cancel_events.values():
                ev.set()
            self._cancel_events.clear()
        self._pool.shutdown(wait=False, cancel_futures=True)
        self.client_pool.close_all()

    def _safe_call(self, fn: Callable[[], Any]) -> dict[str, Any]:
        try:
            return _ok(fn())
        except ValidationError as exc:
            return _err("validation_error", str(exc))
        except KeyError as exc:
            return _err("not_found", str(exc))
        except ValueError as exc:
            return _err("invalid_argument", str(exc))
        except Exception as exc:
            return _err("internal_error", str(exc))

    # ---- Health & Hydration ----
    def ping(self) -> dict[str, Any]:
        return _ok({"status": "pong", "version": __version__})

    def get_app_state(self) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.get_app_state())

    # ---- Collections ----
    def create_collection(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.create_collection(CollectionModel.model_validate(payload)))

    def update_collection(self, collection_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_collection(collection_id, patch))

    def delete_collection(self, collection_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: {"deleted": self.repo.delete_collection(collection_id)})

    def duplicate_collection(self, collection_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.duplicate_collection(collection_id))

    # ---- Folders ----
    def create_folder(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.create_folder(FolderModel.model_validate(payload)))

    def update_folder(self, folder_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_folder(folder_id, patch))

    def delete_folder(self, folder_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: {"deleted": self.repo.delete_folder(folder_id)})

    def duplicate_folder(self, folder_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.duplicate_folder(folder_id))

    def move_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(
            lambda: (self.repo.move_item(MoveItemPayload.model_validate(payload)), {"moved": True})[1]
        )

    # ---- Requests ----
    def create_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.create_request(RequestModel.model_validate(payload)))

    def update_request(self, request_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_request(request_id, patch))

    def delete_request(self, request_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: {"deleted": self.repo.delete_request(request_id)})

    def duplicate_request(self, request_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.duplicate_request(request_id))

    # ---- Variable Scope Helper ----
    def _build_scopes_and_ancestors(
        self,
        collection_id: Optional[str],
        folder_id: Optional[str],
        environment_id: Optional[str],
    ) -> tuple[VariableScopes, Optional[CollectionModel], list[FolderModel], Optional[str]]:
        col = self.repo.get_collection(collection_id) if collection_id else None
        folder_chain = self.repo.get_folder_chain(folder_id) if folder_id else []
        if col is None and folder_chain:
            col = self.repo.get_collection(folder_chain[0].collection_id)
        env_id = environment_id
        if env_id is None:
            env_id = self.repo.get_settings().active_environment_id
        env = self.repo.get_environment(env_id) if env_id else None
        globals_list = self.repo.get_globals()
        scopes = VariableScopes.from_models(
            globals_list=globals_list,
            collection_list=col.variables if col else None,
            folder_lists=[f.variables for f in folder_chain],
            env_list=env.variables if env else None,
        )
        return scopes, col, folder_chain, env.id if env else None

    def resolve_preview(
        self,
        text: str,
        collection_id: Optional[str] = None,
        folder_id: Optional[str] = None,
        environment_id: Optional[str] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            scopes, _, _, _ = self._build_scopes_and_ancestors(collection_id, folder_id, environment_id)
            return {"resolved": scopes.resolve(text), "variables": scopes.inspect_text(text)}

        return self._safe_call(_run)

    # ---- Request Execution Pipeline (Non-blocking Worker Pool) ----
    def send_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        def _dispatch() -> dict[str, Any]:
            parsed = SendRequestPayload.model_validate(payload)
            exec_id = parsed.execution_id
            cancel_event = threading.Event()
            with self._cancel_lock:
                self._cancel_events[exec_id] = cancel_event
            self._pool.submit(self._execute_request_worker, parsed, cancel_event)
            return {"execution_id": exec_id}

        return self._safe_call(_dispatch)

    def execute_request_sync(self, payload: SendRequestPayload, cancel_event: Optional[threading.Event] = None) -> ExecutionResponse:
        """Synchronous execution pipeline used by worker threads and direct integration tests."""
        ev = cancel_event or threading.Event()
        exec_id = payload.execution_id
        req = payload.request.model_copy(deep=True)
        collection_id = payload.collection_id or req.collection_id
        folder_id = payload.folder_id or req.folder_id
        all_logs: list[ConsoleLogEntry] = []
        all_tests: list[TestAssertionResult] = []

        def _on_log(entry: ConsoleLogEntry) -> None:
            all_logs.append(entry)
            self.emitter.emit("request:console", {"execution_id": exec_id, "entry": entry.model_dump()})

        def _on_progress(stage: str, bytes_received: int) -> None:
            self.emitter.emit(
                "request:progress",
                {"execution_id": exec_id, "stage": stage, "bytes_received": bytes_received},
            )

        self.emitter.emit("request:started", {"execution_id": exec_id})

        scopes, col, folder_chain, active_env_id = self._build_scopes_and_ancestors(
            collection_id, folder_id, payload.environment_id
        )

        # Stage 1: Pre-request scripts in Postman order: Collection -> Folders (top-down) -> Request
        pre_scripts: list[str] = []
        if col and col.pre_request_script.strip():
            pre_scripts.append(col.pre_request_script)
        for folder in folder_chain:
            if folder.pre_request_script.strip():
                pre_scripts.append(folder.pre_request_script)
        if req.pre_request_script.strip():
            pre_scripts.append(req.pre_request_script)

        for script in pre_scripts:
            if ev.is_set():
                return ExecutionResponse(execution_id=exec_id, cancelled=True, console_logs=all_logs)
            res = run_script(script, phase="pre-request", scopes=scopes, request=req, on_log=_on_log)
            all_tests.extend(res.tests)

        if ev.is_set():
            return ExecutionResponse(execution_id=exec_id, cancelled=True, console_logs=all_logs)

        # Stage 2: Variable interpolation & Auth injection
        try:
            prepared = build_prepared_request(req, scopes)
            effective_auth = resolve_effective_auth(req.auth, folder_chain, col.auth if col else None)
            apply_auth(effective_auth, scopes, prepared)
        except Exception as exc:
            resp = ExecutionResponse(
                execution_id=exec_id,
                error=f"{type(exc).__name__}: {exc}",
                console_logs=all_logs,
                test_results=all_tests,
            )
            self.emitter.emit("request:completed", {"execution_id": exec_id, "result": resp.model_dump()})
            return resp

        # Stage 3: HTTP Transport Execution
        resp = self.http_executor.execute(exec_id, prepared, ev, on_progress=_on_progress)
        resp.console_logs.extend(all_logs)
        resp.test_results.extend(all_tests)

        if resp.cancelled:
            self.emitter.emit("request:cancelled", {"execution_id": exec_id})
            return resp

        # Stage 4: Post-response scripts (Collection -> Folders -> Request) when a response arrived
        if resp.status_code is not None:
            post_scripts: list[str] = []
            if col and col.test_script.strip():
                post_scripts.append(col.test_script)
            for folder in folder_chain:
                if folder.test_script.strip():
                    post_scripts.append(folder.test_script)
            if req.test_script.strip():
                post_scripts.append(req.test_script)

            for script in post_scripts:
                if ev.is_set():
                    break
                sres = run_script(
                    script,
                    phase="post-response",
                    scopes=scopes,
                    request=req,
                    response=resp,
                    on_log=_on_log,
                )
                resp.test_results.extend(sres.tests)
                # Logs already streamed into all_logs; append newly captured logs into resp.console_logs
                resp.console_logs.extend(sres.logs)

        # Stage 5: Atomically persist mutated variables & record History
        changed = self.repo.apply_variable_mutations(
            environment_id=active_env_id,
            collection_id=col.id if col else None,
            env_ops=scopes.env_mutations,
            col_ops=scopes.collection_mutations,
            global_ops=scopes.global_mutations,
        )
        if any(changed.values()):
            self.emitter.emit(
                "state:variables_updated",
                {"environment_id": active_env_id, "collection_id": col.id if col else None},
            )

        history_item = HistoryItem(
            request_id=req.id,
            method=req.method,
            url=payload.request.url,
            resolved_url=resp.resolved_url or prepared.url,
            status_code=resp.status_code,
            status_text=resp.status_text,
            elapsed_ms=resp.timings.total_ms,
            size_bytes=resp.total_bytes,
            request_snapshot=payload.request.model_dump(),
            response_meta={
                "content_type": resp.content_type,
                "error": resp.error,
                "tests_passed": sum(1 for t in resp.test_results if t.passed),
                "tests_failed": sum(1 for t in resp.test_results if not t.passed),
            },
        )
        self.repo.add_history(history_item)
        self.emitter.emit("state:history_added", history_item.model_dump())
        self.emitter.emit("request:completed", {"execution_id": exec_id, "result": resp.model_dump()})
        return resp

    def _execute_request_worker(self, payload: SendRequestPayload, cancel_event: threading.Event) -> None:
        try:
            self.execute_request_sync(payload, cancel_event)
        except Exception as exc:
            self.emitter.emit("request:error", {"execution_id": payload.execution_id, "message": str(exc)})
        finally:
            with self._cancel_lock:
                self._cancel_events.pop(payload.execution_id, None)

    def cancel_request(self, execution_id: str) -> dict[str, Any]:
        with self._cancel_lock:
            ev = self._cancel_events.get(execution_id)
            if ev is not None:
                ev.set()
                return _ok({"cancelled": True})
        return _ok({"cancelled": False})

    def fetch_oauth2_token(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: fetch_oauth2_token(OAuth2TokenRequest.model_validate(payload)))

    # ---- Environments & Globals ----
    def create_environment(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.create_environment(EnvironmentModel.model_validate(payload)))

    def update_environment(self, env_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_environment(env_id, patch))

    def delete_environment(self, env_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: {"deleted": self.repo.delete_environment(env_id)})

    def duplicate_environment(self, env_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.duplicate_environment(env_id))

    def set_active_environment(self, env_id: Optional[str]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_settings({"active_environment_id": env_id}))

    def update_globals(self, variables: list[dict[str, Any]]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_globals(_VAR_LIST.validate_python(variables)))

    # ---- History & Settings ----
    def list_history(self, search: str = "", limit: int = 100, offset: int = 0) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.list_history(search=search, limit=limit, offset=offset))

    def delete_history_item(self, history_id: str) -> dict[str, Any]:
        return self._safe_call(lambda: {"deleted": self.repo.delete_history_item(history_id)})

    def clear_history(self) -> dict[str, Any]:
        return self._safe_call(lambda: {"deleted_count": self.repo.clear_history()})

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        return self._safe_call(lambda: self.repo.update_settings(patch))

    # ---- Import & Export ----
    def import_data(self, payload: dict[str, Any]) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            req = ImportPayload.model_validate(payload)
            importer = None
            if req.format == "auto":
                for cand in self._importers:
                    if cand.can_handle(req.content):
                        importer = cand
                        break
                if importer is None:
                    raise ValueError(
                        "Unable to auto-detect import format. Supported: Postman Collection v2.0/v2.1, Postman Environment, cURL, OpenAPI 3.0/3.1."
                    )
            else:
                for cand in self._importers:
                    if cand.format_id == req.format:
                        importer = cand
                        break
                if importer is None:
                    raise ValueError(f"Unsupported format: {req.format}")

            parsed = importer.parse(req.content)
            kind = parsed["kind"]
            if kind == "collection":
                col: CollectionModel = self.repo.create_collection(parsed["collection"])
                saved_folders = [self.repo.create_folder(f) for f in parsed.get("folders", [])]
                saved_reqs = [self.repo.create_request(r) for r in parsed.get("requests", [])]
                return {
                    "kind": "collection",
                    "collection": col.model_dump(),
                    "folders": [f.model_dump() for f in saved_folders],
                    "requests": [r.model_dump() for r in saved_reqs],
                    "warnings": parsed.get("warnings", []),
                }
            if kind == "environment":
                env: EnvironmentModel = self.repo.create_environment(parsed["environment"])
                return {
                    "kind": "environment",
                    "environment": env.model_dump(),
                    "warnings": parsed.get("warnings", []),
                }
            if kind == "request":
                req_model: RequestModel = parsed["request"]
                return {
                    "kind": "request",
                    "request": req_model.model_dump(),
                    "warnings": parsed.get("warnings", []),
                }
            raise ValueError(f"Unknown import result kind: {kind}")

        return self._safe_call(_run)

    def export_collection(self, collection_id: str, save_via_dialog: bool = False) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            col = self.repo.get_collection(collection_id)
            if not col:
                raise KeyError(f"Collection not found: {collection_id}")
            folders = self.repo.list_folders(collection_id)
            requests = self.repo.list_requests(collection_id)
            content = self._col_exporter.export(col, folders, requests)
            saved_path: Optional[str] = None
            cancelled = False
            if save_via_dialog:
                res = self.save_text_via_dialog(content, f"{col.name}.postman_collection.json")
                if res["ok"]:
                    saved_path = res["data"].get("path")
                    cancelled = bool(res["data"].get("cancelled"))
            return {"content": content, "saved_path": saved_path, "cancelled": cancelled}

        return self._safe_call(_run)

    def export_environment(self, env_id: str, save_via_dialog: bool = False) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            env = self.repo.get_environment(env_id)
            if not env:
                raise KeyError(f"Environment not found: {env_id}")
            content = self._env_exporter.export(env)
            saved_path: Optional[str] = None
            cancelled = False
            if save_via_dialog:
                res = self.save_text_via_dialog(content, f"{env.name}.postman_environment.json")
                if res["ok"]:
                    saved_path = res["data"].get("path")
                    cancelled = bool(res["data"].get("cancelled"))
            return {"content": content, "saved_path": saved_path, "cancelled": cancelled}

        return self._safe_call(_run)

    def export_request_curl(
        self,
        request_payload: dict[str, Any],
        resolve_vars: bool = False,
        collection_id: Optional[str] = None,
        folder_id: Optional[str] = None,
        environment_id: Optional[str] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            req = RequestModel.model_validate(request_payload)
            scopes, col, folder_chain, _ = self._build_scopes_and_ancestors(
                collection_id or req.collection_id,
                folder_id or req.folder_id,
                environment_id,
            )
            eff_auth = resolve_effective_auth(req.auth, folder_chain, col.auth if col else None)
            curl_str = self._curl_exporter.export(
                req,
                scopes=scopes,
                effective_auth=eff_auth,
                resolve_vars=resolve_vars,
            )
            return {"curl": curl_str}

        return self._safe_call(_run)

    # ---- Native File Dialogs ----
    def pick_file(self, title: str = "Select File", file_types: Optional[list[str]] = None) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with self._window_lock:
                window = self._window
            if window is None:
                raise RuntimeError("Native window not attached")
            import webview

            ft = tuple(file_types) if file_types else ("All files (*.*)",)
            res = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=ft)
            path = res[0] if res else None
            return {"path": path}

        return self._safe_call(_run)

    def read_file_via_dialog(self, title: str = "Import File", file_types: Optional[list[str]] = None) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with self._window_lock:
                window = self._window
            if window is None:
                raise RuntimeError("Native window not attached")
            import webview

            ft = tuple(file_types) if file_types else ("Spec/JSON/YAML (*.json;*.yaml;*.yml)", "All files (*.*)")
            res = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=ft)
            if not res:
                return {"cancelled": True, "path": None, "content": ""}
            p = Path(res[0])
            return {"cancelled": False, "path": str(p), "content": p.read_text(encoding="utf-8")}

        return self._safe_call(_run)

    def save_text_via_dialog(
        self,
        content: str,
        suggested_name: str = "export.json",
        file_types: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with self._window_lock:
                window = self._window
            if window is None:
                raise RuntimeError("Native window not attached")
            import webview

            ft = tuple(file_types) if file_types else ("JSON (*.json)", "All files (*.*)")
            res = window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename=suggested_name,
                file_types=ft,
            )
            if not res:
                return {"cancelled": True, "path": None}
            target = res[0] if isinstance(res, (list, tuple)) else str(res)
            Path(target).write_text(content, encoding="utf-8")
            return {"cancelled": False, "path": target}

        return self._safe_call(_run)

    def save_response_body(self, execution_id: str, suggested_name: str = "response.bin") -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            data = self.http_executor.get_cached_raw_body(execution_id)
            if data is None:
                raise KeyError("Response body is no longer cached in memory")
            with self._window_lock:
                window = self._window
            if window is None:
                raise RuntimeError("Native window not attached")
            import webview

            res = window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename=suggested_name,
                file_types=("All files (*.*)",),
            )
            if not res:
                return {"cancelled": True, "path": None}
            target = res[0] if isinstance(res, (list, tuple)) else str(res)
            Path(target).write_bytes(data)
            return {"cancelled": False, "path": target}

        return self._safe_call(_run)
