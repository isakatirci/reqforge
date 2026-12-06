/**
 * Strictly typed wrapper over window.pywebview.api.* + Python->JS push event bus.
 */
import type {
  ApiResponse,
  AppSettings,
  AppState,
  CollectionModel,
  ConsoleLogEntry,
  EnvironmentModel,
  ExecutionResponse,
  FolderModel,
  HistoryItem,
  ImportResult,
  RequestModel,
  ResolvedVariableInfo,
  VariableItem,
} from '../types/contracts';

interface PyWebViewRawAPI {
  ping: () => Promise<ApiResponse<{ status: string; version: string }>>;
  get_app_state: () => Promise<ApiResponse<AppState>>;
  create_collection: (payload: Partial<CollectionModel>) => Promise<ApiResponse<CollectionModel>>;
  update_collection: (id: string, patch: Partial<CollectionModel>) => Promise<ApiResponse<CollectionModel>>;
  delete_collection: (id: string) => Promise<ApiResponse<{ deleted: boolean }>>;
  duplicate_collection: (id: string) => Promise<ApiResponse<CollectionModel>>;
  create_folder: (payload: Partial<FolderModel>) => Promise<ApiResponse<FolderModel>>;
  update_folder: (id: string, patch: Partial<FolderModel>) => Promise<ApiResponse<FolderModel>>;
  delete_folder: (id: string) => Promise<ApiResponse<{ deleted: boolean }>>;
  duplicate_folder: (id: string) => Promise<ApiResponse<FolderModel>>;
  move_item: (payload: {
    item_type: 'folder' | 'request';
    item_id: string;
    target_collection_id: string;
    target_folder_id: string | null;
    sort_order: number;
  }) => Promise<ApiResponse<{ moved: boolean }>>;
  create_request: (payload: Partial<RequestModel>) => Promise<ApiResponse<RequestModel>>;
  update_request: (id: string, patch: Partial<RequestModel>) => Promise<ApiResponse<RequestModel>>;
  delete_request: (id: string) => Promise<ApiResponse<{ deleted: boolean }>>;
  duplicate_request: (id: string) => Promise<ApiResponse<RequestModel>>;
  send_request: (payload: {
    execution_id?: string;
    request: RequestModel;
    environment_id: string | null;
    collection_id: string | null;
    folder_id: string | null;
  }) => Promise<ApiResponse<{ execution_id: string }>>;
  cancel_request: (execution_id: string) => Promise<ApiResponse<{ cancelled: boolean }>>;
  fetch_oauth2_token: (payload: {
    grant_type: 'client_credentials' | 'authorization_code';
    token_url: string;
    client_id: string;
    client_secret: string;
    scope: string;
    redirect_uri: string;
    code: string;
    verify_ssl: boolean;
  }) => Promise<ApiResponse<{ access_token: string; token_type: string; raw: Record<string, unknown> }>>;
  create_environment: (payload: Partial<EnvironmentModel>) => Promise<ApiResponse<EnvironmentModel>>;
  update_environment: (id: string, patch: Partial<EnvironmentModel>) => Promise<ApiResponse<EnvironmentModel>>;
  delete_environment: (id: string) => Promise<ApiResponse<{ deleted: boolean }>>;
  duplicate_environment: (id: string) => Promise<ApiResponse<EnvironmentModel>>;
  set_active_environment: (env_id: string | null) => Promise<ApiResponse<AppSettings>>;
  update_globals: (variables: VariableItem[]) => Promise<ApiResponse<VariableItem[]>>;
  resolve_preview: (
    text: string,
    collection_id: string | null,
    folder_id: string | null,
    environment_id: string | null,
  ) => Promise<ApiResponse<{ resolved: string; variables: Record<string, ResolvedVariableInfo> }>>;
  list_history: (search?: string, limit?: number, offset?: number) => Promise<ApiResponse<HistoryItem[]>>;
  delete_history_item: (id: string) => Promise<ApiResponse<{ deleted: boolean }>>;
  clear_history: () => Promise<ApiResponse<{ deleted_count: number }>>;
  update_settings: (patch: Partial<AppSettings>) => Promise<ApiResponse<AppSettings>>;
  import_data: (payload: {
    format: 'auto' | 'postman_collection' | 'postman_environment' | 'curl' | 'openapi';
    content: string;
  }) => Promise<ApiResponse<ImportResult>>;
  export_collection: (collection_id: string, save_via_dialog?: boolean) => Promise<ApiResponse<{ content: string; saved_path?: string | null; cancelled?: boolean }>>;
  export_environment: (env_id: string, save_via_dialog?: boolean) => Promise<ApiResponse<{ content: string; saved_path?: string | null; cancelled?: boolean }>>;
  export_request_curl: (
    request: RequestModel,
    resolve_vars: boolean,
    collection_id: string | null,
    folder_id: string | null,
    environment_id: string | null,
  ) => Promise<ApiResponse<{ curl: string }>>;
  pick_file: (title?: string, file_types?: string[]) => Promise<ApiResponse<{ path: string | null }>>;
  read_file_via_dialog: (
    title?: string,
    file_types?: string[],
  ) => Promise<ApiResponse<{ cancelled: boolean; path: string | null; content: string }>>;
  save_text_via_dialog: (
    content: string,
    suggested_name?: string,
    file_types?: string[],
  ) => Promise<ApiResponse<{ cancelled: boolean; path: string | null }>>;
  save_response_body: (
    execution_id: string,
    suggested_name?: string,
  ) => Promise<ApiResponse<{ cancelled: boolean; path: string | null }>>;
}

export interface BridgeEventMap {
  'request:started': { execution_id: string };
  'request:progress': { execution_id: string; stage: string; bytes_received: number };
  'request:console': { execution_id: string; entry: ConsoleLogEntry };
  'request:completed': { execution_id: string; result: ExecutionResponse };
  'request:cancelled': { execution_id: string };
  'request:error': { execution_id: string; message: string };
  'state:variables_updated': { environment_id: string | null; collection_id: string | null };
  'state:history_added': HistoryItem;
}

declare global {
  interface Window {
    pywebview?: {
      api?: PyWebViewRawAPI;
    };
    __reqforge_emit?: (eventName: string, payload: unknown) => void;
    __reqforge_ready?: boolean;
  }
}

type Listener = (payload: unknown) => void;
const listeners = new Map<string, Set<Listener>>();

if (typeof window !== 'undefined') {
  window.__reqforge_emit = (eventName: string, payload: unknown) => {
    const subs = listeners.get(eventName);
    if (!subs) return;
    for (const fn of subs) {
      try {
        fn(payload);
      } catch (err) {
        console.error(`[ReqForge Event] Error in listener for ${eventName}:`, err);
      }
    }
  };
}

export function subscribeEvent<K extends keyof BridgeEventMap>(
  eventName: K,
  handler: (payload: BridgeEventMap[K]) => void,
): () => void {
  let set = listeners.get(eventName);
  if (!set) {
    set = new Set();
    listeners.set(eventName, set);
  }
  const wrapped: Listener = (payload) => handler(payload as BridgeEventMap[K]);
  set.add(wrapped);
  return () => {
    set?.delete(wrapped);
  };
}

export function waitForPyWebView(timeoutMs = 8000): Promise<PyWebViewRawAPI> {
  if (typeof window !== 'undefined' && window.pywebview?.api) {
    return Promise.resolve(window.pywebview.api);
  }
  return new Promise((resolve, reject) => {
    const start = Date.now();
    const onReady = () => {
      if (window.pywebview?.api) {
        window.removeEventListener('pywebviewready', onReady);
        clearInterval(timer);
        resolve(window.pywebview.api);
      }
    };
    window.addEventListener('pywebviewready', onReady);
    const timer = window.setInterval(() => {
      if (window.pywebview?.api) {
        window.removeEventListener('pywebviewready', onReady);
        clearInterval(timer);
        resolve(window.pywebview.api);
      } else if (Date.now() - start > timeoutMs) {
        window.removeEventListener('pywebviewready', onReady);
        clearInterval(timer);
        reject(new Error('PyWebView bridge did not become ready within timeout'));
      }
    }, 40);
  });
}

async function unwrap<T>(call: (raw: PyWebViewRawAPI) => Promise<ApiResponse<T>>): Promise<T> {
  const raw = await waitForPyWebView();
  const res = await call(raw);
  if (!res || !res.ok) {
    const msg = res && !res.ok ? `${res.error.code}: ${res.error.message}` : 'Unknown bridge error';
    throw new Error(msg);
  }
  return res.data;
}

export const bridgeApi = {
  ping: () => unwrap((r) => r.ping()),
  getAppState: () => unwrap((r) => r.get_app_state()),
  createCollection: (payload: Partial<CollectionModel>) => unwrap((r) => r.create_collection(payload)),
  updateCollection: (id: string, patch: Partial<CollectionModel>) => unwrap((r) => r.update_collection(id, patch)),
  deleteCollection: (id: string) => unwrap((r) => r.delete_collection(id)),
  duplicateCollection: (id: string) => unwrap((r) => r.duplicate_collection(id)),
  createFolder: (payload: Partial<FolderModel>) => unwrap((r) => r.create_folder(payload)),
  updateFolder: (id: string, patch: Partial<FolderModel>) => unwrap((r) => r.update_folder(id, patch)),
  deleteFolder: (id: string) => unwrap((r) => r.delete_folder(id)),
  duplicateFolder: (id: string) => unwrap((r) => r.duplicate_folder(id)),
  moveItem: (payload: {
    item_type: 'folder' | 'request';
    item_id: string;
    target_collection_id: string;
    target_folder_id: string | null;
    sort_order: number;
  }) => unwrap((r) => r.move_item(payload)),
  createRequest: (payload: Partial<RequestModel>) => unwrap((r) => r.create_request(payload)),
  updateRequest: (id: string, patch: Partial<RequestModel>) => unwrap((r) => r.update_request(id, patch)),
  deleteRequest: (id: string) => unwrap((r) => r.delete_request(id)),
  duplicateRequest: (id: string) => unwrap((r) => r.duplicate_request(id)),
  sendRequest: (payload: {
    execution_id?: string;
    request: RequestModel;
    environment_id: string | null;
    collection_id: string | null;
    folder_id: string | null;
  }) => unwrap((r) => r.send_request(payload)),
  cancelRequest: (execution_id: string) => unwrap((r) => r.cancel_request(execution_id)),
  fetchOAuth2Token: (payload: {
    grant_type: 'client_credentials' | 'authorization_code';
    token_url: string;
    client_id: string;
    client_secret: string;
    scope: string;
    redirect_uri: string;
    code: string;
    verify_ssl: boolean;
  }) => unwrap((r) => r.fetch_oauth2_token(payload)),
  createEnvironment: (payload: Partial<EnvironmentModel>) => unwrap((r) => r.create_environment(payload)),
  updateEnvironment: (id: string, patch: Partial<EnvironmentModel>) => unwrap((r) => r.update_environment(id, patch)),
  deleteEnvironment: (id: string) => unwrap((r) => r.delete_environment(id)),
  duplicateEnvironment: (id: string) => unwrap((r) => r.duplicate_environment(id)),
  setActiveEnvironment: (env_id: string | null) => unwrap((r) => r.set_active_environment(env_id)),
  updateGlobals: (variables: VariableItem[]) => unwrap((r) => r.update_globals(variables)),
  resolvePreview: (
    text: string,
    collection_id: string | null,
    folder_id: string | null,
    environment_id: string | null,
  ) => unwrap((r) => r.resolve_preview(text, collection_id, folder_id, environment_id)),
  listHistory: (search = '', limit = 100, offset = 0) => unwrap((r) => r.list_history(search, limit, offset)),
  deleteHistoryItem: (id: string) => unwrap((r) => r.delete_history_item(id)),
  clearHistory: () => unwrap((r) => r.clear_history()),
  updateSettings: (patch: Partial<AppSettings>) => unwrap((r) => r.update_settings(patch)),
  importData: (payload: {
    format: 'auto' | 'postman_collection' | 'postman_environment' | 'curl' | 'openapi';
    content: string;
  }) => unwrap((r) => r.import_data(payload)),
  exportCollection: (collection_id: string, save_via_dialog = false) =>
    unwrap((r) => r.export_collection(collection_id, save_via_dialog)),
  exportEnvironment: (env_id: string, save_via_dialog = false) =>
    unwrap((r) => r.export_environment(env_id, save_via_dialog)),
  exportRequestCurl: (
    request: RequestModel,
    resolve_vars: boolean,
    collection_id: string | null,
    folder_id: string | null,
    environment_id: string | null,
  ) => unwrap((r) => r.export_request_curl(request, resolve_vars, collection_id, folder_id, environment_id)),
  pickFile: (title?: string, file_types?: string[]) => unwrap((r) => r.pick_file(title, file_types)),
  readFileViaDialog: (title?: string, file_types?: string[]) =>
    unwrap((r) => r.read_file_via_dialog(title, file_types)),
  saveTextViaDialog: (content: string, suggested_name?: string, file_types?: string[]) =>
    unwrap((r) => r.save_text_via_dialog(content, suggested_name, file_types)),
  saveResponseBody: (execution_id: string, suggested_name?: string) =>
    unwrap((r) => r.save_response_body(execution_id, suggested_name)),
};
