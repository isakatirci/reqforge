"""Phase 5 End-to-End integration tests: full lifecycle, import/exec/re-export, cancellation, and live PyWebView UI."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from app.core.models import AuthConfig, CollectionModel, EnvironmentModel, FolderModel, RequestModel, VariableItem
from app.exporters.postman import POSTMAN_V21_SCHEMA
from app.main import run_desktop


def test_full_lifecycle_inheritance_scripts_and_persistence(app_ctx, mock_http_server: str) -> None:
    _db, repo, emitter, api = app_ctx
    events: list[tuple[str, Any]] = []
    done_ev = threading.Event()

    def _on_ev(name: str, payload: Any) -> None:
        events.append((name, payload))
        if name in ("request:completed", "request:cancelled", "request:error"):
            done_ev.set()

    emitter.add_listener(_on_ev)

    # 1. Create Collection + Folder + Environment with layered pre-request & test scripts
    col = repo.create_collection(
        CollectionModel(
            name="E2E Suite",
            auth=AuthConfig(type="bearer", bearer_token="{{authTok}}"),
            variables=[VariableItem(key="stage", initial_value="col", current_value="col")],
            pre_request_script="pm.variables.set('order', 'C');",
            test_script="pm.test('Collection test runs first', () => pm.expect(pm.response.code).to.equal(200));",
        )
    )
    folder = repo.create_folder(
        FolderModel(
            collection_id=col.id,
            name="Orders",
            pre_request_script="pm.variables.set('order', pm.variables.get('order') + '>F');",
            test_script="pm.test('Folder test runs second', () => pm.expect(pm.response.json().method).to.equal('POST'));",
        )
    )
    env = repo.create_environment(
        EnvironmentModel(
            name="LocalMock",
            variables=[
                VariableItem(key="baseUrl", initial_value=mock_http_server, current_value=mock_http_server),
                VariableItem(key="authTok", initial_value="tok-e2e", current_value="tok-e2e", type="secret"),
            ],
        )
    )
    repo.update_settings({"active_environment_id": env.id})

    req = repo.create_request(
        RequestModel(
            collection_id=col.id,
            folder_id=folder.id,
            name="Create Order",
            method="POST",
            url="{{baseUrl}}/echo?stage={{stage}}",
            pre_request_script="""
                const seq = pm.variables.get('order') + '>R';
                pm.request.headers.upsert({ key: 'X-Lifecycle-Order', value: seq });
                console.log('lifecycle:', seq);
            """,
            test_script="""
                pm.test('Lifecycle order C>F>R & inherited Bearer auth', () => {
                    const data = pm.response.json();
                    pm.expect(data.headers['x-lifecycle-order']).to.equal('C>F>R');
                    pm.expect(data.headers['authorization']).to.equal('Bearer tok-e2e');
                    pm.expect(data.query.stage).to.equal('col');
                });
                pm.environment.set('lastOrderStatus', String(pm.response.code));
            """,
        )
    )

    # 2. Dispatch non-blocking send_request via BridgeAPI
    dispatch = api.send_request({"request": req.model_dump(), "environment_id": env.id})
    assert dispatch["ok"] is True
    assert done_ev.wait(timeout=10.0), "Request did not finish in time"

    completed = [p for n, p in events if n == "request:completed"]
    assert len(completed) == 1
    res = completed[0]["result"]
    assert res["status_code"] == 200
    assert len(res["test_results"]) == 3
    assert all(t["passed"] for t in res["test_results"])
    assert any("lifecycle: C>F>R" in l["message"] for l in res["console_logs"])

    # 3. Verify Environment mutation & History persisted atomically in SQLite
    env_after = repo.get_environment(env.id)
    assert env_after is not None
    assert {v.key: v.current_value for v in env_after.variables}["lastOrderStatus"] == "200"
    history = repo.list_history()
    assert len(history) == 1 and history[0].status_code == 200


def test_import_execute_reexport_and_async_cancel(app_ctx, mock_http_server: str) -> None:
    _db, repo, emitter, api = app_ctx

    # 1. Import Postman Collection v2.1 JSON
    pm_col_json = json.dumps(
        {
            "info": {"name": "Imported Echo", "schema": POSTMAN_V21_SCHEMA},
            "variable": [{"key": "host", "value": mock_http_server}],
            "item": [
                {
                    "name": "Echo Imported",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "X-From", "value": "postman-v21"}],
                        "url": {"raw": "{{host}}/echo?src=pm", "query": [{"key": "src", "value": "pm"}]},
                    },
                }
            ],
        }
    )
    imp_pm = api.import_data({"format": "auto", "content": pm_col_json})
    assert imp_pm["ok"] is True and imp_pm["data"]["kind"] == "collection"
    col_id = imp_pm["data"]["collection"]["id"]
    imp_req = imp_pm["data"]["requests"][0]

    # Execute imported request
    done = threading.Event()
    captured: list[dict[str, Any]] = []

    def _listener(name: str, payload: Any) -> None:
        if name == "request:completed":
            captured.append(payload["result"])
            done.set()

    emitter.add_listener(_listener)
    api.send_request({"request": imp_req, "collection_id": col_id})
    assert done.wait(10.0)
    assert captured[0]["status_code"] == 200
    assert json.loads(captured[0]["body_text"])["headers"]["x-from"] == "postman-v21"

    # Re-export collection to valid Postman v2.1 JSON
    exp = api.export_collection(col_id, False)
    assert exp["ok"] is True
    exp_doc = json.loads(exp["data"]["content"])
    assert exp_doc["info"]["schema"] == POSTMAN_V21_SCHEMA
    assert exp_doc["item"][0]["name"] == "Echo Imported"

    # 2. Import cURL & OpenAPI 3.0
    imp_curl = api.import_data({"format": "auto", "content": f"curl -X POST '{mock_http_server}/echo' -H 'X-C: 1' -d 'hi'"})
    assert imp_curl["ok"] is True and imp_curl["data"]["kind"] == "request"
    assert imp_curl["data"]["request"]["method"] == "POST"

    oa_yaml = f"""
openapi: 3.0.3
info:
  title: Local Spec
  version: 1.0.0
servers:
  - url: {mock_http_server}
paths:
  /echo:
    get:
      tags: [Health]
      summary: Echo Check
"""
    imp_oa = api.import_data({"format": "auto", "content": oa_yaml})
    assert imp_oa["ok"] is True and imp_oa["data"]["kind"] == "collection"
    assert len(imp_oa["data"]["folders"]) == 1 and imp_oa["data"]["folders"][0]["name"] == "Health"

    # 3. Async cancellation of slow streaming request via BridgeAPI
    cancel_done = threading.Event()
    emitter.add_listener(lambda n, p: cancel_done.set() if n == "request:cancelled" else None)

    slow_req = RequestModel(method="GET", url=f"{mock_http_server}/slow-stream")
    sent = api.send_request({"execution_id": "e2e-cancel-1", "request": slow_req.model_dump()})
    assert sent["ok"] is True
    time.sleep(0.25)
    t0 = time.perf_counter()
    c_res = api.cancel_request("e2e-cancel-1")
    assert c_res["ok"] is True and c_res["data"]["cancelled"] is True
    assert cancel_done.wait(3.0), "Cancellation event was not emitted promptly"
    assert (time.perf_counter() - t0) < 2.0


def test_pywebview_desktop_e2e(tmp_path: Path, mock_http_server: str) -> None:
    """Launch the real PyWebView + WebView2 desktop shell serving frontend/dist and verify E2E workflows."""
    outcome: dict[str, Any] = {"ok": False}

    def _drive_webview(window: Any) -> None:
        try:
            deadline = time.time() + 20.0
            while time.time() < deadline:
                if window.evaluate_js("Boolean(window.__reqforge_ready)"):
                    break
                time.sleep(0.2)
            assert window.evaluate_js("Boolean(window.__reqforge_ready)"), "Frontend did not hydrate"

            # Execute full E2E scenario inside the real WebView2 JS runtime over window.pywebview.api
            js_scenario = f"""
            (async () => {{
                const api = window.pywebview.api;
                const ping = await api.ping();
                if (!ping.ok || ping.data.status !== 'pong') throw new Error('ping failed');

                // Create collection & environment
                const col = await api.create_collection({{ name: 'WebView E2E' }});
                const env = await api.create_environment({{
                    name: 'E2E Env',
                    variables: [{{ key: 'base', initial_value: {json.dumps(mock_http_server)}, current_value: {json.dumps(mock_http_server)}, type: 'default', enabled: true }}]
                }});
                await api.set_active_environment(env.data.id);

                // Register event promise for request:completed
                const waitCompleted = (execId) => new Promise((resolve, reject) => {{
                    const orig = window.__reqforge_emit;
                    const timer = setTimeout(() => reject(new Error('timeout waiting ' + execId)), 10000);
                    window.__reqforge_emit = (ev, payload) => {{
                        if (orig) orig(ev, payload);
                        if (ev === 'request:completed' && payload.execution_id === execId) {{
                            clearTimeout(timer);
                            resolve(payload.result);
                        }}
                    }};
                }});

                const req = await api.create_request({{
                    collection_id: col.data.id,
                    name: 'Parameterized Echo',
                    method: 'POST',
                    url: '{{{{base}}}}/echo?hello=webview',
                    pre_request_script: "pm.request.headers.upsert({{ key: 'X-WV', value: 'yes' }});",
                    test_script: "pm.test('HTTP 200', () => pm.response.to.have.status(200)); pm.environment.set('wvDone', 'true');"
                }});
                const p = waitCompleted('wv-exec-1');
                await api.send_request({{
                    execution_id: 'wv-exec-1',
                    request: req.data,
                    environment_id: env.data.id,
                    collection_id: col.data.id
                }});
                const result = await p;

                // Import cURL and export collection v2.1
                const curlImp = await api.import_data({{ format: 'curl', content: "curl '{mock_http_server}/echo'" }});
                const colExp = await api.export_collection(col.data.id, false);
                const stateAfter = await api.get_app_state();

                // Trigger and cancel slow stream without freezing WebView
                const waitCancel = new Promise((resolve, reject) => {{
                    const orig = window.__reqforge_emit;
                    const timer = setTimeout(() => reject(new Error('cancel timeout')), 5000);
                    window.__reqforge_emit = (ev, payload) => {{
                        if (orig) orig(ev, payload);
                        if (ev === 'request:cancelled' && payload.execution_id === 'wv-cancel-1') {{
                            clearTimeout(timer);
                            resolve(true);
                        }}
                    }};
                }});
                await api.send_request({{
                    execution_id: 'wv-cancel-1',
                    request: {{ ...req.data, method: 'GET', url: {json.dumps(mock_http_server + "/slow-stream")}, pre_request_script: '', test_script: '' }},
                    environment_id: env.data.id,
                    collection_id: col.data.id
                }});
                await new Promise(r => setTimeout(r, 200));
                await api.cancel_request('wv-cancel-1');
                const cancelled = await waitCancel;

                window.__e2e_report = {{
                    statusCode: result.status_code,
                    testsPassed: result.test_results.every(t => t.passed),
                    curlImported: curlImp.ok && curlImp.data.kind === 'request',
                    exportedSchema: JSON.parse(colExp.data.content).info.schema,
                    historyCount: stateAfter.data.history.length,
                    envUpdated: stateAfter.data.environments[0].variables.some(v => v.key === 'wvDone' && v.current_value === 'true'),
                    cancelled: cancelled
                }};
            }})().catch(e => {{ window.__e2e_error = String(e); }});
            """
            window.evaluate_js(js_scenario)

            end_deadline = time.time() + 18.0
            while time.time() < end_deadline:
                err = window.evaluate_js("window.__e2e_error || null")
                if err:
                    outcome["error"] = err
                    break
                rep = window.evaluate_js("window.__e2e_report || null")
                if rep:
                    outcome["report"] = rep
                    outcome["ok"] = (
                        rep.get("statusCode") == 200
                        and rep.get("testsPassed") is True
                        and rep.get("curlImported") is True
                        and rep.get("exportedSchema") == POSTMAN_V21_SCHEMA
                        and rep.get("historyCount", 0) >= 1
                        and rep.get("envUpdated") is True
                        and rep.get("cancelled") is True
                    )
                    break
                time.sleep(0.2)
        except Exception as exc:
            outcome["error"] = str(exc)
        finally:
            window.destroy()

    db_file = tmp_path / "webview_e2e.db"
    run_desktop(db_path=db_file, debug=False, on_loaded=_drive_webview)
    assert outcome["ok"] is True, f"PyWebView E2E failed: {outcome}"
