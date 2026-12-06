"""Authentication signer pipeline (Inherit, NoAuth, Bearer, Basic, API Key, OAuth2, AWS SigV4)."""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, quote, urlsplit

import httpx

from app.core.interfaces import AuthProvider, PreparedRequest
from app.core.models import AuthConfig, FolderModel, OAuth2TokenRequest
from app.core.variables import VariableScopes


def _set_header(headers: list[tuple[str, str]], name: str, value: str) -> None:
    lower = name.lower()
    for i, (k, _) in enumerate(headers):
        if k.lower() == lower:
            headers[i] = (name, value)
            return
    headers.append((name, value))


def _resolve_auth_fields(auth: AuthConfig, scopes: VariableScopes) -> AuthConfig:
    """Resolve {{variables}} in all string fields of AuthConfig."""
    data = auth.model_dump()
    for k, v in data.items():
        if isinstance(v, str) and "{{" in v:
            data[k] = scopes.resolve(v)
    return AuthConfig.model_validate(data)


def resolve_effective_auth(
    request_auth: AuthConfig,
    folder_chain: list[FolderModel],
    collection_auth: AuthConfig | None,
) -> AuthConfig:
    """Resolve 'inherit' walking Request -> Leaf Folder -> ... -> Root Folder -> Collection -> NoAuth."""
    if request_auth.type != "inherit":
        return request_auth
    for folder in reversed(folder_chain):
        if folder.auth.type != "inherit":
            return folder.auth
    if collection_auth is not None and collection_auth.type != "inherit":
        return collection_auth
    return AuthConfig(type="noauth")


class NoAuthProvider:
    auth_type = "noauth"

    def apply(self, auth: AuthConfig, prepared: PreparedRequest) -> None:
        return None


class BearerAuthProvider:
    auth_type = "bearer"

    def apply(self, auth: AuthConfig, prepared: PreparedRequest) -> None:
        if auth.bearer_token:
            _set_header(prepared.headers, "Authorization", f"Bearer {auth.bearer_token}")


class BasicAuthProvider:
    auth_type = "basic"

    def apply(self, auth: AuthConfig, prepared: PreparedRequest) -> None:
        token = base64.b64encode(f"{auth.basic_username}:{auth.basic_password}".encode("utf-8")).decode("ascii")
        _set_header(prepared.headers, "Authorization", f"Basic {token}")


class ApiKeyAuthProvider:
    auth_type = "apikey"

    def apply(self, auth: AuthConfig, prepared: PreparedRequest) -> None:
        if not auth.apikey_key:
            return
        if auth.apikey_in == "query":
            prepared.query_params.append((auth.apikey_key, auth.apikey_value))
        else:
            _set_header(prepared.headers, auth.apikey_key, auth.apikey_value)


class OAuth2AuthProvider:
    auth_type = "oauth2"

    def apply(self, auth: AuthConfig, prepared: PreparedRequest) -> None:
        if not auth.oauth2_access_token:
            return
        prefix = auth.oauth2_header_prefix.strip() or "Bearer"
        _set_header(prepared.headers, "Authorization", f"{prefix} {auth.oauth2_access_token}")


class AwsSigV4AuthProvider:
    """Clean-room AWS Signature Version 4 HMAC-SHA256 signer."""

    auth_type = "awsv4"

    @staticmethod
    def _hmac_sha256(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    def apply(self, auth: AuthConfig, prepared: PreparedRequest) -> None:
        if not auth.aws_access_key or not auth.aws_secret_key:
            return
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        region = auth.aws_region.strip() or "us-east-1"
        service = auth.aws_service.strip() or "execute-api"

        parts = urlsplit(prepared.url)
        host = parts.netloc
        canonical_uri = quote(parts.path or "/", safe="/-_.~")

        # Merge URL query string + prepared query params in AWS canonical order
        all_qs = list(parse_qsl(parts.query, keep_blank_values=True)) + list(prepared.query_params)
        all_qs.sort(key=lambda kv: (quote(kv[0], safe="-_.~"), quote(kv[1], safe="-_.~")))
        canonical_querystring = "&".join(
            f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in all_qs
        )

        payload_bytes = prepared.body_bytes or b""
        payload_hash = hashlib.sha256(payload_bytes).hexdigest()

        _set_header(prepared.headers, "X-Amz-Date", amz_date)
        _set_header(prepared.headers, "X-Amz-Content-Sha256", payload_hash)
        if auth.aws_session_token:
            _set_header(prepared.headers, "X-Amz-Security-Token", auth.aws_session_token)

        # Build canonical headers map (host + all x-amz-* headers)
        headers_to_sign: dict[str, str] = {"host": host}
        for k, v in prepared.headers:
            lk = k.lower().strip()
            if lk == "host" or lk.startswith("x-amz-") or lk == "content-type":
                headers_to_sign[lk] = " ".join(v.strip().split())

        sorted_keys = sorted(headers_to_sign.keys())
        canonical_headers = "".join(f"{k}:{headers_to_sign[k]}\n" for k in sorted_keys)
        signed_headers = ";".join(sorted_keys)

        canonical_request = "\n".join(
            [
                prepared.method.upper(),
                canonical_uri,
                canonical_querystring,
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )

        algorithm = "AWS4-HMAC-SHA256"
        credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
        string_to_sign = "\n".join(
            [
                algorithm,
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )

        k_date = self._hmac_sha256(("AWS4" + auth.aws_secret_key).encode("utf-8"), date_stamp)
        k_region = self._hmac_sha256(k_date, region)
        k_service = self._hmac_sha256(k_region, service)
        k_signing = self._hmac_sha256(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        auth_header = (
            f"{algorithm} Credential={auth.aws_access_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        _set_header(prepared.headers, "Authorization", auth_header)


AUTH_PROVIDERS: dict[str, AuthProvider] = {
    "noauth": NoAuthProvider(),
    "bearer": BearerAuthProvider(),
    "basic": BasicAuthProvider(),
    "apikey": ApiKeyAuthProvider(),
    "oauth2": OAuth2AuthProvider(),
    "awsv4": AwsSigV4AuthProvider(),
}


def apply_auth(auth: AuthConfig, scopes: VariableScopes, prepared: PreparedRequest) -> None:
    resolved = _resolve_auth_fields(auth, scopes)
    provider = AUTH_PROVIDERS.get(resolved.type)
    if provider is not None:
        provider.apply(resolved, prepared)


def fetch_oauth2_token(req: OAuth2TokenRequest) -> dict[str, Any]:
    """Perform OAuth 2.0 token exchange (Client Credentials or Authorization Code)."""
    if not req.token_url.strip():
        raise ValueError("OAuth 2.0 token_url is required")
    form: dict[str, str] = {"grant_type": req.grant_type, "client_id": req.client_id}
    if req.client_secret:
        form["client_secret"] = req.client_secret
    if req.scope:
        form["scope"] = req.scope
    if req.grant_type == "authorization_code":
        if not req.code:
            raise ValueError("Authorization code is required for authorization_code grant")
        form["code"] = req.code
        if req.redirect_uri:
            form["redirect_uri"] = req.redirect_uri

    with httpx.Client(verify=req.verify_ssl, timeout=20.0) as client:
        resp = client.post(
            req.token_url,
            data=form,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()
        access_token = data.get("access_token")
        if not access_token:
            raise ValueError(f"Token endpoint did not return access_token: {data}")
        return {
            "access_token": str(access_token),
            "token_type": str(data.get("token_type") or "Bearer"),
            "raw": data,
        }
