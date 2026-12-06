"""Tests for QuickJS pm.* sandbox: variables, request mutation, Chai assertions, timeout & isolation."""

from __future__ import annotations

from app.core.models import ExecutionResponse, KeyValueRow, RequestBody, RequestModel, TimingBreakdown
from app.core.variables import VariableScopes
from app.scripting.sandbox import run_script


def test_pre_request_mutates_variables_and_request() -> None:
    scopes = VariableScopes(env_vars={"base": "http://api.local"}, global_vars={"g": "1"})
    req = RequestModel(
        method="POST",
        url="{{base}}/items",
        headers=[KeyValueRow(key="X-Old", value="1")],
        body=RequestBody(mode="raw", raw='{"a":1}', raw_language="json"),
    )
    script = """
    console.log("starting pre-request", pm.variables.get("base"));
    pm.environment.set("token", "env_tok_123");
    pm.collectionVariables.set("colKey", "col_val");
    pm.globals.set("g", "2");
    pm.variables.set("ephemeral", "temp");
    pm.request.headers.upsert({ key: "X-Injected", value: pm.variables.replaceIn("{{token}}-{{ephemeral}}") });
    pm.request.headers.remove("X-Old");
    pm.request.query.add({ key: "trace", value: "yes" });
    pm.request.body.update(JSON.stringify({ updated: true }));
    """
    res = run_script(script, phase="pre-request", scopes=scopes, request=req)
    assert res.error is None
    assert scopes.env_mutations == {"token": "env_tok_123"}
    assert scopes.collection_mutations == {"colKey": "col_val"}
    assert scopes.global_mutations == {"g": "2"}
    assert scopes.local_vars["ephemeral"] == "temp"
    hdrs = {h.key: h.value for h in req.headers}
    assert "X-Old" not in hdrs
    assert hdrs["X-Injected"] == "env_tok_123-temp"
    assert any(p.key == "trace" and p.value == "yes" for p in req.params)
    assert req.body.raw == '{"updated":true}'
    assert any("starting pre-request http://api.local" in log.message for log in res.logs)


def test_post_response_chai_assertions_and_console_capture() -> None:
    scopes = VariableScopes(env_vars={})
    req = RequestModel(method="GET", url="http://api.local/users")
    resp = ExecutionResponse(
        execution_id="e1",
        status_code=200,
        status_text="OK",
        headers=[("Content-Type", "application/json"), ("X-Rate", "10")],
        body_text='{"user":{"id":7,"roles":["admin","dev"]},"ok":true}',
        total_bytes=52,
        timings=TimingBreakdown(total_ms=42.5),
    )
    script = """
    console.warn("checking response");
    pm.test("Status is 200", () => {
        pm.response.to.have.status(200);
        pm.expect(pm.response).to.have.header("X-Rate", "10");
        pm.expect(pm.response.responseTime).to.be.below(200);
    });
    pm.test("Payload structure", () => {
        const data = pm.response.json();
        pm.expect(data).to.have.property("ok", true);
        pm.expect(data.user.roles).to.be.an("array").and.include("admin");
        pm.expect(data.user).to.eql({ id: 7, roles: ["admin", "dev"] });
        pm.expect(data.user.id).to.be.above(5).and.not.equal(8);
        pm.environment.set("userId", data.user.id);
    });
    pm.test("Intentional failure", () => {
        pm.expect(1).to.equal(2);
    });
    """
    res = run_script(script, phase="post-response", scopes=scopes, request=req, response=resp)
    assert res.error is None
    assert len(res.tests) == 3
    assert res.tests[0].passed is True
    assert res.tests[1].passed is True
    assert res.tests[2].passed is False and "Expected 1 to equal 2" in (res.tests[2].error or "")
    assert scopes.env_mutations["userId"] == "7"
    assert any(l.level == "warn" and "checking response" in l.message for l in res.logs)


def test_sandbox_timeout_and_host_isolation() -> None:
    scopes = VariableScopes()
    req = RequestModel(method="GET", url="http://api.local")

    # Infinite loop must be killed by QuickJS time limit
    res_timeout = run_script("while (true) {}", phase="pre-request", scopes=scopes, request=req, timeout_sec=0.3)
    assert res_timeout.error is not None
    assert "timed out" in res_timeout.error.lower() or "interrupted" in res_timeout.error.lower()

    # Zero host escape (no require, process, fs, fetch)
    isolation_script = """
    pm.test("No host globals", () => {
        pm.expect(typeof require).to.equal("undefined");
        pm.expect(typeof process).to.equal("undefined");
        pm.expect(typeof fetch).to.equal("undefined");
    });
    """
    res_iso = run_script(isolation_script, phase="post-response", scopes=scopes, request=req)
    assert res_iso.error is None
    assert res_iso.tests[0].passed is True
