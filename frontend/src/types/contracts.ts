/**
 * Strict TypeScript contracts mirroring backend/app/core/models.py (Pydantic v2).
 */
import type { ReactNode } from 'react';

export interface KeyValueRow {
  id: string;
  key: string;
  value: string;
  description: string;
  enabled: boolean;
  type: 'text' | 'file';
}

export interface VariableItem {
  id: string;
  key: string;
  initial_value: string;
  current_value: string;
  type: 'default' | 'secret';
  enabled: boolean;
}

export type AuthType =
  | 'inherit'
  | 'noauth'
  | 'bearer'
  | 'basic'
  | 'apikey'
  | 'oauth2'
  | 'awsv4';

export interface AuthConfig {
  type: AuthType;
  bearer_token: string;
  basic_username: string;
  basic_password: string;
  apikey_key: string;
  apikey_value: string;
  apikey_in: 'header' | 'query';
  oauth2_access_token: string;
  oauth2_header_prefix: string;
  oauth2_grant_type: 'client_credentials' | 'authorization_code';
  oauth2_token_url: string;
  oauth2_auth_url: string;
  oauth2_client_id: string;
  oauth2_client_secret: string;
  oauth2_scope: string;
  oauth2_redirect_uri: string;
  oauth2_auth_code: string;
  aws_access_key: string;
  aws_secret_key: string;
  aws_session_token: string;
  aws_region: string;
  aws_service: string;
}

export type BodyMode = 'none' | 'formdata' | 'urlencoded' | 'raw' | 'binary';
export type RawLanguage = 'json' | 'xml' | 'html' | 'javascript' | 'text';

export interface RequestBody {
  mode: BodyMode;
  raw: string;
  raw_language: RawLanguage;
  formdata: KeyValueRow[];
  urlencoded: KeyValueRow[];
  binary_path: string;
}

export interface RequestSettings {
  timeout_ms: number;
  follow_redirects: boolean;
  max_redirects: number;
  verify_ssl: boolean;
  http2: boolean;
}

export interface RequestModel {
  id: string;
  collection_id: string | null;
  folder_id: string | null;
  name: string;
  method: string;
  url: string;
  params: KeyValueRow[];
  headers: KeyValueRow[];
  body: RequestBody;
  auth: AuthConfig;
  pre_request_script: string;
  test_script: string;
  settings: RequestSettings;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface FolderModel {
  id: string;
  collection_id: string;
  parent_folder_id: string | null;
  name: string;
  description: string;
  auth: AuthConfig;
  variables: VariableItem[];
  pre_request_script: string;
  test_script: string;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface CollectionModel {
  id: string;
  name: string;
  description: string;
  auth: AuthConfig;
  variables: VariableItem[];
  pre_request_script: string;
  test_script: string;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface EnvironmentModel {
  id: string;
  name: string;
  variables: VariableItem[];
  created_at: string;
  updated_at: string;
}

export interface TimingBreakdown {
  dns_ms: number | null;
  tcp_ms: number | null;
  tls_ms: number | null;
  ttfb_ms: number | null;
  download_ms: number | null;
  total_ms: number;
}

export interface CookieItem {
  name: string;
  value: string;
  domain: string;
  path: string;
  expires: string;
  max_age: string;
  http_only: boolean;
  secure: boolean;
  same_site: string;
}

export interface TestAssertionResult {
  name: string;
  passed: boolean;
  error: string | null;
}

export interface ConsoleLogEntry {
  level: 'log' | 'warn' | 'error';
  message: string;
  source: 'pre-request' | 'post-response' | 'system';
  timestamp: string;
}

export interface ExecutionResponse {
  execution_id: string;
  cancelled: boolean;
  error: string | null;
  status_code: number | null;
  status_text: string;
  http_version: string;
  resolved_url: string;
  headers: [string, string][];
  request_headers: [string, string][];
  cookies: CookieItem[];
  body_text: string;
  body_base64: string | null;
  content_type: string;
  is_binary: boolean;
  truncated: boolean;
  total_bytes: number;
  header_bytes: number;
  timings: TimingBreakdown;
  test_results: TestAssertionResult[];
  console_logs: ConsoleLogEntry[];
}

export interface HistoryItem {
  id: string;
  request_id: string | null;
  method: string;
  url: string;
  resolved_url: string;
  status_code: number | null;
  status_text: string;
  elapsed_ms: number;
  size_bytes: number;
  request_snapshot: Partial<RequestModel>;
  response_meta: Record<string, unknown>;
  executed_at: string;
}

export interface AppSettings {
  theme: 'dark' | 'light';
  layout: 'horizontal' | 'vertical';
  active_environment_id: string | null;
  default_timeout_ms: number;
  default_verify_ssl: boolean;
  default_follow_redirects: boolean;
}

export interface AppState {
  collections: CollectionModel[];
  folders: FolderModel[];
  requests: RequestModel[];
  environments: EnvironmentModel[];
  globals: VariableItem[];
  history: HistoryItem[];
  settings: AppSettings;
}

export interface ApiOk<T> {
  ok: true;
  data: T;
}

export interface ApiErr {
  ok: false;
  error: {
    code: string;
    message: string;
  };
}

export type ApiResponse<T> = ApiOk<T> | ApiErr;

export interface ImportResult {
  kind: 'collection' | 'environment' | 'request';
  collection?: CollectionModel;
  folders?: FolderModel[];
  requests?: RequestModel[];
  environment?: EnvironmentModel;
  request?: RequestModel;
  warnings?: string[];
}

export interface ResolvedVariableInfo {
  value: string;
  scope: 'local' | 'environment' | 'collection' | 'global' | 'dynamic' | 'unresolved';
  is_secret: boolean;
}

/** Extensibility boundary for future sidebar modules (runner, cookies, proxy). */
export interface SidebarModule {
  id: string;
  label: string;
  icon: ReactNode;
  render: () => ReactNode;
}
