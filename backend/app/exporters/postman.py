"""Postman Collection v2.1 JSON and Postman Environment JSON exporters."""

from __future__ import annotations

import json
from typing import Any, Optional
from urllib.parse import urlsplit

from app.core.models import (
    AuthConfig,
    CollectionModel,
    EnvironmentModel,
    FolderModel,
    RequestBody,
    RequestModel,
    VariableItem,
)

POSTMAN_V21_SCHEMA = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"


def _export_auth(auth: AuthConfig) -> Optional[dict[str, Any]]:
    if auth.type == "inherit":
        return None
    if auth.type == "noauth":
        return {"type": "noauth"}
    if auth.type == "bearer":
        return {"type": "bearer", "bearer": [{"key": "token", "value": auth.bearer_token, "type": "string"}]}
    if auth.type == "basic":
        return {
            "type": "basic",
            "basic": [
                {"key": "username", "value": auth.basic_username, "type": "string"},
                {"key": "password", "value": auth.basic_password, "type": "string"},
            ],
        }
    if auth.type == "apikey":
        return {
            "type": "apikey",
            "apikey": [
                {"key": "key", "value": auth.apikey_key, "type": "string"},
                {"key": "value", "value": auth.apikey_value, "type": "string"},
                {"key": "in", "value": auth.apikey_in, "type": "string"},
            ],
        }
    if auth.type == "oauth2":
        return {
            "type": "oauth2",
            "oauth2": [
                {"key": "accessToken", "value": auth.oauth2_access_token, "type": "string"},
                {"key": "headerPrefix", "value": auth.oauth2_header_prefix, "type": "string"},
                {"key": "accessTokenUrl", "value": auth.oauth2_token_url, "type": "string"},
                {"key": "authUrl", "value": auth.oauth2_auth_url, "type": "string"},
                {"key": "clientId", "value": auth.oauth2_client_id, "type": "string"},
                {"key": "clientSecret", "value": auth.oauth2_client_secret, "type": "string"},
                {"key": "scope", "value": auth.oauth2_scope, "type": "string"},
            ],
        }
    if auth.type == "awsv4":
        return {
            "type": "awsv4",
            "awsv4": [
                {"key": "accessKey", "value": auth.aws_access_key, "type": "string"},
                {"key": "secretKey", "value": auth.aws_secret_key, "type": "string"},
                {"key": "sessionToken", "value": auth.aws_session_token, "type": "string"},
                {"key": "region", "value": auth.aws_region, "type": "string"},
                {"key": "service", "value": auth.aws_service, "type": "string"},
            ],
        }
    return None


def _export_events(pre: str, test: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if pre.strip():
        events.append({"listen": "prerequest", "script": {"type": "text/javascript", "exec": pre.splitlines()}})
    if test.strip():
        events.append({"listen": "test", "script": {"type": "text/javascript", "exec": test.splitlines()}})
    return events


def _export_variables(variables: list[VariableItem]) -> list[dict[str, Any]]:
    return [
        {
            "key": v.key,
            "value": v.effective_value,
            "type": v.type,
            "disabled": not v.enabled,
        }
        for v in variables
        if v.key
    ]


def _export_body(body: RequestBody) -> Optional[dict[str, Any]]:
    if body.mode == "none":
        return None
    if body.mode == "raw":
        return {
            "mode": "raw",
            "raw": body.raw,
            "options": {"raw": {"language": body.raw_language}},
        }
    if body.mode == "urlencoded":
        return {
            "mode": "urlencoded",
            "urlencoded": [
                {"key": r.key, "value": r.value, "description": r.description, "disabled": not r.enabled, "type": "text"}
                for r in body.urlencoded
            ],
        }
    if body.mode == "formdata":
        items = []
        for r in body.formdata:
            if r.type == "file":
                items.append({"key": r.key, "src": r.value, "description": r.description, "disabled": not r.enabled, "type": "file"})
            else:
                items.append({"key": r.key, "value": r.value, "description": r.description, "disabled": not r.enabled, "type": "text"})
        return {"mode": "formdata", "formdata": items}
    if body.mode == "binary":
        return {"mode": "file", "file": {"src": body.binary_path}}
    return None


def _export_url(req: RequestModel) -> dict[str, Any]:
    parts = urlsplit(req.url)
    url_obj: dict[str, Any] = {"raw": req.url}
    if parts.scheme:
        url_obj["protocol"] = parts.scheme
    if parts.netloc:
        url_obj["host"] = parts.netloc.split(".")
    if parts.path:
        url_obj["path"] = [seg for seg in parts.path.split("/") if seg]
    if req.params:
        url_obj["query"] = [
            {"key": p.key, "value": p.value, "description": p.description, "disabled": not p.enabled}
            for p in req.params
        ]
    return url_obj


class PostmanCollectionExporter:
    format_id = "postman_collection_v21"

    def export(
        self,
        collection: CollectionModel,
        folders: list[FolderModel],
        requests: list[RequestModel],
    ) -> str:
        folders_by_parent: dict[Optional[str], list[FolderModel]] = {}
        for f in sorted(folders, key=lambda x: x.sort_order):
            folders_by_parent.setdefault(f.parent_folder_id, []).append(f)

        reqs_by_folder: dict[Optional[str], list[RequestModel]] = {}
        for r in sorted(requests, key=lambda x: x.sort_order):
            reqs_by_folder.setdefault(r.folder_id, []).append(r)

        def _build_req_item(r: RequestModel) -> dict[str, Any]:
            req_dict: dict[str, Any] = {
                "method": r.method,
                "header": [
                    {"key": h.key, "value": h.value, "description": h.description, "disabled": not h.enabled}
                    for h in r.headers
                ],
                "url": _export_url(r),
            }
            body_out = _export_body(r.body)
            if body_out is not None:
                req_dict["body"] = body_out
            auth_out = _export_auth(r.auth)
            if auth_out is not None:
                req_dict["auth"] = auth_out
            item: dict[str, Any] = {"name": r.name, "request": req_dict, "response": []}
            evs = _export_events(r.pre_request_script, r.test_script)
            if evs:
                item["event"] = evs
            return item

        def _build_items(parent_id: Optional[str]) -> list[dict[str, Any]]:
            items: list[dict[str, Any]] = []
            for f in folders_by_parent.get(parent_id, []):
                folder_item: dict[str, Any] = {
                    "name": f.name,
                    "description": f.description,
                    "item": _build_items(f.id),
                }
                auth_out = _export_auth(f.auth)
                if auth_out is not None:
                    folder_item["auth"] = auth_out
                if f.variables:
                    folder_item["variable"] = _export_variables(f.variables)
                evs = _export_events(f.pre_request_script, f.test_script)
                if evs:
                    folder_item["event"] = evs
                items.append(folder_item)
            for r in reqs_by_folder.get(parent_id, []):
                items.append(_build_req_item(r))
            return items

        doc: dict[str, Any] = {
            "info": {
                "_postman_id": collection.id,
                "name": collection.name,
                "description": collection.description,
                "schema": POSTMAN_V21_SCHEMA,
            },
            "item": _build_items(None),
        }
        col_auth = _export_auth(collection.auth)
        if col_auth is not None:
            doc["auth"] = col_auth
        if collection.variables:
            doc["variable"] = _export_variables(collection.variables)
        col_evs = _export_events(collection.pre_request_script, collection.test_script)
        if col_evs:
            doc["event"] = col_evs
        return json.dumps(doc, indent=2)


class PostmanEnvironmentExporter:
    format_id = "postman_environment"

    def export(self, env: EnvironmentModel) -> str:
        doc = {
            "id": env.id,
            "name": env.name,
            "values": [
                {
                    "key": v.key,
                    "value": v.effective_value,
                    "type": v.type,
                    "enabled": v.enabled,
                }
                for v in env.variables
                if v.key
            ],
            "_postman_variable_scope": "environment",
            "_postman_exported_using": "ReqForge/0.1.0",
        }
        return json.dumps(doc, indent=2)
