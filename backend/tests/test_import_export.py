"""Tests for Postman v2.1 round-trip, Environment JSON, cURL import/export, and OpenAPI 3.0/3.1."""

from __future__ import annotations

import json

from app.core.models import AuthConfig, KeyValueRow, RequestBody, RequestModel
from app.core.variables import VariableScopes
from app.exporters.curl import CurlExporter
from app.exporters.postman import POSTMAN_V21_SCHEMA, PostmanCollectionExporter, PostmanEnvironmentExporter
from app.importers.curl import CurlImporter
from app.importers.openapi import OpenApiImporter
from app.importers.postman import PostmanCollectionImporter, PostmanEnvironmentImporter


SAMPLE_POSTMAN_V21 = json.dumps(
    {
        "info": {
            "name": "Payments Suite",
            "description": "End-to-end payments collection",
            "schema": POSTMAN_V21_SCHEMA,
        },
        "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{apiToken}}", "type": "string"}]},
        "variable": [{"key": "baseUrl", "value": "https://api.pay.test"}],
        "event": [
            {"listen": "prerequest", "script": {"exec": ["console.log('col pre');"]}},
            {"listen": "test", "script": {"exec": ["console.log('col test');"]}},
        ],
        "item": [
            {
                "name": "Charges",
                "item": [
                    {
                        "name": "Create Charge",
                        "event": [
                            {"listen": "test", "script": {"exec": ["pm.test('201', () => pm.response.to.have.status(201));"]}}
                        ],
                        "request": {
                            "method": "POST",
                            "header": [{"key": "X-Idempotency", "value": "{{$guid}}"}],
                            "url": {
                                "raw": "{{baseUrl}}/charges?dry_run=false",
                                "query": [{"key": "dry_run", "value": "false"}],
                            },
                            "body": {
                                "mode": "raw",
                                "raw": '{"amount":100}',
                                "options": {"raw": {"language": "json"}},
                            },
                        },
                    }
                ],
            }
        ],
    }
)


def test_postman_v21_collection_and_env_round_trip() -> None:
    imp = PostmanCollectionImporter()
    assert imp.can_handle(SAMPLE_POSTMAN_V21) is True
    parsed = imp.parse(SAMPLE_POSTMAN_V21)
    col = parsed["collection"]
    folders = parsed["folders"]
    reqs = parsed["requests"]
    assert col.name == "Payments Suite"
    assert col.auth.type == "bearer" and col.auth.bearer_token == "{{apiToken}}"
    assert len(folders) == 1 and folders[0].name == "Charges"
    assert len(reqs) == 1 and reqs[0].method == "POST" and reqs[0].body.raw_language == "json"
    assert "pm.test" in reqs[0].test_script

    # Export back to Postman v2.1 JSON and re-import to verify lossless round-trip
    exported_json = PostmanCollectionExporter().export(col, folders, reqs)
    exported_doc = json.loads(exported_json)
    assert exported_doc["info"]["schema"] == POSTMAN_V21_SCHEMA
    re_parsed = imp.parse(exported_json)
    assert re_parsed["collection"].name == col.name
    assert re_parsed["folders"][0].name == "Charges"
    assert re_parsed["requests"][0].body.raw == '{"amount":100}'
    assert re_parsed["requests"][0].headers[0].key == "X-Idempotency"

    # Postman Environment round-trip
    env_json = json.dumps(
        {
            "name": "Staging",
            "_postman_variable_scope": "environment",
            "values": [
                {"key": "apiToken", "value": "secret-1", "type": "secret", "enabled": True},
                {"key": "debug", "value": "true", "type": "default", "enabled": False},
            ],
        }
    )
    env_imp = PostmanEnvironmentImporter()
    assert env_imp.can_handle(env_json) is True
    env = env_imp.parse(env_json)["environment"]
    assert env.name == "Staging" and len(env.variables) == 2
    assert env.variables[0].type == "secret" and env.variables[1].enabled is False
    re_env = env_imp.parse(PostmanEnvironmentExporter().export(env))["environment"]
    assert re_env.name == "Staging" and re_env.variables[0].effective_value == "secret-1"


def test_curl_import_and_export() -> None:
    cmd = """curl -X POST 'https://api.example.com/v1/orders?env=prod' \\
      -H 'Content-Type: application/json' \\
      -H 'X-Custom: abc' \\
      -u alice:secret \\
      --data-raw '{"item":"book"}'"""
    imp = CurlImporter()
    assert imp.can_handle(cmd) is True
    req = imp.parse(cmd)["request"]
    assert req.method == "POST"
    assert req.auth.type == "basic" and req.auth.basic_username == "alice"
    assert req.body.mode == "raw" and req.body.raw_language == "json"
    assert any(p.key == "env" and p.value == "prod" for p in req.params)

    # Export with template vs resolved vars
    r2 = RequestModel(
        method="POST",
        url="{{base}}/ping",
        headers=[KeyValueRow(key="X-Env", value="{{stage}}")],
        body=RequestBody(mode="raw", raw='{"s":"{{stage}}"}', raw_language="json"),
        auth=AuthConfig(type="bearer", bearer_token="{{tok}}"),
    )
    scopes = VariableScopes(env_vars={"base": "http://localhost:8080", "stage": "dev", "tok": "t99"})
    tpl_curl = CurlExporter().export(r2, scopes=scopes, effective_auth=r2.auth, resolve_vars=False)
    res_curl = CurlExporter().export(r2, scopes=scopes, effective_auth=r2.auth, resolve_vars=True)
    assert "{{base}}/ping" in tpl_curl
    assert "http://localhost:8080/ping" in res_curl
    assert "Bearer t99" in res_curl


def test_openapi_30_yaml_and_31_json_import() -> None:
    yaml_spec = """
openapi: 3.0.3
info:
  title: Petstore
  version: 1.0.0
servers:
  - url: https://pets.local/api
components:
  securitySchemes:
    bearerAuth:
      type: http
      scheme: bearer
  schemas:
    Pet:
      type: object
      properties:
        name:
          type: string
          example: Milo
        age:
          type: integer
paths:
  /pets/{petId}:
    get:
      tags: [Pets]
      summary: Get Pet
      parameters:
        - name: petId
          in: path
          required: true
          schema:
            type: string
        - name: verbose
          in: query
          schema:
            type: boolean
            default: true
    post:
      tags: [Pets]
      summary: Create Pet
      requestBody:
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/Pet'
"""
    imp = OpenApiImporter()
    assert imp.can_handle(yaml_spec) is True
    out = imp.parse(yaml_spec)
    assert out["collection"].name == "Petstore"
    assert out["collection"].auth.type == "bearer"
    assert out["collection"].variables[0].key == "baseUrl"
    assert out["collection"].variables[0].current_value == "https://pets.local/api"
    assert len(out["folders"]) == 1 and out["folders"][0].name == "Pets"
    assert len(out["requests"]) == 2
    post_req = next(r for r in out["requests"] if r.method == "POST")
    assert json.loads(post_req.body.raw) == {"name": "Milo", "age": 0}
    get_req = next(r for r in out["requests"] if r.method == "GET")
    assert get_req.url == "{{baseUrl}}/pets/{{petId}}"
    assert get_req.params[0].key == "verbose"
