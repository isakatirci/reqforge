/**
 * Zustand workbench store managing tabs, collections tree, environments, globals,
 * history, execution lifecycle, push events, modals, and toasts.
 */
import { create } from 'zustand';
import { bridgeApi, subscribeEvent } from '../bridge/api';
import type {
  AppSettings,
  AuthConfig,
  CollectionModel,
  ConsoleLogEntry,
  EnvironmentModel,
  ExecutionResponse,
  FolderModel,
  HistoryItem,
  RequestModel,
  VariableItem,
} from '../types/contracts';
import { makeId } from '../utils/urlSync';

export interface RequestTab {
  tabId: string;
  request: RequestModel;
  dirty: boolean;
  isSending: boolean;
  executionId: string | null;
  progressStage: string;
  progressBytes: number;
  response: ExecutionResponse | null;
  liveLogs: ConsoleLogEntry[];
}

export interface ToastItem {
  id: string;
  level: 'info' | 'success' | 'error';
  message: string;
}

export function createBlankRequest(collectionId: string | null = null, folderId: string | null = null): RequestModel {
  const now = new Date().toISOString();
  return {
    id: makeId(),
    collection_id: collectionId,
    folder_id: folderId,
    name: 'Untitled Request',
    method: 'GET',
    url: '',
    params: [],
    headers: [],
    body: {
      mode: 'none',
      raw: '',
      raw_language: 'json',
      formdata: [],
      urlencoded: [],
      binary_path: '',
    },
    auth: defaultAuth('inherit'),
    pre_request_script: '',
    test_script: '',
    settings: {
      timeout_ms: 30000,
      follow_redirects: true,
      max_redirects: 10,
      verify_ssl: true,
      http2: true,
    },
    sort_order: 0,
    created_at: now,
    updated_at: now,
  };
}

export function defaultAuth(type: AuthConfig['type'] = 'inherit'): AuthConfig {
  return {
    type,
    bearer_token: '',
    basic_username: '',
    basic_password: '',
    apikey_key: '',
    apikey_value: '',
    apikey_in: 'header',
    oauth2_access_token: '',
    oauth2_header_prefix: 'Bearer',
    oauth2_grant_type: 'client_credentials',
    oauth2_token_url: '',
    oauth2_auth_url: '',
    oauth2_client_id: '',
    oauth2_client_secret: '',
    oauth2_scope: '',
    oauth2_redirect_uri: 'http://localhost:8765/callback',
    oauth2_auth_code: '',
    aws_access_key: '',
    aws_secret_key: '',
    aws_session_token: '',
    aws_region: 'us-east-1',
    aws_service: 'execute-api',
  };
}

interface WorkbenchStore {
  hydrated: boolean;
  loading: boolean;
  activeSidebar: string;
  collections: CollectionModel[];
  folders: FolderModel[];
  requests: RequestModel[];
  environments: EnvironmentModel[];
  globals: VariableItem[];
  history: HistoryItem[];
  settings: AppSettings;

  tabs: RequestTab[];
  activeTabId: string | null;

  // Modals & editors
  importModalOpen: boolean;
  commandPaletteOpen: boolean;
  saveModalTabId: string | null;
  curlModalTabId: string | null;
  editingEntity: { kind: 'collection' | 'folder'; id: string } | null;
  editingEnvTarget: { kind: 'globals' } | { kind: 'environment'; id: string } | null;

  toasts: ToastItem[];

  // Actions
  hydrate: () => Promise<void>;
  refreshState: () => Promise<void>;
  setActiveSidebar: (id: string) => void;
  addToast: (level: ToastItem['level'], message: string) => void;
  dismissToast: (id: string) => void;

  // Tabs
  openNewTab: (initial?: RequestModel, dirty?: boolean) => void;
  openSavedRequest: (req: RequestModel) => void;
  openFromHistory: (item: HistoryItem) => void;
  setActiveTab: (tabId: string) => void;
  closeTab: (tabId: string) => void;
  updateActiveRequest: (updater: (req: RequestModel) => RequestModel) => void;
  saveActiveRequest: () => Promise<void>;
  saveTabToCollection: (tabId: string, name: string, collectionId: string, folderId: string | null) => Promise<void>;

  // Execution
  sendActiveRequest: () => Promise<void>;
  cancelActiveRequest: () => Promise<void>;

  // Collections / Folders / Requests CRUD
  createCollection: (name: string) => Promise<CollectionModel | null>;
  updateCollection: (id: string, patch: Partial<CollectionModel>) => Promise<void>;
  deleteCollection: (id: string) => Promise<void>;
  duplicateCollection: (id: string) => Promise<void>;

  createFolder: (collectionId: string, parentFolderId: string | null, name: string) => Promise<void>;
  updateFolder: (id: string, patch: Partial<FolderModel>) => Promise<void>;
  deleteFolder: (id: string) => Promise<void>;
  duplicateFolder: (id: string) => Promise<void>;

  createRequestInTree: (collectionId: string, folderId: string | null, name?: string) => Promise<void>;
  deleteRequest: (id: string) => Promise<void>;
  duplicateRequest: (id: string) => Promise<void>;
  moveItem: (
    itemType: 'folder' | 'request',
    itemId: string,
    targetCollectionId: string,
    targetFolderId: string | null,
    sortOrder?: number,
  ) => Promise<void>;

  // Environments & Globals
  createEnvironment: (name: string) => Promise<EnvironmentModel | null>;
  updateEnvironment: (id: string, patch: Partial<EnvironmentModel>) => Promise<void>;
  deleteEnvironment: (id: string) => Promise<void>;
  duplicateEnvironment: (id: string) => Promise<void>;
  setActiveEnvironment: (id: string | null) => Promise<void>;
  updateGlobals: (variables: VariableItem[]) => Promise<void>;

  // History & Settings
  deleteHistoryItem: (id: string) => Promise<void>;
  clearHistory: () => Promise<void>;
  updateSettings: (patch: Partial<AppSettings>) => Promise<void>;

  // Modal controls
  setImportModalOpen: (v: boolean) => void;
  setCommandPaletteOpen: (v: boolean) => void;
  setSaveModalTabId: (id: string | null) => void;
  setCurlModalTabId: (id: string | null) => void;
  setEditingEntity: (target: { kind: 'collection' | 'folder'; id: string } | null) => void;
  setEditingEnvTarget: (target: { kind: 'globals' } | { kind: 'environment'; id: string } | null) => void;
}

let eventsWired = false;

function applyTheme(theme: 'dark' | 'light') {
  if (typeof document !== 'undefined') {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }
}

export const useWorkbenchStore = create<WorkbenchStore>((set, get) => ({
  hydrated: false,
  loading: false,
  activeSidebar: 'collections',
  collections: [],
  folders: [],
  requests: [],
  environments: [],
  globals: [],
  history: [],
  settings: {
    theme: 'dark',
    layout: 'horizontal',
    active_environment_id: null,
    default_timeout_ms: 30000,
    default_verify_ssl: true,
    default_follow_redirects: true,
  },
  tabs: [],
  activeTabId: null,
  importModalOpen: false,
  commandPaletteOpen: false,
  saveModalTabId: null,
  curlModalTabId: null,
  editingEntity: null,
  editingEnvTarget: null,
  toasts: [],

  addToast: (level, message) => {
    const id = makeId();
    set((s) => ({ toasts: [...s.toasts.slice(-4), { id, level, message }] }));
    window.setTimeout(() => {
      set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
    }, 3600);
  },

  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),

  setActiveSidebar: (id) => set({ activeSidebar: id }),

  hydrate: async () => {
    set({ loading: true });
    try {
      await bridgeApi.ping();
      const state = await bridgeApi.getAppState();
      applyTheme(state.settings.theme);

      if (!eventsWired) {
        eventsWired = true;
        subscribeEvent('request:progress', ({ execution_id, stage, bytes_received }) => {
          set((s) => ({
            tabs: s.tabs.map((t) =>
              t.executionId === execution_id ? { ...t, progressStage: stage, progressBytes: bytes_received } : t,
            ),
          }));
        });
        subscribeEvent('request:console', ({ execution_id, entry }) => {
          set((s) => ({
            tabs: s.tabs.map((t) =>
              t.executionId === execution_id ? { ...t, liveLogs: [...t.liveLogs, entry] } : t,
            ),
          }));
        });
        subscribeEvent('request:completed', ({ execution_id, result }) => {
          set((s) => ({
            tabs: s.tabs.map((t) =>
              t.executionId === execution_id
                ? { ...t, isSending: false, response: result, progressStage: '', progressBytes: 0 }
                : t,
            ),
          }));
        });
        subscribeEvent('request:cancelled', ({ execution_id }) => {
          set((s) => ({
            tabs: s.tabs.map((t) =>
              t.executionId === execution_id
                ? {
                    ...t,
                    isSending: false,
                    progressStage: '',
                    response: {
                      execution_id,
                      cancelled: true,
                      error: null,
                      status_code: null,
                      status_text: 'Cancelled',
                      http_version: '',
                      resolved_url: t.request.url,
                      headers: [],
                      request_headers: [],
                      cookies: [],
                      body_text: '',
                      body_base64: null,
                      content_type: '',
                      is_binary: false,
                      truncated: false,
                      total_bytes: 0,
                      header_bytes: 0,
                      timings: { dns_ms: null, tcp_ms: null, tls_ms: null, ttfb_ms: null, download_ms: null, total_ms: 0 },
                      test_results: [],
                      console_logs: t.liveLogs,
                    },
                  }
                : t,
            ),
          }));
          get().addToast('info', 'Request cancelled');
        });
        subscribeEvent('request:error', ({ execution_id, message }) => {
          set((s) => ({
            tabs: s.tabs.map((t) => (t.executionId === execution_id ? { ...t, isSending: false } : t)),
          }));
          get().addToast('error', `Request failed: ${message}`);
        });
        subscribeEvent('state:variables_updated', () => {
          void get().refreshState();
        });
        subscribeEvent('state:history_added', (item) => {
          set((s) => ({ history: [item, ...s.history.filter((h) => h.id !== item.id)].slice(0, 200) }));
        });
      }

      const existingTabs = get().tabs;
      let tabs = existingTabs;
      let activeTabId = get().activeTabId;
      if (tabs.length === 0) {
        const firstReq = state.requests[0] ? structuredClone(state.requests[0]) : createBlankRequest();
        const tid = makeId();
        tabs = [
          {
            tabId: tid,
            request: firstReq,
            dirty: false,
            isSending: false,
            executionId: null,
            progressStage: '',
            progressBytes: 0,
            response: null,
            liveLogs: [],
          },
        ];
        activeTabId = tid;
      }

      set({
        ...state,
        tabs,
        activeTabId,
        hydrated: true,
        loading: false,
      });
      window.__reqforge_ready = true;
    } catch (err) {
      set({ loading: false });
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  refreshState: async () => {
    try {
      const state = await bridgeApi.getAppState();
      applyTheme(state.settings.theme);
      set({
        collections: state.collections,
        folders: state.folders,
        requests: state.requests,
        environments: state.environments,
        globals: state.globals,
        history: state.history,
        settings: state.settings,
      });
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  openNewTab: (initial, dirty = false) => {
    const req = initial ? structuredClone(initial) : createBlankRequest();
    const tabId = makeId();
    const tab: RequestTab = {
      tabId,
      request: req,
      dirty,
      isSending: false,
      executionId: null,
      progressStage: '',
      progressBytes: 0,
      response: null,
      liveLogs: [],
    };
    set((s) => ({ tabs: [...s.tabs, tab], activeTabId: tabId, editingEnvTarget: null }));
  },

  openSavedRequest: (req) => {
    const existing = get().tabs.find((t) => t.request.id === req.id && t.request.collection_id === req.collection_id);
    if (existing) {
      set({ activeTabId: existing.tabId, editingEnvTarget: null });
      return;
    }
    get().openNewTab(req, false);
  },

  openFromHistory: (item) => {
    const base = createBlankRequest(null, null);
    const snap = item.request_snapshot || {};
    const merged: RequestModel = {
      ...base,
      ...snap,
      id: makeId(),
      collection_id: null,
      folder_id: null,
      name: `${item.method} ${item.url.slice(0, 36)}`,
      method: item.method,
      url: item.url,
    };
    get().openNewTab(merged, true);
  },

  setActiveTab: (tabId) => set({ activeTabId: tabId, editingEnvTarget: null }),

  closeTab: (tabId) => {
    const { tabs, activeTabId } = get();
    const idx = tabs.findIndex((t) => t.tabId === tabId);
    if (idx < 0) return;
    const nextTabs = tabs.filter((t) => t.tabId !== tabId);
    if (nextTabs.length === 0) {
      const fresh = createBlankRequest();
      const tid = makeId();
      set({
        tabs: [
          {
            tabId: tid,
            request: fresh,
            dirty: false,
            isSending: false,
            executionId: null,
            progressStage: '',
            progressBytes: 0,
            response: null,
            liveLogs: [],
          },
        ],
        activeTabId: tid,
      });
      return;
    }
    let nextActive = activeTabId;
    if (activeTabId === tabId) {
      nextActive = nextTabs[Math.max(0, idx - 1)].tabId;
    }
    set({ tabs: nextTabs, activeTabId: nextActive });
  },

  updateActiveRequest: (updater) => {
    const activeTabId = get().activeTabId;
    if (!activeTabId) return;
    set((s) => ({
      tabs: s.tabs.map((t) => (t.tabId === activeTabId ? { ...t, request: updater(t.request), dirty: true } : t)),
    }));
  },

  saveActiveRequest: async () => {
    const { tabs, activeTabId, requests } = get();
    const tab = tabs.find((t) => t.tabId === activeTabId);
    if (!tab) return;
    const isAlreadySaved = Boolean(tab.request.collection_id && requests.some((r) => r.id === tab.request.id));
    if (!isAlreadySaved) {
      set({ saveModalTabId: tab.tabId });
      return;
    }
    try {
      const updated = await bridgeApi.updateRequest(tab.request.id, tab.request);
      set((s) => ({
        requests: s.requests.map((r) => (r.id === updated.id ? updated : r)),
        tabs: s.tabs.map((t) => (t.tabId === tab.tabId ? { ...t, request: updated, dirty: false } : t)),
      }));
      get().addToast('success', `Saved "${updated.name}"`);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  saveTabToCollection: async (tabId, name, collectionId, folderId) => {
    const tab = get().tabs.find((t) => t.tabId === tabId);
    if (!tab) return;
    try {
      const payload: RequestModel = {
        ...tab.request,
        id: makeId(),
        name: name.trim() || 'Untitled Request',
        collection_id: collectionId,
        folder_id: folderId,
      };
      const created = await bridgeApi.createRequest(payload);
      set((s) => ({
        requests: [...s.requests, created],
        tabs: s.tabs.map((t) => (t.tabId === tabId ? { ...t, request: created, dirty: false } : t)),
        saveModalTabId: null,
      }));
      get().addToast('success', `Saved "${created.name}" to collection`);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  sendActiveRequest: async () => {
    const { tabs, activeTabId, settings } = get();
    const tab = tabs.find((t) => t.tabId === activeTabId);
    if (!tab || tab.isSending) return;
    if (!tab.request.url.trim()) {
      get().addToast('error', 'Enter a request URL first');
      return;
    }
    const executionId = makeId();
    set((s) => ({
      tabs: s.tabs.map((t) =>
        t.tabId === tab.tabId
          ? { ...t, isSending: true, executionId, progressStage: 'starting', progressBytes: 0, liveLogs: [] }
          : t,
      ),
    }));
    try {
      await bridgeApi.sendRequest({
        execution_id: executionId,
        request: tab.request,
        environment_id: settings.active_environment_id,
        collection_id: tab.request.collection_id,
        folder_id: tab.request.folder_id,
      });
    } catch (err) {
      set((s) => ({
        tabs: s.tabs.map((t) => (t.tabId === tab.tabId ? { ...t, isSending: false } : t)),
      }));
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  cancelActiveRequest: async () => {
    const { tabs, activeTabId } = get();
    const tab = tabs.find((t) => t.tabId === activeTabId);
    if (!tab || !tab.isSending || !tab.executionId) return;
    try {
      await bridgeApi.cancelRequest(tab.executionId);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  createCollection: async (name) => {
    try {
      const col = await bridgeApi.createCollection({ name: name.trim() || 'New Collection' });
      set((s) => ({ collections: [...s.collections, col] }));
      get().addToast('success', `Created collection "${col.name}"`);
      return col;
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
      return null;
    }
  },

  updateCollection: async (id, patch) => {
    try {
      const updated = await bridgeApi.updateCollection(id, patch);
      set((s) => ({ collections: s.collections.map((c) => (c.id === id ? updated : c)) }));
      get().addToast('success', `Updated collection "${updated.name}"`);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  deleteCollection: async (id) => {
    try {
      await bridgeApi.deleteCollection(id);
      await get().refreshState();
      get().addToast('info', 'Collection deleted');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  duplicateCollection: async (id) => {
    try {
      await bridgeApi.duplicateCollection(id);
      await get().refreshState();
      get().addToast('success', 'Collection duplicated');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  createFolder: async (collectionId, parentFolderId, name) => {
    try {
      const folder = await bridgeApi.createFolder({
        collection_id: collectionId,
        parent_folder_id: parentFolderId,
        name: name.trim() || 'New Folder',
      });
      set((s) => ({ folders: [...s.folders, folder] }));
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  updateFolder: async (id, patch) => {
    try {
      const updated = await bridgeApi.updateFolder(id, patch);
      set((s) => ({ folders: s.folders.map((f) => (f.id === id ? updated : f)) }));
      get().addToast('success', `Updated folder "${updated.name}"`);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  deleteFolder: async (id) => {
    try {
      await bridgeApi.deleteFolder(id);
      await get().refreshState();
      get().addToast('info', 'Folder deleted');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  duplicateFolder: async (id) => {
    try {
      await bridgeApi.duplicateFolder(id);
      await get().refreshState();
      get().addToast('success', 'Folder duplicated');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  createRequestInTree: async (collectionId, folderId, name = 'New Request') => {
    try {
      const blank = createBlankRequest(collectionId, folderId);
      blank.name = name;
      const created = await bridgeApi.createRequest(blank);
      set((s) => ({ requests: [...s.requests, created] }));
      get().openSavedRequest(created);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  deleteRequest: async (id) => {
    try {
      await bridgeApi.deleteRequest(id);
      set((s) => ({ requests: s.requests.filter((r) => r.id !== id) }));
      get().addToast('info', 'Request deleted');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  duplicateRequest: async (id) => {
    try {
      const dup = await bridgeApi.duplicateRequest(id);
      set((s) => ({ requests: [...s.requests, dup] }));
      get().openSavedRequest(dup);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  moveItem: async (itemType, itemId, targetCollectionId, targetFolderId, sortOrder = 0) => {
    try {
      await bridgeApi.moveItem({
        item_type: itemType,
        item_id: itemId,
        target_collection_id: targetCollectionId,
        target_folder_id: targetFolderId,
        sort_order: sortOrder,
      });
      await get().refreshState();
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  createEnvironment: async (name) => {
    try {
      const env = await bridgeApi.createEnvironment({ name: name.trim() || 'New Environment' });
      set((s) => ({
        environments: [...s.environments, env],
        editingEnvTarget: { kind: 'environment', id: env.id },
      }));
      return env;
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
      return null;
    }
  },

  updateEnvironment: async (id, patch) => {
    try {
      const updated = await bridgeApi.updateEnvironment(id, patch);
      set((s) => ({ environments: s.environments.map((e) => (e.id === id ? updated : e)) }));
      get().addToast('success', `Saved environment "${updated.name}"`);
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  deleteEnvironment: async (id) => {
    try {
      await bridgeApi.deleteEnvironment(id);
      await get().refreshState();
      set((s) => ({
        editingEnvTarget:
          s.editingEnvTarget?.kind === 'environment' && s.editingEnvTarget.id === id ? null : s.editingEnvTarget,
      }));
      get().addToast('info', 'Environment deleted');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  duplicateEnvironment: async (id) => {
    try {
      const dup = await bridgeApi.duplicateEnvironment(id);
      set((s) => ({ environments: [...s.environments, dup] }));
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  setActiveEnvironment: async (id) => {
    try {
      const settings = await bridgeApi.setActiveEnvironment(id);
      set({ settings });
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  updateGlobals: async (variables) => {
    try {
      const saved = await bridgeApi.updateGlobals(variables);
      set({ globals: saved });
      get().addToast('success', 'Saved global variables');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  deleteHistoryItem: async (id) => {
    try {
      await bridgeApi.deleteHistoryItem(id);
      set((s) => ({ history: s.history.filter((h) => h.id !== id) }));
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  clearHistory: async () => {
    try {
      await bridgeApi.clearHistory();
      set({ history: [] });
      get().addToast('info', 'History cleared');
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  updateSettings: async (patch) => {
    try {
      const settings = await bridgeApi.updateSettings(patch);
      applyTheme(settings.theme);
      set({ settings });
    } catch (err) {
      get().addToast('error', err instanceof Error ? err.message : String(err));
    }
  },

  setImportModalOpen: (v) => set({ importModalOpen: v }),
  setCommandPaletteOpen: (v) => set({ commandPaletteOpen: v }),
  setSaveModalTabId: (id) => set({ saveModalTabId: id }),
  setCurlModalTabId: (id) => set({ curlModalTabId: id }),
  setEditingEntity: (target) => set({ editingEntity: target }),
  setEditingEnvTarget: (target) => set({ editingEnvTarget: target }),
}));
