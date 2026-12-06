# Architecture Specification — ReqForge (Clean-Room Local-First API Client)

> **Clean-Room Notice:** This specification documents architectural facts statically observed in the locally installed Postman Desktop `12.39.6` Electron archive using **REA (`rea-agents@6.9.0`)**, followed by a 100% original clean-room design in **Python 3.12 + PyWebView + React + TypeScript + SQLite**. Zero proprietary source code, bundled assets, trademarks, cloud auth flows, or telemetry endpoints are copied or replicated.

---

## 1. REA Investigation Summary & Evidence Index

**Target Artifact:** `%LOCALAPPDATA%\Postman\app-12.39.6\resources\app.asar`  
**SHA-256:** `dcf8a2c105f9db2aca345e98ea6381ea994f6867a8ede82e01920a9775870a22` (129,274,625 bytes; 734 total occurrences / 674 unique artifact nodes; 462 relevant files; 415 JS sources).

*(Note: REA MCP server was not registered in `mcp_config.json`; all analyses were executed directly via the identical `rea-agents@6.9.0` CLI workflow engine producing authenticated REA Evidence objects.)*

| Pass / Operation | Scope | REA Evidence ID | Coverage / Key Output |
|---|---|---|---|
| Prior Unscoped Run (`rea-postman.json`) | Whole `app.asar` (timed out at 300s) | `ev_b7bab886a1b6c3b4aab5e7b19e31680808887494bc4a78090445859d18a74e1b` (Summary: `ev_f6edbbd2c90ab622b8597aef8cf626fa101680762c9a741157028687f3f463e9`) | 131/415 JS parsed; OOM on `AgentWorker.js`, alias explosion on `ExecutionProcess.js` & `ProxyNodeProcess.js` |
| Artifact Inspection (`inspect-artifact` → `inventory_artifact`) | Complete `app.asar` inventory | `ev_ae66da3b0e75e27054a7ed58a9723b817d8000f51fb8e45cbbf5cacd9cb91f8c` (Substep: `ev_5f837a0075388551dceacf79e14e09c2bf048d4de700e0b6eb48e22380510833`) | Complete 734-entry inventory: 346 first-party files + 267 `node_modules` (`native_modules`, `node-forge`, `playwright-core`, `@electron/remote`) |
| **Pass A** — Electron Shell & IPC Boundary | 15 scoped files (`package.json`, `config.json`, `startup.js`, `main.js`, `preload.js`, `preload_desktop.js`, `js/preload.js`, `js/scratchpad/preload.js`, `runtime_agents_IPCAgent_js-*.min.js`, `agent_agent-interface-methods_js-*.min.js`, `common_services_UnifiedRuntimeService_js-*.min.js`, `main-file-system-ipc-handlers-*.min.js`, `main-local-vault-ipc-handlers-*.min.js`, `services_OAuth2WindowManager_js-*.min.js`, `tlsDenylistPreload.js`) | `ev_b792a1e0880792a03b44da3d0ca97f1a0f4dc1d610c3643c22ae393e6f5bc963` (Summary: `ev_286ab60364b3dfd4f5877147b1e4b5e953aed8d8c1b9bd409eca37f88c41b1a9`) | 13/13 JS parsed (0 failures), 522,225 AST nodes, 2,949 findings, 18 IPC ops (5 literal, 11 dynamic), 8 IPC handlers |
| **Pass B** — Request Runtime & Execution Pipeline | 8 scoped files (`execution-handler.js`, `execution-system-manager-*.min.js`, `runtime-platform-*.min.js`, `process-manager.js`, `RuntimeExecution-*.min.js`, `runtime-rpc-*.min.js`, `postman-url-encoder-*.min.js`, `Agent-*.min.js`) | `ev_e06c31ff33820cde1e32d01ff833ca4a4f29a2ca57c689cdf3006e373e020fa5` (Summary: `ev_f1f4ef285c3ec4d7e4dbd497e2a6d17156815111abd029a9915de0d401381106`) | 8/8 JS parsed (0 failures), 55,299 AST nodes, 6 child-process relations (`fork`), 45 event relations, 71 promise relations |
| **Pass C** — Data Model, Variables & Persistence | 8 scoped files (`postman-collection-*.min.js`, `js/scratchpad/CollectionSidebar.js`, `EnvironmentSidebar.js`, `StatusBarContainer.js`, `WorkspaceBrowser.js`, `requester-legacy.js`, `services_workingDirManager_js-*.min.js`, `secret-resolver-from-map.js`) | `ev_63172bd5ae1c9b4da8fb9e580d1e92c7d0d42e7db54b443a902d89fca5966cf8` (Summary: `ev_2e2a1a0e16a2925c64ef07ef7b3e9727e4171036ac7ca96a17a079045dc5720b`) | 8/8 JS parsed (0 failures), 292,513 AST nodes, 700 findings, 76 modules |
| **Pass D** — Scripting Sandbox & Import/Export | 8 scoped files (`js/tester/Evaluator.js`, `html/tester_sandbox.html`, `js/scratchpad/postman-converters.js`, `curl-to-postmanv2.js`, `openapi-to-postmanv2.js`, `postman-code-generators.js`, `collection-import_runImportCli_ts-*.min.js`, `postman_v3_import-*.min.js`) | `ev_98f9629568712b3348809ec0510708f2f49acc5260c21bdb955336b41f451b07` (Summary: `ev_16396419ab1f2fa1a98af30bc77b51ac04927cf6fcf007e6cde5d1d9a7b1094b`) | 7/7 JS + 1 HTML parsed (0 failures), 472,429 AST nodes, 1,101 findings, 403 modules |
| Feature Trace — IPC Channel (`get-runtime-config-overrides`) | Pass A Evidence | `ev_00e2aa9d9c67d87ac767b1198914adaf475a1798dea9eabfd58d19171ad1e66d` | 2 matched seeds (`preload_desktop.js` + `main.js`), 53 nodes, 71 edges |
| Feature Trace — Execution Handler (`execution-handler.js`) | Pass B Evidence | `ev_a6ee6a3b3de51c327c5fe4ff841037fd6f029f94ad9efa3705fd1e18fc33b82c` | 2 matched seeds, 10 nodes, 9 edges (`worker_threads.Worker`, `os`, `path`) |
| Feature Trace — cURL Converter (`js/scratchpad/curl-to-postmanv2.js`) | Pass D Evidence | `ev_bff3ce244cf91f7441d17c9229c47dccb4f557faf640298bdd8301e59a0eb7bb` | 14 matched seeds, 24 nodes, 36 edges (Rspack chunk 63, 12 modules) |
| Semantic Trace — Runtime `data` Event (`forward-influence`) | Pass B Evidence | `ev_1e2ac411f6a1536949996a4efece843470854eafe9d253b1cd3e03326d0c4586` | 16 matched event seeds across 3 modules (`execution-system-manager`, `process-manager`, `RuntimeExecution`), 9 relevant unknowns (`status: ambiguous`) |

---

## 2. Observed Postman Desktop Architecture (Evidence-Backed)

### 2.1 Electron Process Model & Entrypoints
- **Main Entrypoint (`ev_b792a1e0...`, `package.json`):** Declares `"name": "Postman"`, `"version": "12.39.6"`, `"main": "main.js"`.
- **Modular Main-Process Chunk Loader (`ev_b792a1e0...`, `main.js`, `startup.js`):** `main.js` (1.48 MB) and `startup.js` (296 KB) use Webpack async chunk loading (`webpack-bootstrap@0`) to lazily load isolated services including `Agent`, `services_OAuth2WindowManager_js`, `main-file-system-ipc-handlers`, `main-local-vault-ipc-handlers`, `collection-import_runImportCli_ts`, and `vendors-node_modules_postman-runtime_index_js`.
- **Cloud/Telemetry Configuration Surface Excluded (`ev_b792a1e0...`, `config.json`):** Contains 30 `__WP_*` keys for cloud auth (`__WP_AUTHN_URL__`, `__WP_IDENTITY_URL__`, `__WP_GLOBAL_IDENTITY_URL__`), billing (`__WP_ALLOWED_PAYMENT_HOSTS__`, `__WP_PRELOGIN_PURCHASE_URL__`), and telemetry (`__WP_ANALYTICS_URL__`, `__WP_NEWRELIC_*`, `__WP_SENTRY_DSN__`). All excluded in our local-first clean-room design.
- **Preload & IPC Boundary (`ev_b792a1e0...`, `ev_00e2aa9d...`):**
  - `preload_desktop.js` and `preload.js` wrap Electron `ipcRenderer` (`send`, `sendSync`, `invoke`, `sendToHost`, `on`) behind generic JSON-serialized (`JSON.parse`) channel dispatchers, plus chunked streaming helpers (`acceptChunk`, `onBuffer`, `close`) and `APPDATA` environment resolution.
  - Literal IPC channels observed: `get-runtime-config-overrides` (`sendSync` ↔ `ipcMain.on`), `runtime-config-unavailable` (`send` ↔ `ipcMain.on`), `ripgrep-search` (`ipcMain.handle`), plus billing channels `payments:view:open` / `payments:view:update-bounds` (excluded).
  - `runtime_agents_IPCAgent_js-*.min.js` bridges renderer UI actions (`_dispatchAction`) to the background runtime agent with `setTimeout`-managed timeouts.

### 2.2 Isolated Request Execution Runtime
- **Process & Worker Isolation (`ev_e06c31ff...`, `ev_a6ee6a3b...`):**
  - `process-manager.js` invokes `child_process.fork` to isolate network/runtime execution into dedicated child processes (`ExecutionProcess.js`, `ProxyNodeProcess.js`, `AgentWorker.js` observed in `ev_5f837a00...`).
  - `execution-handler.js` loads `worker_threads` (`Worker`), `os`, and `path` to run concurrent execution workers off the Electron GUI thread.
  - `Agent-*.min.js` and `execution-system-manager-*.min.js` coordinate message/data/exit events and clean up listeners (`removeListener`, `removeAllListeners`) and timers on completion or abort.
- **HTTP Serialization & Auth Parameter Extraction (`ev_e06c31ff...`):**
  - `node_modules_postman-runtime_..._RuntimeExecution-*.min.js` extracts auth parameters (`username`, `password`, `token`, `key`, `value`, `headerPrefix`, `accessToken`), communicates over `runtime-rpc`, and parses raw HTTP status lines (`/^HTTP\/(\d.\d) (\d{3})( .*)?$/`).
  - Dedicated protocol packages inventoried in `ev_5f837a00...` separate HTTP (`postman-runtime`, `postman-request`, `postman-url-encoder`) from future protocols (`postman-ws`, `grpc-client`, `mqtt-client`, `socket_io-client`).

### 2.3 Data Model, Local Workbench & Settings
- **Local Scratchpad Domain Models (`ev_63172bd5...`):**
  - `js/scratchpad/CollectionSidebar.js` (Rspack chunk 60, 20 modules) exports `CollectionModel`, `FolderModel`, `RequestModel`, `ResponseModel`, and `PersistentState`.
  - `js/scratchpad/EnvironmentSidebar.js` (Rspack chunk 66, 9 modules) exports `EnvironmentModel` and `GlobalsModel`.
  - `js/scratchpad/StatusBarContainer.js` (Rspack chunk 78, 35 modules) reads persisted workspace UI preferences (`theme`, `layout`, `editor.requestEditorLayoutName`).
  - `vendors-node_modules_postman-collection_index_js-*.min.js` (896 KB) implements the Postman Collection v2.1 domain model and variable scoping/resolution.

### 2.4 Scripting Sandbox & Import/Export Converters
- **Sandboxed Evaluator (`ev_98f96295...`):**
  - `html/tester_sandbox.html` is registered as an `electron-renderer` (`html-script-entrypoint`) paired with `js/tester/Evaluator.js`, isolating user scripts from privileged host APIs.
- **Format Converters (`ev_98f96295...`, `ev_bff3ce24...`):**
  - `js/scratchpad/curl-to-postmanv2.js` (chunk 63, 12 modules) converts cURL commands into Postman request definitions.
  - `js/scratchpad/openapi-to-postmanv2.js` (chunk 68, 194 modules) resolves `#/components` & `#/definitions` references, handles query parameter merging (`mergeRequestQueryParams`), and maps operations into folders.
  - `js/scratchpad/postman-code-generators.js` (chunk 69, 190 modules) sanitizes request inputs and generates client snippets (e.g., cURL export).
  - `js/scratchpad/postman-converters.js` (chunk 70, 7 modules) and `vendors-node_modules_postman_v3_import-*.min.js` orchestrate collection format conversion.

---

## 3. Unknowns & Limitations (Synced with REA Evidence)

To uphold strict evidence integrity, the following items remain **Unknown** or **Unexamined** in static REA analysis and were **not** inferred as observed facts:

1. **Dynamic IPC Channel Names (`ev_b792a1e0...`):** 11 of 18 observed IPC calls in `preload.js` and `preload_desktop.js` pass a dynamic parameter (`e`) into `ipcRenderer.send/sendSync/invoke/on`. Static analysis cannot prove the complete runtime channel catalog.
2. **Excluded Monolithic Worker & Renderer Bundles (`ev_b7bab886...`, `ev_5f837a00...`):** `AgentWorker.js` (11.1 MB — V8 1024 MiB heap exhaustion), `ExecutionProcess.js` (542 KB — >524,288 alias states), `ProxyNodeProcess.js` (274 KB — >524,288 alias states), `js/scratchpad/scratchpad.js` (22.0 MB), `postman-runtime-*.js` (4.7 MB), and `execution-worker.js` (5.3 MB) were intentionally excluded from broad passes. Exact internal `pm.*` helper implementation details inside those bundles were therefore not statically extracted; our clean-room `pm.*` API implements the public documented Postman sandbox contract from scratch.
3. **Inline Script in `html/tester_sandbox.html` (`ev_98f96295...`):** REA explicitly reported 1 inline `<script>` body starting at line 6 of `html/tester_sandbox.html` as unexamined.
4. **Partial Electron Boundary & Semantic Retention (`ev_b792a1e0...`, `ev_e06c31ff...`, `ev_63172bd5...`, `ev_98f96295...`):** Across scoped passes, `semantic_precision.alias_selections=512` and `max_semantic_nodes_per_file=20000` bounded static semantic retention (`status: partial`). `BrowserWindow` instantiation options inside `main.js` could not be resolved statically (`browser_windows: 0`, 2 Electron-loading sources partial).
5. **CLI vs MCP Unknown Registry:** Because `rea-agents` was invoked via stateless CLI rather than an MCP session, `record_unknown` / `list_unknowns` session storage was unavailable; instead, every unknown above is directly sourced from REA's authenticated `limitations` and `unknowns` fields inside each saved Evidence JSON.

---

## 4. Clean-Room Architectural Mapping (Electron → Python + PyWebView + React)

| Postman Desktop (Electron) | ReqForge Clean-Room (Python 3.12 + PyWebView + React) | Rationale |
|---|---|---|
| Electron Main Process (`main.js`, `startup.js`) | `backend/app/main.py` (`pywebview` + Windows Edge WebView2) | Zero Chromium bundle overhead; native Windows WebView2 + native file open/save dialogs + clean shutdown hooks |
| `preload_desktop.js` + `ipcRenderer` / `ipcMain` | `backend/app/bridge/api.py` (`js_api`) + `frontend/src/bridge/api.ts` + Pydantic v2 models | 100% statically typed RPC surface; eliminates `@electron/remote` and dynamic untyped IPC channels |
| `child_process.fork` + `worker_threads` (`process-manager.js`, `execution-handler.js`) | Bounded `ThreadPoolExecutor` + `CancellationRegistry` (`RLock` + `threading.Event`) | Keeps PyWebView GUI thread 100% non-blocking; instant per-`request_id` abort |
| `postman-request` / `postman-runtime` | `backend/app/http_engine/` (`httpx.Client` LRU pool, HTTP/2, streaming size guard, timing breakdown) | Connection reuse, strict TLS/redirect/timeout control, bounded preview memory (>5 MB safe) |
| `html/tester_sandbox.html` / `postman-sandbox` | `backend/app/scripting/sandbox.py` (in-process `quickjs` C runtime with `set_time_limit` & `set_memory_limit`) | Zero external Node dependency; deterministic CPU/wall-clock & memory isolation; zero host FS/network escape |
| Scratchpad `PersistentState` + cloud sync | `backend/app/db/` (`sqlite3` in WAL mode, `PRAGMA foreign_keys=ON`, `PRAGMA user_version` migrations) | 100% local-first ACID persistence; thread-local read connections + serialized write lock |
| `CollectionModel` / `EnvironmentModel` / `GlobalsModel` | `backend/app/core/models.py` + `variables.py` + `auth.py` | Single source of truth with exact `Local > Environment > Collection > Global` precedence |
| `curl-to-postmanv2` / `openapi-to-postmanv2` / `postman-code-generators` | `backend/app/importers/` & `backend/app/exporters/` | Clean-room Python parsers/generators for Postman v2.0/v2.1, Environment JSON, cURL, OpenAPI 3.0/3.1 (JSON & YAML) |
| Rspack React Workbench | `frontend/` (React 18, TypeScript strict, Vite, Tailwind CSS, CodeMirror 6, Zustand) | Fast startup, crisp 3-pane resizable workbench, dark/light themes, keyboard shortcuts |

### Chosen Embedded JS Runtime Verification
Verified prebuilt Windows `x86_64` wheels on **Python 3.12.10** via `uv pip compile --only-binary=:all:`:
- `quickjs` — **Available (wheel)** ✅ Selected as primary in-process JS sandbox (C-level QuickJS engine with native `set_time_limit` and `set_memory_limit`, zero Node.js dependency, thread-safe per-execution isolated `quickjs.Context`).
- `pywebview`, `httpx[http2]`, `pydantic`, `pyyaml`, `pytest` — All **Available (wheels)** ✅.

---

## 5. SQLite Persistence Schema (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`)

Tracked via `PRAGMA user_version = 1`:

```sql
CREATE TABLE collections (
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

CREATE TABLE folders (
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

CREATE TABLE requests (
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

CREATE TABLE environments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    variables_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE globals (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    variables_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE history (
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

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_folders_collection ON folders(collection_id, parent_folder_id, sort_order);
CREATE INDEX idx_requests_collection ON requests(collection_id, folder_id, sort_order);
CREATE INDEX idx_history_executed_at ON history(executed_at DESC);
```

---

## 6. PyWebView `js_api` Typed RPC Contract

Every method on `BridgeAPI` accepts plain JSON-serializable arguments, validates inputs via Pydantic v2, executes safely off the GUI thread (or rapidly under lock for DB reads), and returns a uniform envelope `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code": "...", "message": "..." } }`.

| Category | RPC Method | Purpose |
|---|---|---|
| Health & Bootstrap | `ping()` | Connectivity & backend version check |
| | `get_app_state()` | Full initial hydration: collections tree, environments, globals, settings, recent history |
| Collections & Folders | `create_collection(payload)` / `update_collection(id, payload)` / `delete_collection(id)` / `duplicate_collection(id)` | Collection CRUD + auth/vars/scripts |
| | `create_folder(payload)` / `update_folder(id, payload)` / `delete_folder(id)` / `duplicate_folder(id)` | Nested folder CRUD + auth/vars/scripts |
| | `move_item(payload)` | Reorder or reparent folders and requests atomically |
| Requests | `create_request(payload)` / `update_request(id, payload)` / `delete_request(id)` / `duplicate_request(id)` | Saved request CRUD |
| Execution | `send_request(payload)` | Async dispatch (`execution_id`) running Pre-request → Interpolation/Auth → HTTP → Post-response → Variable persist + History log; pushes live events & resolves response |
| | `cancel_request(execution_id)` | Immediately sets cancellation `threading.Event` and aborts active `httpx` stream |
| | `fetch_oauth2_token(payload)` | Executes OAuth 2.0 Client Credentials or Authorization Code token exchange |
| Environments & Globals | `create_environment(payload)` / `update_environment(id, payload)` / `delete_environment(id)` / `duplicate_environment(id)` | Environment CRUD |
| | `set_active_environment(env_id)` | Persists active environment selection |
| | `update_globals(variables)` | Persists global variables |
| | `resolve_preview(text, request_id, collection_id, env_id)` | Returns variable resolution map for live `{{var}}` hover preview |
| History | `list_history(search, limit, offset)` / `delete_history_item(id)` / `clear_history()` | Search, delete, clear request history |
| Settings | `update_settings(patch)` | Theme, split layout, default timeout/SSL/redirects |
| Import / Export | `import_data(payload)` | Auto-detects or imports Postman v2.0/v2.1, Environment JSON, cURL, or OpenAPI 3.0/3.1 (raw text or native file dialog) |
| | `export_collection(collection_id, save_via_dialog)` | Exports Collection as Postman v2.1 JSON |
| | `export_environment(env_id, save_via_dialog)` | Exports Environment JSON |
| | `export_request_curl(request_payload, resolve_vars)` | Generates cURL command string |
| Native Dialogs | `pick_file(title, file_types)` / `save_response_body(execution_id, suggested_name)` | Native Windows file open/save dialogs via PyWebView |

**Python → JS Push Events (`window.__reqforge_emit(eventName, payload)`):**
- `request:started` (`{ execution_id }`)
- `request:progress` (`{ execution_id, stage, bytes_received }`)
- `request:console` (`{ execution_id, entry }`)
- `request:completed` (`{ execution_id, result }`)
- `request:cancelled` (`{ execution_id }`)
- `request:error` (`{ execution_id, message }`)
- `state:variables_updated` (`{ environment_id, collection_id, globals }`)

---

## 7. Extensibility Boundaries (Future Phases — Clean Interfaces, Zero Overbuilding)

Defined in `backend/app/core/interfaces.py` and `frontend/src/types/contracts.ts`:
- **`ProtocolExecutor` (Protocol):** `protocol: str`, `execute(ctx, cancel_event) -> ExecutionResult` — MVP registers `HttpProtocolExecutor` (`http`); future phases drop in `GraphQLExecutor`, `WebSocketExecutor`, `GrpcExecutor` without altering bridge or storage.
- **`AuthProvider` (Protocol):** `auth_type: str`, `apply(auth_config, headers, params, context)` — extensible registry for `bearer`, `basic`, `apikey`, `oauth2`, `awsv4`.
- **`Importer` & `Exporter` (Protocols):** `format_id: str`, `can_handle(raw)`, `import_payload(raw)` / `export_payload(entity)` — clean plugin table for Postman v2.1, Environment, cURL, OpenAPI 3.x.
- **`SidebarModule` (TypeScript interface):** `{ id, label, icon, render }` — MVP registers `collections`, `environments`, `history`; future phases register `runner`, `cookies`, `proxy`.
