"""High-efficiency cURL command parser with precompiled tokenization."""

from __future__ import annotations

import json
import re
import shlex
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from app.core.models import AuthConfig, KeyValueRow, RequestBody, RequestModel, RequestSettings, new_id

_LINE_CONT_RE = re.compile(r"(?:\\|\^)\r?\n\s*")
_URL_CANDIDATE_RE = re.compile(r"^https?://", re.IGNORECASE)


def _tokenize_curl(raw: str) -> list[str]:
    cleaned = _LINE_CONT_RE.sub(" ", raw.strip())
    # Strip leading $ or > shell prompt if pasted directly
    if cleaned.startswith("$ "):
        cleaned = cleaned[2:].strip()
    try:
        return shlex.split(cleaned, posix=True)
    except ValueError:
        # Fallback for unbalanced Windows cmd quotes
        return shlex.split(cleaned, posix=False)


class CurlImporter:
    format_id = "curl"

    def can_handle(self, content: str) -> bool:
        stripped = content.lstrip()
        if stripped.startswith("$ "):
            stripped = stripped[2:].lstrip()
        return stripped.lower().startswith("curl ") or stripped.lower() == "curl"

    def parse(self, content: str) -> dict[str, Any]:
        tokens = _tokenize_curl(content)
        if not tokens or tokens[0].lower() not in ("curl", "curl.exe"):
            raise ValueError("Input does not start with a curl command")

        method: str | None = None
        url = ""
        headers: list[KeyValueRow] = []
        data_parts: list[str] = []
        urlencode_parts: list[KeyValueRow] = []
        form_parts: list[KeyValueRow] = []
        auth = AuthConfig(type="noauth")
        settings = RequestSettings()
        force_get = False

        i = 1
        while i < len(tokens):
            tok = tokens[i]
            if tok in ("-X", "--request") and i + 1 < len(tokens):
                method = tokens[i + 1].upper()
                i += 2
            elif tok.startswith("-X") and len(tok) > 2:
                method = tok[2:].upper()
                i += 1
            elif tok in ("-H", "--header") and i + 1 < len(tokens):
                hdr = tokens[i + 1]
                if ":" in hdr:
                    k, v = hdr.split(":", 1)
                    headers.append(KeyValueRow(key=k.strip(), value=v.strip()))
                i += 2
            elif tok in ("-A", "--user-agent") and i + 1 < len(tokens):
                headers.append(KeyValueRow(key="User-Agent", value=tokens[i + 1]))
                i += 2
            elif tok in ("-b", "--cookie") and i + 1 < len(tokens):
                headers.append(KeyValueRow(key="Cookie", value=tokens[i + 1]))
                i += 2
            elif tok in ("-u", "--user") and i + 1 < len(tokens):
                creds = tokens[i + 1]
                user, _, pwd = creds.partition(":")
                auth = AuthConfig(type="basic", basic_username=user, basic_password=pwd)
                i += 2
            elif tok in ("-d", "--data", "--data-raw", "--data-binary", "--data-ascii") and i + 1 < len(tokens):
                data_parts.append(tokens[i + 1])
                i += 2
            elif tok == "--data-urlencode" and i + 1 < len(tokens):
                part = tokens[i + 1]
                k, _, v = part.partition("=")
                urlencode_parts.append(KeyValueRow(key=k, value=v))
                i += 2
            elif tok in ("-F", "--form") and i + 1 < len(tokens):
                part = tokens[i + 1]
                k, _, v = part.partition("=")
                if v.startswith("@"):
                    form_parts.append(KeyValueRow(key=k, value=v[1:], type="file"))
                else:
                    form_parts.append(KeyValueRow(key=k, value=v, type="text"))
                i += 2
            elif tok in ("-G", "--get"):
                force_get = True
                i += 1
            elif tok in ("-k", "--insecure"):
                settings.verify_ssl = False
                i += 1
            elif tok in ("-L", "--location"):
                settings.follow_redirects = True
                i += 1
            elif tok in ("-I", "--head"):
                method = "HEAD"
                i += 1
            elif tok == "--url" and i + 1 < len(tokens):
                url = tokens[i + 1]
                i += 2
            elif tok in ("-m", "--max-time") and i + 1 < len(tokens):
                try:
                    settings.timeout_ms = max(100, int(float(tokens[i + 1]) * 1000))
                except ValueError:
                    pass
                i += 2
            elif tok.startswith("-"):
                # Skip unknown flags; skip next token if it looks like an option arg for common value flags
                if tok in ("-o", "--output", "-e", "--referer", "--connect-timeout", "--max-redirs") and i + 1 < len(tokens):
                    i += 2
                else:
                    i += 1
            else:
                if not url or _URL_CANDIDATE_RE.match(tok):
                    url = tok
                i += 1

        if not url:
            raise ValueError("No URL found in cURL command")

        # Extract Authorization: Bearer header into auth config if present cleanly? Keep header intact for fidelity.
        parsed_url = urlsplit(url)
        params = [KeyValueRow(key=k, value=v) for k, v in parse_qsl(parsed_url.query, keep_blank_values=True)]

        body = RequestBody(mode="none")
        if force_get and (data_parts or urlencode_parts):
            for dp in data_parts:
                for k, v in parse_qsl(dp, keep_blank_values=True):
                    params.append(KeyValueRow(key=k, value=v))
            params.extend(urlencode_parts)
            method = method or "GET"
        elif form_parts:
            body = RequestBody(mode="formdata", formdata=form_parts)
            method = method or "POST"
        elif urlencode_parts and not data_parts:
            body = RequestBody(mode="urlencoded", urlencoded=urlencode_parts)
            method = method or "POST"
        elif data_parts:
            joined = "&".join(data_parts)
            ct = next((h.value.lower() for h in headers if h.key.lower() == "content-type"), "")
            if "application/x-www-form-urlencoded" in ct:
                rows = [KeyValueRow(key=k, value=v) for k, v in parse_qsl(joined, keep_blank_values=True)]
                body = RequestBody(mode="urlencoded", urlencoded=rows)
            else:
                lang = "text"
                if "json" in ct:
                    lang = "json"
                elif "xml" in ct:
                    lang = "xml"
                elif "html" in ct:
                    lang = "html"
                else:
                    try:
                        json.loads(joined)
                        lang = "json"
                    except Exception:
                        pass
                body = RequestBody(mode="raw", raw=joined, raw_language=lang)  # type: ignore[arg-type]
            method = method or "POST"

        req = RequestModel(
            id=new_id(),
            name=parsed_url.path.strip("/") or parsed_url.netloc or "Imported cURL",
            method=(method or "GET").upper(),
            url=url,
            params=params,
            headers=headers,
            body=body,
            auth=auth,
            settings=settings,
        )
        return {"kind": "request", "request": req, "warnings": []}
