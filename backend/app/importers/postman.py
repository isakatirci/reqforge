"""Postman Collection v2.0 / v2.1 and Postman Environment JSON importers."""

from __future__ import annotations

import json
from typing import Any, Optional

from app.core.models import (
    AuthConfig,
    CollectionModel,
    EnvironmentModel,
    FolderModel,
    KeyValueRow,
    RequestBody,
    RequestModel,
    VariableItem,
    new_id,
)


def _kv_from_postman_auth_array(items: Any) -> dict[str, str]:
    """Handle both Postman v2.1 [{key, value}] array and v2.0 {key: value} object."""
    if isinstance(items, dict):
        return {str(k): str(v) for k, v in items.items() if v is not None}
    out: dict[str, str] = {}
    if isinstance(items, list):
        for entry in items:
            if isinstance(entry, dict) and entry.get("key"):
                out[str(entry["key"])] = "" if entry.get("value") is None else str(entry["value"])
    return out


def _parse_auth(raw_auth: Any, default_type: str = "inherit") -> AuthConfig:
    if not isinstance(raw_auth, dict) or not raw_auth.get("type"):
        return AuthConfig(type=default_type)  # type: ignore[arg-type]
    atype = str(raw_auth["type"]).lower()
    if atype == "noauth":
        return AuthConfig(type="noauth")
    if atype == "bearer":
        kv = _kv_from_postman_auth_array(raw_auth.get("bearer"))
        return AuthConfig(type="bearer", bearer_token=kv.get("token", ""))
    if atype == "basic":
        kv = _kv_from_postman_auth_array(raw_auth.get("basic"))
        return AuthConfig(type="basic", basic_username=kv.get("username", ""), basic_password=kv.get("password", ""))
    if atype == "apikey":
        kv = _kv_from_postman_auth_array(raw_auth.get("apikey"))
        loc = "query" if kv.get("in", "header").lower() == "query" else "header"
        return AuthConfig(type="apikey", apikey_key=kv.get("key", ""), apikey_value=kv.get("value", ""), apikey_in=loc)
    if atype == "oauth2":
        kv = _kv_from_postman_auth_array(raw_auth.get("oauth2"))
        return AuthConfig(
            type="oauth2",
            oauth2_access_token=kv.get("accessToken", ""),
            oauth2_header_prefix=kv.get("headerPrefix", "Bearer") or "Bearer",
            oauth2_token_url=kv.get("accessTokenUrl", ""),
            oauth2_auth_url=kv.get("authUrl", ""),
            oauth2_client_id=kv.get("clientId", ""),
            oauth2_client_secret=kv.get("clientSecret", ""),
            oauth2_scope=kv.get("scope", ""),
        )
    if atype == "awsv4":
        kv = _kv_from_postman_auth_array(raw_auth.get("awsv4"))
        return AuthConfig(
            type="awsv4",
            aws_access_key=kv.get("accessKey", ""),
            aws_secret_key=kv.get("secretKey", ""),
            aws_session_token=kv.get("sessionToken", ""),
            aws_region=kv.get("region", "us-east-1") or "us-east-1",
            aws_service=kv.get("service", "execute-api") or "execute-api",
        )
    return AuthConfig(type=default_type)  # type: ignore[arg-type]


def _extract_scripts(events: Any) -> tuple[str, str]:
    pre_parts: list[str] = []
    test_parts: list[str] = []
    if not isinstance(events, list):
        return "", ""
    for ev in events:
        if not isinstance(ev, dict):
            continue
        listen = ev.get("listen")
        script = ev.get("script") or {}
        exec_val = script.get("exec")
        if isinstance(exec_val, list):
            code = "\n".join(str(line) for line in exec_val)
        elif isinstance(exec_val, str):
            code = exec_val
        else:
            code = ""
        if listen == "prerequest" and code:
            pre_parts.append(code)
        elif listen == "test" and code:
            test_parts.append(code)
    return "\n".join(pre_parts), "\n".join(test_parts)


def _parse_variables(raw_vars: Any) -> list[VariableItem]:
    out: list[VariableItem] = []
    if not isinstance(raw_vars, list):
        return out
    for v in raw_vars:
        if not isinstance(v, dict):
            continue
        key = str(v.get("key") or "")
        if not key:
            continue
        val = "" if v.get("value") is None else str(v.get("value"))
        vtype = "secret" if str(v.get("type", "")).lower() == "secret" else "default"
        enabled = not bool(v.get("disabled", False)) and bool(v.get("enabled", True))
        out.append(VariableItem(key=key, initial_value=val, current_value=val, type=vtype, enabled=enabled))
    return out


def _parse_url_and_params(raw_url: Any) -> tuple[str, list[KeyValueRow]]:
    if isinstance(raw_url, str):
        return raw_url, []
    if not isinstance(raw_url, dict):
        return "", []
    url_str = str(raw_url.get("raw") or "")
    params: list[KeyValueRow] = []
    for q in raw_url.get("query") or []:
        if not isinstance(q, dict):
            continue
        params.append(
            KeyValueRow(
                key=str(q.get("key") or ""),
                value="" if q.get("value") is None else str(q.get("value")),
                description=str(q.get("description") or ""),
                enabled=not bool(q.get("disabled", False)),
            )
        )
    if not url_str:
        proto = raw_url.get("protocol") or "https"
        host = raw_url.get("host")
        host_str = ".".join(host) if isinstance(host, list) else str(host or "")
        path = raw_url.get("path")
        path_str = "/".join(str(p) for p in path) if isinstance(path, list) else str(path or "")
        if host_str:
            url_str = f"{proto}://{host_str}" + (f"/{path_str.lstrip('/')}" if path_str else "")
    return url_str, params


def _parse_body(raw_body: Any) -> RequestBody:
    if not isinstance(raw_body, dict) or not raw_body.get("mode"):
        return RequestBody(mode="none")
    mode = str(raw_body["mode"]).lower()
    if mode == "raw":
        lang = "text"
        opts = raw_body.get("options") or {}
        raw_opts = opts.get("raw") or {}
        if isinstance(raw_opts, dict) and raw_opts.get("language"):
            cand = str(raw_opts["language"]).lower()
            if cand in ("json", "xml", "html", "javascript", "text"):
                lang = cand
        return RequestBody(mode="raw", raw=str(raw_body.get("raw") or ""), raw_language=lang)  # type: ignore[arg-type]
    if mode == "urlencoded":
        rows = [
            KeyValueRow(
                key=str(r.get("key") or ""),
                value="" if r.get("value") is None else str(r.get("value")),
                description=str(r.get("description") or ""),
                enabled=not bool(r.get("disabled", False)),
            )
            for r in (raw_body.get("urlencoded") or [])
            if isinstance(r, dict)
        ]
        return RequestBody(mode="urlencoded", urlencoded=rows)
    if mode == "formdata":
        rows = []
        for r in raw_body.get("formdata") or []:
            if not isinstance(r, dict):
                continue
            ftype = "file" if str(r.get("type", "text")).lower() == "file" else "text"
            val = r.get("src") if ftype == "file" else r.get("value")
            if isinstance(val, list):
                val = val[0] if val else ""
            rows.append(
                KeyValueRow(
                    key=str(r.get("key") or ""),
                    value="" if val is None else str(val),
                    description=str(r.get("description") or ""),
                    enabled=not bool(r.get("disabled", False)),
                    type=ftype,
                )
            )
        return RequestBody(mode="formdata", formdata=rows)
    if mode == "file":
        fobj = raw_body.get("file") or {}
        src = fobj.get("src") if isinstance(fobj, dict) else ""
        return RequestBody(mode="binary", binary_path=str(src or ""))
    return RequestBody(mode="none")


class PostmanCollectionImporter:
    format_id = "postman_collection"

    def can_handle(self, content: str) -> bool:
        try:
            data = json.loads(content)
        except Exception:
            return False
        if not isinstance(data, dict):
            return False
        info = data.get("info")
        if isinstance(info, dict) and ("schema" in info or "item" in data):
            schema = str(info.get("schema") or "")
            if "postman" in schema.lower() or isinstance(data.get("item"), list):
                return True
        return False

    def parse(self, content: str) -> dict[str, Any]:
        data = json.loads(content)
        if not isinstance(data, dict) or not isinstance(data.get("info"), dict):
            raise ValueError("Invalid Postman Collection JSON: missing 'info'")
        info = data["info"]
        pre_s, test_s = _extract_scripts(data.get("event"))
        col = CollectionModel(
            id=new_id(),
            name=str(info.get("name") or "Imported Collection"),
            description=str(info.get("description") or "") if isinstance(info.get("description"), str) else "",
            auth=_parse_auth(data.get("auth"), default_type="noauth"),
            variables=_parse_variables(data.get("variable")),
            pre_request_script=pre_s,
            test_script=test_s,
        )
        folders: list[FolderModel] = []
        requests: list[RequestModel] = []

        def _walk(items: list[Any], parent_folder_id: Optional[str]) -> None:
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                if "item" in item and isinstance(item["item"], list) and "request" not in item:
                    f_pre, f_test = _extract_scripts(item.get("event"))
                    folder = FolderModel(
                        id=new_id(),
                        collection_id=col.id,
                        parent_folder_id=parent_folder_id,
                        name=str(item.get("name") or "Folder"),
                        description=str(item.get("description") or "") if isinstance(item.get("description"), str) else "",
                        auth=_parse_auth(item.get("auth"), default_type="inherit"),
                        variables=_parse_variables(item.get("variable")),
                        pre_request_script=f_pre,
                        test_script=f_test,
                        sort_order=idx,
                    )
                    folders.append(folder)
                    _walk(item["item"], folder.id)
                elif "request" in item:
                    raw_req = item["request"]
                    if isinstance(raw_req, str):
                        raw_req = {"method": "GET", "url": raw_req}
                    if not isinstance(raw_req, dict):
                        continue
                    url_str, params = _parse_url_and_params(raw_req.get("url"))
                    headers: list[KeyValueRow] = []
                    for h in raw_req.get("header") or []:
                        if isinstance(h, dict):
                            headers.append(
                                KeyValueRow(
                                    key=str(h.get("key") or ""),
                                    value="" if h.get("value") is None else str(h.get("value")),
                                    description=str(h.get("description") or ""),
                                    enabled=not bool(h.get("disabled", False)),
                                )
                            )
                    r_pre, r_test = _extract_scripts(item.get("event"))
                    req_model = RequestModel(
                        id=new_id(),
                        collection_id=col.id,
                        folder_id=parent_folder_id,
                        name=str(item.get("name") or url_str or "Request"),
                        method=str(raw_req.get("method") or "GET").upper(),
                        url=url_str,
                        params=params,
                        headers=headers,
                        body=_parse_body(raw_req.get("body")),
                        auth=_parse_auth(raw_req.get("auth"), default_type="inherit"),
                        pre_request_script=r_pre,
                        test_script=r_test,
                        sort_order=idx,
                    )
                    requests.append(req_model)

        _walk(data.get("item") or [], None)
        return {"kind": "collection", "collection": col, "folders": folders, "requests": requests, "warnings": []}


class PostmanEnvironmentImporter:
    format_id = "postman_environment"

    def can_handle(self, content: str) -> bool:
        try:
            data = json.loads(content)
        except Exception:
            return False
        if not isinstance(data, dict):
            return False
        return (
            isinstance(data.get("values"), list)
            and ("name" in data or data.get("_postman_variable_scope") == "environment")
        )

    def parse(self, content: str) -> dict[str, Any]:
        data = json.loads(content)
        if not isinstance(data, dict) or not isinstance(data.get("values"), list):
            raise ValueError("Invalid Postman Environment JSON: missing 'values'")
        variables: list[VariableItem] = []
        for entry in data["values"]:
            if not isinstance(entry, dict) or not entry.get("key"):
                continue
            val = "" if entry.get("value") is None else str(entry["value"])
            vtype = "secret" if str(entry.get("type", "")).lower() == "secret" else "default"
            variables.append(
                VariableItem(
                    key=str(entry["key"]),
                    initial_value=val,
                    current_value=val,
                    type=vtype,
                    enabled=bool(entry.get("enabled", True)),
                )
            )
        env = EnvironmentModel(id=new_id(), name=str(data.get("name") or "Imported Environment"), variables=variables)
        return {"kind": "environment", "environment": env, "warnings": []}
