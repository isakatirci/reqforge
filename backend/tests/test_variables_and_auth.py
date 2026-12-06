"""Tests for variable interpolation precedence, dynamic vars, and all Auth providers."""

from __future__ import annotations

import base64
import re

from app.core.auth import apply_auth, fetch_oauth2_token, resolve_effective_auth
from app.core.interfaces import PreparedRequest
from app.core.models import AuthConfig, FolderModel, OAuth2TokenRequest, VariableItem
from app.core.variables import VariableScopes


def test_variable_precedence_and_recursive_resolution() -> None:
    scopes = VariableScopes.from_models(
        globals_list=[
            VariableItem(key="host", initial_value="global.test", current_value="global.test"),
            VariableItem(key="only_global", initial_value="G", current_value="G"),
            VariableItem(key="secret_tok", initial_value="s3cr3t", current_value="s3cr3t", type="secret"),
        ],
        collection_list=[
            VariableItem(key="host", initial_value="col.test", current_value="col.test"),
            VariableItem(key="base", initial_value="https://{{host}}/v1", current_value="https://{{host}}/v1"),
        ],
        folder_lists=[
            [VariableItem(key="folder_v", initial_value="parent", current_value="parent")],
            [VariableItem(key="folder_v", initial_value="leaf", current_value="leaf")],
        ],
        env_list=[
            VariableItem(key="host", initial_value="env.test", current_value="env.test"),
        ],
        local_vars={"local_only": "L"},
    )
    assert scopes.resolve("{{base}}/{{folder_v}}/{{only_global}}/{{local_only}}") == "https://env.test/v1/leaf/G/L"
    assert scopes.resolve("{{unknown_var}}") == "{{unknown_var}}"

    # Local overrides Environment
    scopes.local_vars["host"] = "local.test"
    assert scopes.resolve("{{base}}") == "https://local.test/v1"

    # Secret masking in preview inspection
    inspected = scopes.inspect_text("Bearer {{secret_tok}} {{missing}}")
    assert inspected["secret_tok"]["value"] == "••••••••"
    assert inspected["secret_tok"]["is_secret"] is True
    assert inspected["missing"]["scope"] == "unresolved"


def test_variable_cycle_guard_and_dynamic_variables() -> None:
    scopes = VariableScopes(local_vars={"a": "{{b}}", "b": "{{a}}"})
    # Must terminate cleanly without infinite recursion
    res = scopes.resolve("{{a}}")
    assert res in ("{{a}}", "{{b}}")

    guid = scopes.resolve("{{$guid}}")
    uuid_v = scopes.resolve("{{$randomUUID}}")
    ts = scopes.resolve("{{$timestamp}}")
    iso = scopes.resolve("{{$isoTimestamp}}")
    rint = scopes.resolve("{{$randomInt}}")
    email = scopes.resolve("{{$randomEmail}}")
    assert re.match(r"^[0-9a-f-]{36}$", guid)
    assert re.match(r"^[0-9a-f-]{36}$", uuid_v)
    assert ts.isdigit()
    assert iso.endswith("Z") and "T" in iso
    assert 0 <= int(rint) <= 1000
    assert "@" in email


def test_auth_inheritance_and_all_signers(mock_http_server: str) -> None:
    col_auth = AuthConfig(type="bearer", bearer_token="{{tok}}")
    f_parent = FolderModel(collection_id="c1", name="P", auth=AuthConfig(type="inherit"))
    f_leaf = FolderModel(collection_id="c1", name="L", auth=AuthConfig(type="basic", basic_username="u", basic_password="p"))
    assert resolve_effective_auth(AuthConfig(type="inherit"), [f_parent, f_leaf], col_auth).type == "basic"
    assert resolve_effective_auth(AuthConfig(type="inherit"), [f_parent], col_auth).type == "bearer"

    scopes = VariableScopes(env_vars={"tok": "abc123"})

    # Bearer
    p1 = PreparedRequest(method="GET", url="https://example.test/api")
    apply_auth(col_auth, scopes, p1)
    assert ("Authorization", "Bearer abc123") in p1.headers

    # Basic
    p2 = PreparedRequest(method="GET", url="https://example.test/api")
    apply_auth(AuthConfig(type="basic", basic_username="alice", basic_password="secret"), scopes, p2)
    expected_basic = "Basic " + base64.b64encode(b"alice:secret").decode("ascii")
    assert ("Authorization", expected_basic) in p2.headers

    # API Key header & query
    p3 = PreparedRequest(method="GET", url="https://example.test/api")
    apply_auth(AuthConfig(type="apikey", apikey_key="X-Key", apikey_value="k9", apikey_in="header"), scopes, p3)
    assert ("X-Key", "k9") in p3.headers

    p4 = PreparedRequest(method="GET", url="https://example.test/api")
    apply_auth(AuthConfig(type="apikey", apikey_key="api_key", apikey_value="q9", apikey_in="query"), scopes, p4)
    assert ("api_key", "q9") in p4.query_params

    # OAuth 2.0 token fetch (Client Credentials + Auth Code) & application
    cc = fetch_oauth2_token(
        OAuth2TokenRequest(grant_type="client_credentials", token_url=f"{mock_http_server}/oauth/token", client_id="cid")
    )
    assert cc["access_token"] == "tok_cc_999"
    ac = fetch_oauth2_token(
        OAuth2TokenRequest(
            grant_type="authorization_code",
            token_url=f"{mock_http_server}/oauth/token",
            client_id="cid",
            code="authcode42",
        )
    )
    assert ac["access_token"] == "tok_ac_777"

    p5 = PreparedRequest(method="GET", url="https://example.test/api")
    apply_auth(AuthConfig(type="oauth2", oauth2_access_token=cc["access_token"]), scopes, p5)
    assert ("Authorization", "Bearer tok_cc_999") in p5.headers

    # AWS SigV4
    p6 = PreparedRequest(method="POST", url="https://api.us-east-1.amazonaws.com/items?b=2&a=1", body_bytes=b'{"x":1}')
    apply_auth(
        AuthConfig(
            type="awsv4",
            aws_access_key="AKIAEXAMPLE",
            aws_secret_key="secretkeyexample",
            aws_session_token="stoken",
            aws_region="us-east-1",
            aws_service="execute-api",
        ),
        scopes,
        p6,
    )
    hdr_map = {k.lower(): v for k, v in p6.headers}
    assert hdr_map["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIAEXAMPLE/")
    assert "Signature=" in hdr_map["authorization"]
    assert "x-amz-date" in hdr_map
    assert hdr_map["x-amz-security-token"] == "stoken"
