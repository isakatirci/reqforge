"""Single source of truth Pydantic v2 domain models and RPC contracts."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid4())


class KeyValueRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    key: str = ""
    value: str = ""
    description: str = ""
    enabled: bool = True
    type: Literal["text", "file"] = "text"


class VariableItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    key: str = ""
    initial_value: str = ""
    current_value: str = ""
    type: Literal["default", "secret"] = "default"
    enabled: bool = True

    @property
    def effective_value(self) -> str:
        return self.current_value if self.current_value != "" else self.initial_value


AuthType = Literal["inherit", "noauth", "bearer", "basic", "apikey", "oauth2", "awsv4"]


class AuthConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: AuthType = "inherit"
    bearer_token: str = ""
    basic_username: str = ""
    basic_password: str = ""
    apikey_key: str = ""
    apikey_value: str = ""
    apikey_in: Literal["header", "query"] = "header"
    oauth2_access_token: str = ""
    oauth2_header_prefix: str = "Bearer"
    oauth2_grant_type: Literal["client_credentials", "authorization_code"] = "client_credentials"
    oauth2_token_url: str = ""
    oauth2_auth_url: str = ""
    oauth2_client_id: str = ""
    oauth2_client_secret: str = ""
    oauth2_scope: str = ""
    oauth2_redirect_uri: str = "http://localhost:8765/callback"
    oauth2_auth_code: str = ""
    aws_access_key: str = ""
    aws_secret_key: str = ""
    aws_session_token: str = ""
    aws_region: str = "us-east-1"
    aws_service: str = "execute-api"


BodyMode = Literal["none", "formdata", "urlencoded", "raw", "binary"]
RawLanguage = Literal["json", "xml", "html", "javascript", "text"]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: BodyMode = "none"
    raw: str = ""
    raw_language: RawLanguage = "json"
    formdata: list[KeyValueRow] = Field(default_factory=list)
    urlencoded: list[KeyValueRow] = Field(default_factory=list)
    binary_path: str = ""


class RequestSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    timeout_ms: int = Field(default=30000, ge=100, le=600000)
    follow_redirects: bool = True
    max_redirects: int = Field(default=10, ge=0, le=50)
    verify_ssl: bool = True
    http2: bool = True


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    collection_id: Optional[str] = None
    folder_id: Optional[str] = None
    name: str = "New Request"
    method: str = "GET"
    url: str = ""
    params: list[KeyValueRow] = Field(default_factory=list)
    headers: list[KeyValueRow] = Field(default_factory=list)
    body: RequestBody = Field(default_factory=RequestBody)
    auth: AuthConfig = Field(default_factory=lambda: AuthConfig(type="inherit"))
    pre_request_script: str = ""
    test_script: str = ""
    settings: RequestSettings = Field(default_factory=RequestSettings)
    sort_order: int = 0
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class FolderModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    collection_id: str
    parent_folder_id: Optional[str] = None
    name: str = "New Folder"
    description: str = ""
    auth: AuthConfig = Field(default_factory=lambda: AuthConfig(type="inherit"))
    variables: list[VariableItem] = Field(default_factory=list)
    pre_request_script: str = ""
    test_script: str = ""
    sort_order: int = 0
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class CollectionModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    name: str = "New Collection"
    description: str = ""
    auth: AuthConfig = Field(default_factory=lambda: AuthConfig(type="noauth"))
    variables: list[VariableItem] = Field(default_factory=list)
    pre_request_script: str = ""
    test_script: str = ""
    sort_order: int = 0
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class EnvironmentModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    name: str = "New Environment"
    variables: list[VariableItem] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class TimingBreakdown(BaseModel):
    dns_ms: Optional[float] = None
    tcp_ms: Optional[float] = None
    tls_ms: Optional[float] = None
    ttfb_ms: Optional[float] = None
    download_ms: Optional[float] = None
    total_ms: float = 0.0


class CookieItem(BaseModel):
    name: str
    value: str
    domain: str = ""
    path: str = "/"
    expires: str = ""
    max_age: str = ""
    http_only: bool = False
    secure: bool = False
    same_site: str = ""


class TestAssertionResult(BaseModel):
    name: str
    passed: bool
    error: Optional[str] = None


class ConsoleLogEntry(BaseModel):
    level: Literal["log", "warn", "error"] = "log"
    message: str
    source: Literal["pre-request", "post-response", "system"] = "system"
    timestamp: str = Field(default_factory=utc_now_iso)


class ExecutionResponse(BaseModel):
    execution_id: str
    cancelled: bool = False
    error: Optional[str] = None
    status_code: Optional[int] = None
    status_text: str = ""
    http_version: str = ""
    resolved_url: str = ""
    headers: list[tuple[str, str]] = Field(default_factory=list)
    request_headers: list[tuple[str, str]] = Field(default_factory=list)
    cookies: list[CookieItem] = Field(default_factory=list)
    body_text: str = ""
    body_base64: Optional[str] = None
    content_type: str = ""
    is_binary: bool = False
    truncated: bool = False
    total_bytes: int = 0
    header_bytes: int = 0
    timings: TimingBreakdown = Field(default_factory=TimingBreakdown)
    test_results: list[TestAssertionResult] = Field(default_factory=list)
    console_logs: list[ConsoleLogEntry] = Field(default_factory=list)


class SendRequestPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    execution_id: str = Field(default_factory=new_id)
    request: RequestModel
    environment_id: Optional[str] = None
    collection_id: Optional[str] = None
    folder_id: Optional[str] = None


class HistoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    request_id: Optional[str] = None
    method: str
    url: str
    resolved_url: str
    status_code: Optional[int] = None
    status_text: str = ""
    elapsed_ms: float = 0.0
    size_bytes: int = 0
    request_snapshot: dict[str, Any] = Field(default_factory=dict)
    response_meta: dict[str, Any] = Field(default_factory=dict)
    executed_at: str = Field(default_factory=utc_now_iso)


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    theme: Literal["dark", "light"] = "dark"
    layout: Literal["horizontal", "vertical"] = "horizontal"
    active_environment_id: Optional[str] = None
    default_timeout_ms: int = 30000
    default_verify_ssl: bool = True
    default_follow_redirects: bool = True


class MoveItemPayload(BaseModel):
    item_type: Literal["folder", "request"]
    item_id: str
    target_collection_id: str
    target_folder_id: Optional[str] = None
    sort_order: int = 0


class OAuth2TokenRequest(BaseModel):
    grant_type: Literal["client_credentials", "authorization_code"] = "client_credentials"
    token_url: str
    client_id: str
    client_secret: str = ""
    scope: str = ""
    redirect_uri: str = ""
    code: str = ""
    verify_ssl: bool = True


class ImportPayload(BaseModel):
    format: Literal["auto", "postman_collection", "postman_environment", "curl", "openapi"] = "auto"
    content: str


class AppState(BaseModel):
    collections: list[CollectionModel] = Field(default_factory=list)
    folders: list[FolderModel] = Field(default_factory=list)
    requests: list[RequestModel] = Field(default_factory=list)
    environments: list[EnvironmentModel] = Field(default_factory=list)
    globals: list[VariableItem] = Field(default_factory=list)
    history: list[HistoryItem] = Field(default_factory=list)
    settings: AppSettings = Field(default_factory=AppSettings)
