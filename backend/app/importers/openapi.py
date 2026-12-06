"""OpenAPI 3.0 / 3.1 (JSON & YAML) importer grouped by tags into a ReqForge Collection."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

import yaml

from app.core.models import (
    AuthConfig,
    CollectionModel,
    FolderModel,
    KeyValueRow,
    RequestBody,
    RequestModel,
    VariableItem,
    new_id,
)

_HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")
_PATH_PARAM_RE = re.compile(r"\{([^{}]+)\}")


def _load_spec(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("{"):
        data = json.loads(text)
    else:
        data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("OpenAPI document must be a JSON or YAML mapping")
    return data


def _resolve_ref(doc: dict[str, Any], obj: Any, seen: set[str] | None = None) -> Any:
    if not isinstance(obj, dict) or "$ref" not in obj:
        return obj
    ref = str(obj["$ref"])
    if not ref.startswith("#/"):
        return obj
    seen = set(seen or set())
    if ref in seen:
        return {}
    seen.add(ref)
    cur: Any = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return {}
    return _resolve_ref(doc, cur, seen)


def _sample_from_schema(doc: dict[str, Any], schema: Any, depth: int = 0) -> Any:
    if depth > 5 or not isinstance(schema, dict):
        return None
    schema = _resolve_ref(doc, schema)
    if not isinstance(schema, dict):
        return None
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    if "enum" in schema and isinstance(schema["enum"], list) and schema["enum"]:
        return schema["enum"][0]
    if "allOf" in schema and isinstance(schema["allOf"], list):
        merged: dict[str, Any] = {}
        for sub in schema["allOf"]:
            val = _sample_from_schema(doc, sub, depth + 1)
            if isinstance(val, dict):
                merged.update(val)
        return merged
    if "oneOf" in schema and isinstance(schema["oneOf"], list) and schema["oneOf"]:
        return _sample_from_schema(doc, schema["oneOf"][0], depth + 1)
    if "anyOf" in schema and isinstance(schema["anyOf"], list) and schema["anyOf"]:
        return _sample_from_schema(doc, schema["anyOf"][0], depth + 1)

    stype = schema.get("type")
    if isinstance(stype, list):
        # OpenAPI 3.1 nullable array types like ["string", "null"]
        stype = next((t for t in stype if t != "null"), "string")
    if stype == "object" or "properties" in schema:
        out: dict[str, Any] = {}
        for prop_name, prop_schema in (schema.get("properties") or {}).items():
            out[prop_name] = _sample_from_schema(doc, prop_schema, depth + 1)
        return out
    if stype == "array":
        item_sample = _sample_from_schema(doc, schema.get("items") or {}, depth + 1)
        return [item_sample] if item_sample is not None else []
    if stype == "integer":
        return 0
    if stype == "number":
        return 0.0
    if stype == "boolean":
        return True
    fmt = schema.get("format", "")
    if fmt == "email":
        return "user@example.com"
    if fmt == "uuid":
        return "00000000-0000-0000-0000-000000000000"
    if fmt == "date-time":
        return "2026-01-01T00:00:00Z"
    if fmt == "date":
        return "2026-01-01"
    return "string"


def _extract_collection_auth(doc: dict[str, Any]) -> AuthConfig:
    schemes = ((doc.get("components") or {}).get("securitySchemes")) or {}
    if not isinstance(schemes, dict):
        return AuthConfig(type="noauth")
    for raw_scheme in schemes.values():
        scheme = _resolve_ref(doc, raw_scheme)
        if not isinstance(scheme, dict):
            continue
        stype = str(scheme.get("type", "")).lower()
        if stype == "http":
            http_scheme = str(scheme.get("scheme", "")).lower()
            if http_scheme == "bearer":
                return AuthConfig(type="bearer", bearer_token="{{bearerToken}}")
            if http_scheme == "basic":
                return AuthConfig(type="basic", basic_username="{{username}}", basic_password="{{password}}")
        elif stype == "apikey":
            loc = "query" if str(scheme.get("in", "header")).lower() == "query" else "header"
            return AuthConfig(
                type="apikey",
                apikey_key=str(scheme.get("name") or "X-API-Key"),
                apikey_value="{{apiKey}}",
                apikey_in=loc,
            )
    return AuthConfig(type="noauth")


class OpenApiImporter:
    format_id = "openapi"

    def can_handle(self, content: str) -> bool:
        try:
            doc = _load_spec(content)
        except Exception:
            return False
        version = str(doc.get("openapi") or "")
        return version.startswith("3.") and isinstance(doc.get("paths"), dict)

    def parse(self, content: str) -> dict[str, Any]:
        doc = _load_spec(content)
        version = str(doc.get("openapi") or "")
        if not version.startswith("3."):
            raise ValueError(f"Unsupported OpenAPI version '{version}' (expected 3.0 or 3.1)")

        info = doc.get("info") or {}
        servers = doc.get("servers") or []
        base_url = "https://api.example.com"
        if isinstance(servers, list) and servers and isinstance(servers[0], dict) and servers[0].get("url"):
            base_url = str(servers[0]["url"]).rstrip("/")

        col = CollectionModel(
            id=new_id(),
            name=str(info.get("title") or "Imported OpenAPI"),
            description=str(info.get("description") or ""),
            auth=_extract_collection_auth(doc),
            variables=[VariableItem(key="baseUrl", initial_value=base_url, current_value=base_url)],
        )

        folders_by_tag: dict[str, FolderModel] = {}
        folders: list[FolderModel] = []
        requests: list[RequestModel] = []

        def _get_or_create_tag_folder(tag_name: str) -> FolderModel:
            if tag_name not in folders_by_tag:
                f = FolderModel(
                    id=new_id(),
                    collection_id=col.id,
                    parent_folder_id=None,
                    name=tag_name,
                    sort_order=len(folders),
                )
                folders_by_tag[tag_name] = f
                folders.append(f)
            return folders_by_tag[tag_name]

        paths = doc.get("paths") or {}
        req_idx = 0
        for raw_path, path_item_raw in paths.items():
            path_item = _resolve_ref(doc, path_item_raw)
            if not isinstance(path_item, dict):
                continue
            path_level_params = path_item.get("parameters") or []
            for method in _HTTP_METHODS:
                op = path_item.get(method)
                if not isinstance(op, dict):
                    continue

                tags = op.get("tags")
                folder_id: Optional[str] = None
                if isinstance(tags, list) and tags:
                    folder_id = _get_or_create_tag_folder(str(tags[0])).id

                # Merge path-level and operation-level parameters
                all_params = list(path_level_params) + list(op.get("parameters") or [])
                query_rows: list[KeyValueRow] = []
                header_rows: list[KeyValueRow] = []
                path_defaults: dict[str, str] = {}

                for raw_p in all_params:
                    p = _resolve_ref(doc, raw_p)
                    if not isinstance(p, dict):
                        continue
                    pname = str(p.get("name") or "")
                    pin = str(p.get("in") or "").lower()
                    if not pname:
                        continue
                    sample_val = p.get("example")
                    if sample_val is None and isinstance(p.get("schema"), dict):
                        sample_val = _sample_from_schema(doc, p["schema"])
                    val_str = "" if sample_val is None else str(sample_val)
                    desc = str(p.get("description") or "")
                    if pin == "query":
                        query_rows.append(
                            KeyValueRow(key=pname, value=val_str, description=desc, enabled=bool(p.get("required", True)))
                        )
                    elif pin == "header":
                        header_rows.append(
                            KeyValueRow(key=pname, value=val_str, description=desc, enabled=bool(p.get("required", True)))
                        )
                    elif pin == "path":
                        path_defaults[pname] = val_str or f"{{{{{pname}}}}}"

                # Replace OpenAPI {param} with {{param}} template variables (or example if needed)
                resolved_path = _PATH_PARAM_RE.sub(lambda m: f"{{{{{m.group(1)}}}}}", str(raw_path))
                full_url = f"{{{{baseUrl}}}}{resolved_path}"

                # Request body
                body = RequestBody(mode="none")
                req_body_raw = _resolve_ref(doc, op.get("requestBody"))
                if isinstance(req_body_raw, dict):
                    content_map = req_body_raw.get("content") or {}
                    if isinstance(content_map, dict):
                        if "application/json" in content_map:
                            media = content_map["application/json"] or {}
                            sample = media.get("example")
                            if sample is None and isinstance(media.get("examples"), dict) and media["examples"]:
                                first_ex = _resolve_ref(doc, next(iter(media["examples"].values())))
                                if isinstance(first_ex, dict):
                                    sample = first_ex.get("value")
                            if sample is None and isinstance(media.get("schema"), dict):
                                sample = _sample_from_schema(doc, media["schema"])
                            body = RequestBody(
                                mode="raw",
                                raw=json.dumps(sample if sample is not None else {}, indent=2),
                                raw_language="json",
                            )
                        elif "application/x-www-form-urlencoded" in content_map:
                            media = content_map["application/x-www-form-urlencoded"] or {}
                            sample = _sample_from_schema(doc, media.get("schema") or {})
                            rows = (
                                [KeyValueRow(key=str(k), value=str(v)) for k, v in sample.items()]
                                if isinstance(sample, dict)
                                else []
                            )
                            body = RequestBody(mode="urlencoded", urlencoded=rows)
                        elif "multipart/form-data" in content_map:
                            media = content_map["multipart/form-data"] or {}
                            sample = _sample_from_schema(doc, media.get("schema") or {})
                            rows = (
                                [KeyValueRow(key=str(k), value=str(v)) for k, v in sample.items()]
                                if isinstance(sample, dict)
                                else []
                            )
                            body = RequestBody(mode="formdata", formdata=rows)

                req_name = str(op.get("summary") or op.get("operationId") or f"{method.upper()} {raw_path}")
                requests.append(
                    RequestModel(
                        id=new_id(),
                        collection_id=col.id,
                        folder_id=folder_id,
                        name=req_name,
                        method=method.upper(),
                        url=full_url,
                        params=query_rows,
                        headers=header_rows,
                        body=body,
                        auth=AuthConfig(type="inherit"),
                        sort_order=req_idx,
                    )
                )
                req_idx += 1

        return {"kind": "collection", "collection": col, "folders": folders, "requests": requests, "warnings": []}
