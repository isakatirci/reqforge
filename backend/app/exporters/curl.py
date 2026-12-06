"""Export RequestModel to a valid cURL command (template or variable-resolved)."""

from __future__ import annotations

from urllib.parse import urlencode, urlsplit, urlunsplit

from app.core.auth import apply_auth
from app.core.interfaces import PreparedRequest
from app.core.models import AuthConfig, RequestModel
from app.core.variables import VariableScopes


def _sh_quote(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


class CurlExporter:
    format_id = "curl"

    def export(
        self,
        req: RequestModel,
        *,
        scopes: VariableScopes | None = None,
        effective_auth: AuthConfig | None = None,
        resolve_vars: bool = False,
    ) -> str:
        def _val(s: str) -> str:
            return scopes.resolve(s) if (resolve_vars and scopes is not None) else s

        url = _val(req.url.strip())
        params = [(_val(p.key), _val(p.value)) for p in req.params if p.enabled and (p.key or p.value)]
        headers = [(_val(h.key), _val(h.value)) for h in req.headers if h.enabled and h.key.strip()]

        if effective_auth is not None and effective_auth.type not in ("inherit", "noauth"):
            tmp = PreparedRequest(method=req.method.upper(), url=url, headers=list(headers), query_params=list(params))
            apply_auth(effective_auth, scopes if (resolve_vars and scopes is not None) else VariableScopes(), tmp)
            headers = tmp.headers
            params = tmp.query_params

        if params:
            parts = urlsplit(url)
            extra = urlencode(params, doseq=True)
            new_q = f"{parts.query}&{extra}" if parts.query else extra
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, new_q, parts.fragment))

        parts_out: list[str] = ["curl"]
        method = (req.method or "GET").upper()
        if method != "GET":
            parts_out.append(f"-X {method}")
        if not req.settings.verify_ssl:
            parts_out.append("-k")
        if req.settings.follow_redirects:
            parts_out.append("-L")

        for k, v in headers:
            parts_out.append(f"-H {_sh_quote(f'{k}: {v}')}")

        if req.body.mode == "raw" and req.body.raw:
            parts_out.append(f"--data-raw {_sh_quote(_val(req.body.raw))}")
        elif req.body.mode == "urlencoded":
            for r in req.body.urlencoded:
                if r.enabled and r.key:
                    parts_out.append(f"--data-urlencode {_sh_quote(f'{_val(r.key)}={_val(r.value)}')}")
        elif req.body.mode == "formdata":
            for r in req.body.formdata:
                if r.enabled and r.key:
                    if r.type == "file":
                        parts_out.append(f"-F {_sh_quote(f'{_val(r.key)}=@{_val(r.value)}')}")
                    else:
                        parts_out.append(f"-F {_sh_quote(f'{_val(r.key)}={_val(r.value)}')}")
        elif req.body.mode == "binary" and req.body.binary_path:
            parts_out.append(f"--data-binary {_sh_quote('@' + _val(req.body.binary_path))}")

        parts_out.append(_sh_quote(url))
        return " \\\n  ".join(parts_out)
