/**
 * Request Builder pane: Method selector (including custom verb), VarInput URL bar with
 * bidirectional query param sync, Send/Cancel/Save/cURL controls, and all 7 request tabs.
 */
import { useState } from 'react';
import { Send, Square, Save, Terminal, ChevronDown, ChevronRight } from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import { VarInput } from '../editors/VarInput';
import { CodeEditor } from '../editors/CodeEditor';
import { KeyValueTable } from './KeyValueTable';
import { AuthPanel } from './AuthPanel';
import { BodyPanel } from './BodyPanel';
import { methodColor, syncParamsFromUrl, syncUrlFromParams } from '../utils/urlSync';

const STANDARD_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'];

type ReqSubTab = 'params' | 'auth' | 'headers' | 'body' | 'pre' | 'test' | 'settings';

const PRE_SNIPPETS = [
  { label: 'Set env var', code: 'pm.environment.set("key", "value");\n' },
  { label: 'Add header', code: 'pm.request.headers.upsert({ key: "X-Trace-Id", value: pm.variables.replaceIn("{{$guid}}") });\n' },
  { label: 'Console log', code: 'console.log("Pre-request URL:", pm.request.url.toString());\n' },
];

const TEST_SNIPPETS = [
  {
    label: 'Status 200',
    code: 'pm.test("Status code is 200", function () {\n  pm.response.to.have.status(200);\n});\n',
  },
  {
    label: 'JSON property',
    code: 'pm.test("Has expected JSON field", function () {\n  const data = pm.response.json();\n  pm.expect(data).to.be.an("object");\n});\n',
  },
  {
    label: 'Response time < 500ms',
    code: 'pm.test("Response time is acceptable", function () {\n  pm.expect(pm.response.responseTime).to.be.below(500);\n});\n',
  },
  {
    label: 'Save JSON token to env',
    code: 'const data = pm.response.json();\nif (data.token) pm.environment.set("token", data.token);\n',
  },
];

export function RequestBuilder() {
  const tabs = useWorkbenchStore((s) => s.tabs);
  const activeTabId = useWorkbenchStore((s) => s.activeTabId);
  const theme = useWorkbenchStore((s) => s.settings.theme);
  const updateActiveRequest = useWorkbenchStore((s) => s.updateActiveRequest);
  const sendActiveRequest = useWorkbenchStore((s) => s.sendActiveRequest);
  const cancelActiveRequest = useWorkbenchStore((s) => s.cancelActiveRequest);
  const saveActiveRequest = useWorkbenchStore((s) => s.saveActiveRequest);
  const setCurlModalTabId = useWorkbenchStore((s) => s.setCurlModalTabId);

  const [subTab, setSubTab] = useState<ReqSubTab>('params');
  const [customMethodMode, setCustomMethodMode] = useState(false);
  const [showAutoHeaders, setShowAutoHeaders] = useState(false);

  const tab = tabs.find((t) => t.tabId === activeTabId);
  if (!tab) return null;
  const req = tab.request;

  const isCustomMethod = !STANDARD_METHODS.includes(req.method.toUpperCase());

  const handleUrlChange = (newUrl: string) => {
    updateActiveRequest((r) => ({
      ...r,
      url: newUrl,
      params: syncParamsFromUrl(newUrl, r.params),
    }));
  };

  const handleParamsChange = (newParams: typeof req.params) => {
    updateActiveRequest((r) => ({
      ...r,
      params: newParams,
      url: syncUrlFromParams(r.url, newParams),
    }));
  };

  const userHeaderLower = new Set(req.headers.filter((h) => h.enabled && h.key).map((h) => h.key.toLowerCase()));
  const autoHeaders: { key: string; value: string }[] = [
    { key: 'User-Agent', value: 'ReqForge/0.1.0' },
    { key: 'Accept', value: '*/*' },
    { key: 'Accept-Encoding', value: 'gzip, deflate, br' },
    { key: 'Connection', value: 'keep-alive' },
    { key: 'Host', value: '<calculated from URL>' },
    { key: 'Content-Length', value: '<calculated from body>' },
  ];

  const enabledParamsCount = req.params.filter((p) => p.enabled && (p.key || p.value)).length;
  const enabledHeadersCount = req.headers.filter((h) => h.enabled && h.key).length;

  return (
    <section className="flex flex-col h-full min-h-0 bg-white dark:bg-[#0f1117]">
      {/* URL & Action Bar */}
      <div className="p-2.5 border-b border-slate-200 dark:border-slate-800 space-y-2">
        <div className="flex items-stretch gap-2">
          <div className="flex-1 flex items-stretch rounded-md border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-[#161923] focus-within:border-orange-500 overflow-visible">
            {/* Method selector / Custom verb */}
            {customMethodMode || isCustomMethod ? (
              <div className="flex items-center border-r border-slate-300 dark:border-slate-700 px-1.5">
                <input
                  type="text"
                  value={req.method}
                  onChange={(e) => updateActiveRequest((r) => ({ ...r, method: e.target.value.toUpperCase() }))}
                  placeholder="VERB"
                  className="w-20 bg-transparent text-xs font-mono font-bold text-orange-400 focus:outline-none uppercase"
                />
                <button
                  type="button"
                  title="Standard HTTP verbs"
                  onClick={() => {
                    setCustomMethodMode(false);
                    if (!STANDARD_METHODS.includes(req.method.toUpperCase())) {
                      updateActiveRequest((r) => ({ ...r, method: 'GET' }));
                    }
                  }}
                  className="text-[10px] text-slate-400 hover:text-slate-200 px-1"
                >
                  std
                </button>
              </div>
            ) : (
              <select
                aria-label="HTTP Method"
                value={req.method.toUpperCase()}
                onChange={(e) => {
                  if (e.target.value === '__CUSTOM__') {
                    setCustomMethodMode(true);
                  } else {
                    updateActiveRequest((r) => ({ ...r, method: e.target.value }));
                  }
                }}
                className={`bg-transparent px-2.5 text-xs font-mono font-bold border-r border-slate-300 dark:border-slate-700 focus:outline-none cursor-pointer ${methodColor(
                  req.method,
                )}`}
              >
                {STANDARD_METHODS.map((m) => (
                  <option key={m} value={m} className="bg-white dark:bg-[#161923] text-slate-900 dark:text-slate-100">
                    {m}
                  </option>
                ))}
                <option value="__CUSTOM__" className="bg-white dark:bg-[#161923] text-orange-400">
                  Custom...
                </option>
              </select>
            )}

            {/* URL VarInput */}
            <VarInput
              value={req.url}
              onChange={handleUrlChange}
              placeholder="https://api.example.com/v1/resource or {{baseUrl}}/items"
              collectionId={req.collection_id}
              folderId={req.folder_id}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && (e.ctrlKey || e.metaKey || !e.shiftKey)) {
                  e.preventDefault();
                  void sendActiveRequest();
                }
              }}
            />
          </div>

          {tab.isSending ? (
            <button
              type="button"
              onClick={() => void cancelActiveRequest()}
              className="inline-flex items-center gap-1.5 px-4 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold transition shrink-0"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
              Cancel
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void sendActiveRequest()}
              title="Send Request (Ctrl+Enter)"
              className="inline-flex items-center gap-1.5 px-4 rounded-md bg-orange-500 hover:bg-orange-600 text-white text-xs font-semibold transition shrink-0"
            >
              <Send className="w-3.5 h-3.5" />
              Send
            </button>
          )}

          <button
            type="button"
            onClick={() => void saveActiveRequest()}
            title="Save Request (Ctrl+S)"
            className="inline-flex items-center gap-1 px-2.5 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs text-slate-700 dark:text-slate-200 transition shrink-0"
          >
            <Save className="w-3.5 h-3.5" />
            Save
          </button>

          <button
            type="button"
            onClick={() => setCurlModalTabId(tab.tabId)}
            title="Export as cURL"
            className="inline-flex items-center gap-1 px-2 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs text-slate-600 dark:text-slate-300 transition shrink-0"
          >
            <Terminal className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Sub-tab Strip */}
        <div className="flex items-center gap-1 text-xs overflow-x-auto">
          {(
            [
              { id: 'params', label: 'Params', badge: enabledParamsCount || null },
              { id: 'auth', label: 'Auth', dot: req.auth.type !== 'inherit' && req.auth.type !== 'noauth' },
              { id: 'headers', label: 'Headers', badge: enabledHeadersCount || null },
              { id: 'body', label: 'Body', dot: req.body.mode !== 'none' },
              { id: 'pre', label: 'Pre-request', dot: Boolean(req.pre_request_script.trim()) },
              { id: 'test', label: 'Post-response', dot: Boolean(req.test_script.trim()) },
              { id: 'settings', label: 'Settings' },
            ] as { id: ReqSubTab; label: string; badge?: number | null; dot?: boolean }[]
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded transition shrink-0 ${
                subTab === t.id
                  ? 'bg-orange-500/15 text-orange-500 font-medium'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/60'
              }`}
            >
              <span>{t.label}</span>
              {t.badge ? (
                <span className="text-[10px] px-1.5 rounded-full bg-emerald-500/20 text-emerald-500 font-mono">
                  {t.badge}
                </span>
              ) : null}
              {t.dot ? <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> : null}
            </button>
          ))}
        </div>
      </div>

      {/* Sub-tab Body */}
      <div className="flex-1 min-h-0 p-2.5 overflow-hidden">
        {subTab === 'params' && (
          <KeyValueTable
            rows={req.params}
            onChange={handleParamsChange}
            keyPlaceholder="Query Param"
            valuePlaceholder="Value"
          />
        )}

        {subTab === 'auth' && (
          <AuthPanel
            auth={req.auth}
            onChange={(nextAuth) => updateActiveRequest((r) => ({ ...r, auth: nextAuth }))}
            allowInherit
          />
        )}

        {subTab === 'headers' && (
          <div className="flex flex-col h-full gap-2">
            <div className="text-xs">
              <button
                type="button"
                onClick={() => setShowAutoHeaders((v) => !v)}
                className="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
              >
                {showAutoHeaders ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                Auto-generated default headers ({autoHeaders.length}) — override any by adding below
              </button>
              {showAutoHeaders && (
                <div className="mt-1.5 border border-slate-200 dark:border-slate-800 rounded p-2 bg-slate-50 dark:bg-[#141722] space-y-1">
                  {autoHeaders.map((ah) => {
                    const overridden = userHeaderLower.has(ah.key.toLowerCase());
                    return (
                      <div
                        key={ah.key}
                        className={`flex items-center justify-between font-mono text-[11px] ${
                          overridden ? 'opacity-45 line-through' : 'text-slate-600 dark:text-slate-400'
                        }`}
                      >
                        <span>{ah.key}</span>
                        <span>{overridden ? 'overridden' : ah.value}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
            <div className="flex-1 min-h-0">
              <KeyValueTable
                rows={req.headers}
                onChange={(headers) => updateActiveRequest((r) => ({ ...r, headers }))}
                keyPlaceholder="Header"
                valuePlaceholder="Value"
              />
            </div>
          </div>
        )}

        {subTab === 'body' && (
          <BodyPanel
            body={req.body}
            theme={theme}
            onChange={(body) => updateActiveRequest((r) => ({ ...r, body }))}
          />
        )}

        {subTab === 'pre' && (
          <div className="flex flex-col h-full gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="text-slate-500">Snippets:</span>
              {PRE_SNIPPETS.map((sn) => (
                <button
                  key={sn.label}
                  type="button"
                  onClick={() =>
                    updateActiveRequest((r) => ({
                      ...r,
                      pre_request_script: (r.pre_request_script ? r.pre_request_script + '\n' : '') + sn.code,
                    }))
                  }
                  className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300"
                >
                  + {sn.label}
                </button>
              ))}
            </div>
            <div className="flex-1 min-h-0">
              <CodeEditor
                value={req.pre_request_script}
                onChange={(v) => updateActiveRequest((r) => ({ ...r, pre_request_script: v }))}
                language="javascript"
                theme={theme}
              />
            </div>
          </div>
        )}

        {subTab === 'test' && (
          <div className="flex flex-col h-full gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="text-slate-500">Snippets:</span>
              {TEST_SNIPPETS.map((sn) => (
                <button
                  key={sn.label}
                  type="button"
                  onClick={() =>
                    updateActiveRequest((r) => ({
                      ...r,
                      test_script: (r.test_script ? r.test_script + '\n' : '') + sn.code,
                    }))
                  }
                  className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300"
                >
                  + {sn.label}
                </button>
              ))}
            </div>
            <div className="flex-1 min-h-0">
              <CodeEditor
                value={req.test_script}
                onChange={(v) => updateActiveRequest((r) => ({ ...r, test_script: v }))}
                language="javascript"
                theme={theme}
              />
            </div>
          </div>
        )}

        {subTab === 'settings' && (
          <div className="max-w-md space-y-3 text-xs p-1">
            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="font-medium text-slate-800 dark:text-slate-200">Request Timeout (ms)</div>
                <div className="text-[11px] text-slate-500">Abort if server does not respond in time</div>
              </div>
              <input
                type="number"
                min={100}
                max={600000}
                value={req.settings.timeout_ms}
                onChange={(e) =>
                  updateActiveRequest((r) => ({
                    ...r,
                    settings: { ...r.settings, timeout_ms: Math.max(100, Number(e.target.value) || 30000) },
                  }))
                }
                className="w-28 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2 py-1 font-mono"
              />
            </div>

            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="font-medium text-slate-800 dark:text-slate-200">Follow Redirects</div>
                <div className="text-[11px] text-slate-500">Automatically follow HTTP 3xx responses</div>
              </div>
              <input
                type="checkbox"
                checked={req.settings.follow_redirects}
                onChange={(e) =>
                  updateActiveRequest((r) => ({
                    ...r,
                    settings: { ...r.settings, follow_redirects: e.target.checked },
                  }))
                }
                className="accent-orange-500 w-4 h-4 cursor-pointer"
              />
            </div>

            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="font-medium text-slate-800 dark:text-slate-200">Max Redirects</div>
                <div className="text-[11px] text-slate-500">Maximum redirect hops (0-50)</div>
              </div>
              <input
                type="number"
                min={0}
                max={50}
                value={req.settings.max_redirects}
                onChange={(e) =>
                  updateActiveRequest((r) => ({
                    ...r,
                    settings: { ...r.settings, max_redirects: Math.max(0, Math.min(50, Number(e.target.value) || 0)) },
                  }))
                }
                className="w-28 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2 py-1 font-mono"
              />
            </div>

            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="font-medium text-slate-800 dark:text-slate-200">SSL Certificate Verification</div>
                <div className="text-[11px] text-slate-500">Verify TLS peer certificates on HTTPS requests</div>
              </div>
              <input
                type="checkbox"
                checked={req.settings.verify_ssl}
                onChange={(e) =>
                  updateActiveRequest((r) => ({
                    ...r,
                    settings: { ...r.settings, verify_ssl: e.target.checked },
                  }))
                }
                className="accent-orange-500 w-4 h-4 cursor-pointer"
              />
            </div>

            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="font-medium text-slate-800 dark:text-slate-200">Enable HTTP/2</div>
                <div className="text-[11px] text-slate-500">Negotiate HTTP/2 over ALPN when supported</div>
              </div>
              <input
                type="checkbox"
                checked={req.settings.http2}
                onChange={(e) =>
                  updateActiveRequest((r) => ({
                    ...r,
                    settings: { ...r.settings, http2: e.target.checked },
                  }))
                }
                className="accent-orange-500 w-4 h-4 cursor-pointer"
              />
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
