"""Concurrent multi-threaded stress test validating SQLite WAL, client pool, and QuickJS thread-safety."""

from __future__ import annotations

import concurrent.futures

from app.core.models import (
    CollectionModel,
    EnvironmentModel,
    RequestModel,
    SendRequestPayload,
    VariableItem,
)


def test_concurrent_multithreaded_executions(app_ctx, mock_http_server: str) -> None:
    _db, repo, _emitter, api = app_ctx
    col = repo.create_collection(
        CollectionModel(
            name="Stress Col",
            variables=[VariableItem(key="base", initial_value=mock_http_server, current_value=mock_http_server)],
            pre_request_script="pm.variables.set('fromCol', 'yes');",
        )
    )
    env = repo.create_environment(
        EnvironmentModel(name="Stress Env", variables=[VariableItem(key="envTag", initial_value="ok", current_value="ok")])
    )

    def _run_one(idx: int) -> tuple[int, int, bool]:
        req = RequestModel(
            collection_id=col.id,
            name=f"Req-{idx}",
            method="POST",
            url="{{base}}/echo?i=" + str(idx),
            pre_request_script=f"pm.request.headers.upsert({{key: 'X-Worker', value: 'w-{idx}'}});",
            test_script=f"""
                pm.test('status 200', () => pm.response.to.have.status(200));
                pm.test('echo matches worker', () => {{
                    const j = pm.response.json();
                    pm.expect(j.headers['x-worker']).to.equal('w-{idx}');
                    pm.expect(j.query.i).to.equal('{idx}');
                }});
                pm.environment.set('worker_{idx}', 'done');
            """,
        )
        resp = api.execute_request_sync(
            SendRequestPayload(
                execution_id=f"stress-{idx}",
                request=req,
                environment_id=env.id,
                collection_id=col.id,
            )
        )
        all_passed = bool(resp.test_results) and all(t.passed for t in resp.test_results)
        return idx, resp.status_code or 0, all_passed

    total_jobs = 24
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_run_one, range(total_jobs)))

    assert len(results) == total_jobs
    for idx, status, passed in results:
        assert status == 200, f"Worker {idx} got status {status}"
        assert passed is True, f"Worker {idx} failed assertions"

    # Every single execution persisted cleanly into History and Environment without SQLite lock errors
    hist = repo.list_history(limit=100)
    assert len(hist) == total_jobs
    updated_env = repo.get_environment(env.id)
    assert updated_env is not None
    keys = {v.key for v in updated_env.variables}
    for idx in range(total_jobs):
        assert f"worker_{idx}" in keys
